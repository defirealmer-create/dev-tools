"""Minimal SKILL.md frontmatter parser — stdlib only, no PyYAML."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class Frontmatter:
    """Parsed SKILL.md frontmatter + body."""

    fields: dict[str, str]
    body: str
    error: str | None = None


def split_frontmatter(text: str) -> tuple[str | None, str | None, str | None]:
    """Return (yaml_text, body, error)."""
    if not text.startswith("---"):
        return None, None, "SKILL.md must start with YAML frontmatter (---)"
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return None, None, "SKILL.md must start with YAML frontmatter (---)"
    end = None
    for i in range(1, len(lines)):
        if lines[i].strip() == "---":
            end = i
            break
    if end is None:
        return None, None, "SKILL.md frontmatter not properly closed with ---"
    yaml_text = "\n".join(lines[1:end])
    body = "\n".join(lines[end + 1 :])
    return yaml_text, body, None


def _unquote(value: str) -> str:
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
        return value[1:-1]
    return value


def parse_simple_mapping(yaml_text: str) -> tuple[dict[str, str], str | None]:
    """Parse a small subset of YAML mappings used by Agent Skills frontmatter.

    Supports:
      key: value
      key: "quoted"
      key: >
        folded block
      key: |
        literal block

    Nested mappings / lists / anchors are rejected with a clear error.
    """
    fields: dict[str, str] = {}
    lines = yaml_text.splitlines()
    i = 0
    while i < len(lines):
        raw = lines[i]
        if not raw.strip() or raw.strip().startswith("#"):
            i += 1
            continue
        if raw[:1].isspace():
            return {}, f"unexpected indented line in frontmatter: {raw!r}"
        if ":" not in raw:
            return {}, f"invalid frontmatter line (expected key: value): {raw!r}"
        key, rest = raw.split(":", 1)
        key = key.strip()
        if not key or any(ch.isspace() for ch in key):
            return {}, f"invalid frontmatter key: {key!r}"
        rest = rest.strip()
        if rest in (">", "|", ">-", "|-", ">+", "|+"):
            block_lines: list[str] = []
            i += 1
            while i < len(lines):
                nxt = lines[i]
                if not nxt.strip():
                    block_lines.append("")
                    i += 1
                    continue
                if not nxt[:1].isspace():
                    break
                # strip one level of common indent later
                block_lines.append(nxt)
                i += 1
            if not block_lines:
                fields[key] = ""
                continue
            # Drop leading empty lines; measure indent from first non-empty
            while block_lines and not block_lines[0].strip():
                block_lines.pop(0)
            if not block_lines:
                fields[key] = ""
                continue
            indent = len(block_lines[0]) - len(block_lines[0].lstrip(" "))
            stripped = []
            for bl in block_lines:
                if not bl.strip():
                    stripped.append("")
                    continue
                if len(bl) - len(bl.lstrip(" ")) < indent:
                    return {}, f"inconsistent block indent for key {key!r}"
                stripped.append(bl[indent:])
            if rest.startswith(">"):
                # folded: join non-empty with spaces, keep blank as paragraph break
                parts: list[str] = []
                para: list[str] = []
                for s in stripped:
                    if s == "":
                        if para:
                            parts.append(" ".join(para))
                            para = []
                        parts.append("")
                    else:
                        para.append(s.rstrip())
                if para:
                    parts.append(" ".join(para))
                fields[key] = "\n".join(parts).strip()
            else:
                fields[key] = "\n".join(stripped).rstrip("\n")
            continue
        fields[key] = _unquote(rest)
        i += 1
    return fields, None


def parse_skill_md(text: str) -> Frontmatter:
    """Parse SKILL.md text into fields + body."""
    yaml_text, body, err = split_frontmatter(text)
    if err:
        return Frontmatter(fields={}, body="", error=err)
    assert yaml_text is not None and body is not None
    fields, perr = parse_simple_mapping(yaml_text)
    if perr:
        return Frontmatter(fields={}, body=body, error=perr)
    return Frontmatter(fields=fields, body=body, error=None)
