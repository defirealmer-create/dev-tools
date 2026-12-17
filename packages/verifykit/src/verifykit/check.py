"""Run a verify skill as an exit-code gate.

A trivial-script heuristic rejects obvious non-checks before they run.
It is not a proof the script asserts anything meaningful: a script can
mention ``exit 1`` or ``assert`` and still exit 0. See the README for
the bypasses this version does not catch.
"""

from __future__ import annotations

import ast
import os
import re
import signal
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

VERIFY_CANDIDATES = (
    "scripts/verify.sh",
    "scripts/verify.py",
)

DEFAULT_TIMEOUT_S = 60

# Dead `if false` / `if ! true` bodies are not evidence. Innermost match only;
# applied in a loop so nested dead branches peel off.
_DEAD_IF_ELSE = re.compile(
    r"\bif\s+(?:false|!\s*true)\b\s*;?\s*then\b"
    r"((?:(?!\bif\b|\bfi\b).)*)\belse\b((?:(?!\bif\b|\bfi\b).)*)\bfi\b",
    re.IGNORECASE | re.DOTALL,
)
_DEAD_IF = re.compile(
    r"\bif\s+(?:false|!\s*true)\b\s*;?\s*then\b((?:(?!\bif\b|\bfi\b).)*)\bfi\b",
    re.IGNORECASE | re.DOTALL,
)
_BRACKET = re.compile(r"\[\[(.*?)\]\]", re.DOTALL)
_TEST_OP = re.compile(r"(?:^|[\s;&|(])test\s+-", re.MULTILINE)
_OR_EXIT = re.compile(r"\|\|\s*exit\b")
_RAISE = re.compile(r"\braise\b")
_EXIT_FAIL = re.compile(r"\bexit\s+([1-9][0-9]*)\b")
_ASSERT_WORD = re.compile(r"\bassert\b")
_UNARY_TEST = re.compile(r"(?:^|[\s\[])-[A-Za-z]\b")


@dataclass
class CheckResult:
    ok: bool
    returncode: int
    stdout: str
    stderr: str
    script: Path | None = None
    recorded_to: Path | None = None


def find_verify_scripts(skill_dir: Path) -> list[Path]:
    """Every verify script that exists. Both are required to pass when both exist."""
    root = Path(skill_dir).resolve()
    found: list[Path] = []
    for rel in VERIFY_CANDIDATES:
        candidate = root / rel
        if candidate.is_file():
            found.append(candidate)
    return found


def find_verify_script(skill_dir: Path) -> Path | None:
    scripts = find_verify_scripts(skill_dir)
    return scripts[0] if scripts else None


def _strip_shell_comments(text: str) -> str:
    """Drop unquoted ``#`` comments so a commented ``exit 1`` is not evidence."""
    out: list[str] = []
    i = 0
    n = len(text)
    quote: str | None = None
    while i < n:
        ch = text[i]
        if quote is not None:
            out.append(ch)
            if ch == "\\" and i + 1 < n:
                out.append(text[i + 1])
                i += 2
                continue
            if ch == quote:
                quote = None
            i += 1
            continue
        if ch in {"'", '"'}:
            quote = ch
            out.append(ch)
            i += 1
            continue
        if ch == "#":
            while i < n and text[i] != "\n":
                i += 1
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def _strip_dead_shell_ifs(text: str) -> str:
    """Remove branches that are statically ``if false`` / ``if ! true``.

    An ``else`` body is kept. A live ``exit 1`` that sits only inside
    ``if false; then exit 1; fi`` disappears, so it cannot satisfy the
    positive rule.
    """
    previous = None
    current = text
    while previous != current:
        previous = current
        current = _DEAD_IF_ELSE.sub(lambda m: m.group(2), current)
        current = _DEAD_IF.sub("", current)
    return current


def _bracket_is_evidence(expr: str) -> bool:
    """A ``[[ ]]`` counts when it is not a literal tautology.

    ``[[ 1 -eq 1 ]]`` has no expansion and no unary test, so it is the
    shell form of ``assert True``. ``[[ "$STATUS" -ne 0 ]]`` and
    ``[[ -f "$path" ]]`` count.
    """
    if "$" in expr or "`" in expr:
        return True
    if _UNARY_TEST.search(expr):
        return True
    return False


def _strip_uncalled_shell_functions(text: str) -> str:
    """Drop ``name() { ... }`` bodies that are never invoked.

    A definition counts as one mention. ``unused() { exit 1; }`` with no
    later ``unused`` call is not evidence.
    """
    names = re.findall(r"(?m)^([A-Za-z_][A-Za-z0-9_]*)\s*\(\)\s*\{", text)
    current = text
    for name in names:
        mentions = re.findall(rf"(?<![\w-]){re.escape(name)}(?![\w-])", current)
        if len(mentions) <= 1:
            current = re.sub(
                rf"(?ms)^{re.escape(name)}\s*\(\)\s*\{{[^{{}}]*\}}",
                "",
                current,
            )
    return current


def _shell_assertion_evidence(text: str) -> str | None:
    """Return a short reason the shell script counts, or None."""
    live = _strip_uncalled_shell_functions(
        _strip_dead_shell_ifs(_strip_shell_comments(text))
    )
    reasons: list[str] = []
    if any(_bracket_is_evidence(m.group(1)) for m in _BRACKET.finditer(live)):
        reasons.append("[[")
    if _TEST_OP.search(live):
        reasons.append("test -")
    if _OR_EXIT.search(live):
        reasons.append("|| exit")
    if _RAISE.search(live):
        reasons.append("raise")
    if _EXIT_FAIL.search(live):
        reasons.append("exit non-zero")
    if _ASSERT_WORD.search(live):
        reasons.append("assert")
    if not reasons:
        return None
    return ", ".join(reasons)


class _Missing:
    pass


_MISSING = _Missing()


def _const_value(node: ast.AST) -> object:
    if isinstance(node, ast.Constant):
        return node.value
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
        inner = _const_value(node.operand)
        if isinstance(inner, (int, float)) and not isinstance(inner, bool):
            return -inner
    return _MISSING


def _const_bool(node: ast.AST) -> bool | None:
    """True/False when the node is a constant truth value, else None."""
    if isinstance(node, ast.Constant):
        value = node.value
        if isinstance(value, bool):
            return value
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            return value != 0
        if isinstance(value, str):
            return value != ""
        if value is None:
            return False
        return None
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
        inner = _const_bool(node.operand)
        if inner is None:
            return None
        return not inner
    if isinstance(node, ast.Compare) and len(node.ops) == 1 and len(node.comparators) == 1:
        left = _const_value(node.left)
        right = _const_value(node.comparators[0])
        if isinstance(left, _Missing) or isinstance(right, _Missing):
            return None
        op = node.ops[0]
        try:
            if isinstance(op, ast.Eq):
                return left == right
            if isinstance(op, ast.NotEq):
                return left != right
            if isinstance(op, ast.Lt):
                return left < right  # type: ignore[operator]
            if isinstance(op, ast.LtE):
                return left <= right  # type: ignore[operator]
            if isinstance(op, ast.Gt):
                return left > right  # type: ignore[operator]
            if isinstance(op, ast.GtE):
                return left >= right  # type: ignore[operator]
            if isinstance(op, ast.In):
                return left in right  # type: ignore[operator]
            if isinstance(op, ast.NotIn):
                return left not in right  # type: ignore[operator]
            if isinstance(op, ast.Is):
                return left is right
            if isinstance(op, ast.IsNot):
                return left is not right
        except TypeError:
            return None
    if isinstance(node, ast.BoolOp):
        vals = [_const_bool(v) for v in node.values]
        if any(v is None for v in vals):
            return None
        if isinstance(node.op, ast.And):
            return all(bool(v) for v in vals)
        return any(bool(v) for v in vals)
    return None


def _called_names(tree: ast.AST) -> set[str]:
    called: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            called.add(node.func.id)
    return called


def _walk_live(node: ast.AST, called: set[str]):
    """Yield live nodes. Skip uncalled functions and constantly-false branches."""
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
        if node.name not in called:
            return
        for stmt in node.body:
            yield from _walk_live(stmt, called)
        return
    if isinstance(node, ast.ClassDef):
        return
    yield node
    if isinstance(node, ast.If):
        truth = _const_bool(node.test)
        if truth is True:
            chosen = list(node.body)
        elif truth is False:
            chosen = list(node.orelse)
        else:
            chosen = list(node.body) + list(node.orelse)
        for stmt in chosen:
            yield from _walk_live(stmt, called)
        return
    if isinstance(node, ast.IfExp):
        truth = _const_bool(node.test)
        if truth is True:
            yield from _walk_live(node.body, called)
        elif truth is False:
            yield from _walk_live(node.orelse, called)
        else:
            yield from _walk_live(node.body, called)
            yield from _walk_live(node.orelse, called)
        return
    for child in ast.iter_child_nodes(node):
        yield from _walk_live(child, called)


def _is_exit_call(node: ast.Call) -> bool:
    func = node.func
    if isinstance(func, ast.Name) and func.id in {"exit", "quit"}:
        return True
    if isinstance(func, ast.Attribute) and func.attr == "exit":
        base = func.value
        if isinstance(base, ast.Name) and base.id == "sys":
            return True
    return False


def _call_is_failing_exit(node: ast.Call) -> bool:
    """``sys.exit(0)`` and bare ``sys.exit()`` are not assertion evidence."""
    if not _is_exit_call(node):
        return False
    if not node.args:
        return False
    arg = node.args[0]
    if isinstance(arg, ast.Constant) and arg.value in (0, None, False):
        return False
    return True


def _raise_is_evidence(node: ast.Raise) -> bool:
    exc = node.exc
    if exc is None:
        return True
    if isinstance(exc, ast.Call) and isinstance(exc.func, ast.Name):
        if exc.func.id == "SystemExit":
            if not exc.args:
                return False
            arg = exc.args[0]
            if isinstance(arg, ast.Constant) and arg.value in (0, None, False):
                return False
    return True


def _py_assertion_evidence(text: str) -> tuple[str | None, str | None]:
    """Return (reason, error). error is set when the file is not Python."""
    try:
        tree = ast.parse(text)
    except SyntaxError as exc:
        return None, f"python syntax error: {exc.msg}"
    reasons: list[str] = []
    called = _called_names(tree)
    for node in _walk_live(tree, called):
        if isinstance(node, ast.Assert):
            # ``assert True`` and ``assert 1 == 1`` are tautologies, not evidence.
            if _const_bool(node.test) is True:
                continue
            reasons.append("assert")
        elif isinstance(node, ast.Raise) and _raise_is_evidence(node):
            reasons.append("raise")
        elif isinstance(node, ast.Call) and _call_is_failing_exit(node):
            reasons.append("sys.exit non-zero")
        elif isinstance(node, ast.Return):
            value = node.value
            if (
                isinstance(value, ast.Constant)
                and isinstance(value.value, int)
                and not isinstance(value.value, bool)
                and value.value != 0
            ):
                reasons.append("return non-zero")
    if not reasons:
        return None, None
    # Preserve order, drop duplicates.
    seen: list[str] = []
    for reason in reasons:
        if reason not in seen:
            seen.append(reason)
    return ", ".join(seen), None


def assertion_evidence(script: Path) -> str | None:
    """Why this script counts as a check, or None when it does not.

    Shell looks for ``[[``, ``test -``, ``exit 1``, ``raise``, ``|| exit``,
    or ``assert`` outside comments and outside ``if false`` bodies.
    Python looks for a non-tautological ``assert``, ``raise``,
    ``sys.exit`` with a non-zero code, or ``return 1`` on a live path.
    """
    text = script.read_text(encoding="utf-8", errors="replace")
    if not text.strip():
        return None
    if script.suffix == ".py":
        reason, err = _py_assertion_evidence(text)
        if err is not None:
            return None
        return reason
    return _shell_assertion_evidence(text)


def _evidence_failure_message(script: Path) -> str:
    text = script.read_text(encoding="utf-8", errors="replace")
    if script.suffix == ".py":
        reason, err = _py_assertion_evidence(text)
        if err is not None:
            return (
                f"fail: {script.name} is not valid Python ({err}). "
                "Need a live non-tautological assert, raise, "
                "sys.exit(non-zero), or return 1."
            )
        if reason is None:
            return (
                f"fail: {script.name} has no assertion evidence. "
                "Need a live non-tautological assert, raise, "
                "sys.exit(non-zero), or return 1. "
                "assert True, sys.exit(0), and a dead branch do not count."
            )
    return (
        f"fail: {script.name} has no assertion evidence. "
        "Need [[, test -, exit 1, || exit, raise, or assert "
        "outside comments and outside 'if false' / 'if ! true'. "
        "true, :, echo, and exit 0 do not count."
    )


def _record(
    record_dir: Path,
    *,
    stdout: str,
    stderr: str,
    returncode: int,
    script: Path | None,
) -> Path:
    record_dir = Path(record_dir)
    record_dir.mkdir(parents=True, exist_ok=True)
    (record_dir / "stdout.txt").write_text(stdout, encoding="utf-8")
    (record_dir / "stderr.txt").write_text(stderr, encoding="utf-8")
    (record_dir / "exit_code.txt").write_text(f"{returncode}\n", encoding="utf-8")
    script_line = str(script) if script is not None else "(missing)"
    (record_dir / "meta.txt").write_text(
        f"script={script_line}\nexit_code={returncode}\n",
        encoding="utf-8",
    )
    return record_dir.resolve()


def _kill_process_group(proc: subprocess.Popen[str], pgid: int) -> None:
    """SIGKILL the session started with ``start_new_session=True``.

    Killing only the shell leaves a backgrounded child holding the
    stdout pipe, so ``communicate()`` would block past the timeout.
    ``pgid`` is taken at start, because the shell may already have
    exited by the time the timeout fires.
    """
    try:
        os.killpg(pgid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError, OSError):
        try:
            proc.kill()
        except OSError:
            pass


def _run_script(
    script: Path,
    *,
    skill_dir: Path,
    env: dict[str, str],
    timeout: float,
) -> tuple[int, str, str]:
    if script.suffix == ".py":
        cmd = [sys.executable, str(script)]
    else:
        cmd = ["bash", str(script)]
    proc = subprocess.Popen(
        cmd,
        cwd=str(skill_dir),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        env=env,
        start_new_session=True,
    )
    # Capture the group while the leader is alive. A script that
    # backgrounds a child and then exits is already reaped when the
    # timeout fires; getpgid(pid) on that dead leader fails and the
    # child keeps the pipe open.
    try:
        pgid = os.getpgid(proc.pid)
    except ProcessLookupError:
        pgid = proc.pid
    try:
        stdout, stderr = proc.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        _kill_process_group(proc, pgid)
        try:
            stdout, stderr = proc.communicate(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
            stdout, stderr = proc.communicate()
        msg = (
            f"fail: verify script timed out after {timeout:g}s "
            f"and its process group was killed: {script}\n"
        )
        return 124, stdout or "", (stderr or "") + msg
    code = proc.returncode if proc.returncode is not None else 1
    # A signal death is negative in Python (-N). Report the shell convention.
    if code < 0:
        code = 128 + (-code)
    return code, stdout, stderr


def check_skill(
    skill_dir: Path,
    *,
    record_dir: Path | None = None,
    timeout: float = DEFAULT_TIMEOUT_S,
) -> CheckResult:
    """Run every verify script. Fail if any lacks evidence or exits nonzero.

    When both ``scripts/verify.sh`` and ``scripts/verify.py`` exist, both
    run. A passing shell script cannot hide a failing Python script.
    """
    skill_dir = Path(skill_dir).resolve()
    if not skill_dir.is_dir():
        msg = f"skill directory does not exist: {skill_dir}\n"
        recorded = (
            _record(Path(record_dir), stdout="", stderr=msg, returncode=1, script=None)
            if record_dir is not None
            else None
        )
        return CheckResult(False, 1, "", msg, None, recorded)

    scripts = find_verify_scripts(skill_dir)
    if not scripts:
        msg = (
            f"fail: no verify script in {skill_dir} "
            f"(looked for {', '.join(VERIFY_CANDIDATES)})\n"
        )
        recorded = (
            _record(Path(record_dir), stdout="", stderr=msg, returncode=1, script=None)
            if record_dir is not None
            else None
        )
        return CheckResult(False, 1, "", msg, None, recorded)

    env = os.environ.copy()
    env["VERIFYKIT_SKILL_DIR"] = str(skill_dir)
    stdout_parts: list[str] = []
    stderr_parts: list[str] = []
    worst = 0
    failing: Path | None = None

    for script in scripts:
        if assertion_evidence(script) is None:
            stderr_parts.append(_evidence_failure_message(script) + "\n")
            if worst == 0:
                worst = 1
                failing = script
            continue
        code, out, err = _run_script(
            script, skill_dir=skill_dir, env=env, timeout=timeout
        )
        if out:
            stdout_parts.append(out if out.endswith("\n") else out + "\n")
        if err:
            stderr_parts.append(err if err.endswith("\n") else err + "\n")
        if code != 0:
            if worst == 0:
                failing = script
            worst = code
            if code == 124:
                break

    stdout = "".join(stdout_parts)
    stderr = "".join(stderr_parts)
    returncode = worst if worst != 0 else 0
    recorded = None
    if record_dir is not None:
        recorded = _record(
            Path(record_dir),
            stdout=stdout,
            stderr=stderr,
            returncode=returncode if returncode != 0 else 0,
            script=failing or scripts[0],
        )
    return CheckResult(
        returncode == 0,
        returncode if returncode != 0 else 0,
        stdout,
        stderr,
        failing or scripts[0],
        recorded,
    )
