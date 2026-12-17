"""verifykit CLI — scaffold, check, list-kinds."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from verifykit.check import check_skill
from verifykit.kinds import list_kinds
from verifykit.scaffold import scaffold


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="verifykit",
        description=(
            "Exit-code gate for verify skills, with a trivial-script heuristic "
            "and a 60s process-group timeout. This is not proof the change is correct."
        ),
    )
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_sc = sub.add_parser("scaffold", help="Create a verify skill")
    p_sc.add_argument(
        "kind",
        choices=[k.name for k in list_kinds()],
        help="scaffold kind",
    )
    p_sc.add_argument(
        "--out",
        type=Path,
        default=None,
        help="Output directory (default: ./verify-<kind>)",
    )
    p_sc.add_argument(
        "--force",
        action="store_true",
        help=(
            "replace an existing verify skill (must already contain "
            "SKILL.md and scripts/). Refuses cwd, home, and parent directories."
        ),
    )

    p_ck = sub.add_parser(
        "check",
        help="Run verify scripts; fail without assertion evidence or on nonzero exit",
    )
    p_ck.add_argument("skill_dir", type=Path)
    p_ck.add_argument(
        "--record",
        type=Path,
        default=None,
        metavar="DIR",
        help="save stdout/stderr/exit_code artifacts to DIR",
    )

    sub.add_parser("list-kinds", help="List scaffold kinds")

    args = parser.parse_args(argv)

    if args.cmd == "list-kinds":
        for kind in list_kinds():
            print(f"{kind.name}\t{kind.description}")
        return 0

    if args.cmd == "scaffold":
        out = args.out or Path(f"verify-{args.kind}")
        try:
            dest = scaffold(args.kind, out, force=args.force)
        except (KeyError, FileExistsError, OSError, ValueError) as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 1
        print(f"scaffolded: {dest}")
        return 0

    if args.cmd == "check":
        try:
            result = check_skill(args.skill_dir, record_dir=args.record)
        except OSError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 1
        if result.stdout:
            sys.stdout.write(result.stdout)
            if not result.stdout.endswith("\n"):
                sys.stdout.write("\n")
        if result.stderr:
            sys.stderr.write(result.stderr)
            if not result.stderr.endswith("\n"):
                sys.stderr.write("\n")
        if result.recorded_to is not None:
            print(f"recorded: {result.recorded_to}", file=sys.stderr)
        if result.ok:
            print(f"ok: {Path(args.skill_dir).resolve().name}")
            return 0
        print(f"fail: exit {result.returncode}", file=sys.stderr)
        return result.returncode if result.returncode != 0 else 1

    return 2


if __name__ == "__main__":
    raise SystemExit(main())
