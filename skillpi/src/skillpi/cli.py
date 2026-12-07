"""skillpi CLI — list, show, health, validate, install, serve."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import __version__
from .core import (
    health_json,
    install_skill,
    list_skills,
    resolve_skills_root,
    show_skill,
    validate_skill,
)
from .serve import is_loopback_host, serve


def _add_root(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--root",
        default=None,
        help="skills root (default: ~/.skillpi/skills or $SKILLPI_ROOT)",
    )


def _cmd_list(args: argparse.Namespace) -> int:
    root = resolve_skills_root(args.root)
    if not root.is_dir():
        print(f"error: skills root does not exist: {root}", file=sys.stderr)
        return 1
    skills = list_skills(root)
    if not skills:
        print(f"(empty) root={root}")
        return 0
    for s in skills:
        desc = s.description.replace("\n", " ")
        if len(desc) > 72:
            desc = desc[:69] + "..."
        print(f"{s.folder}\t{s.name}\t{desc}")
    return 0


def _cmd_show(args: argparse.Namespace) -> int:
    text, err = show_skill(args.name, args.root)
    if err:
        print(f"error: {err}", file=sys.stderr)
        return 1
    assert text is not None
    print(text)
    return 0


def _cmd_health(args: argparse.Namespace) -> int:
    from .core import health_payload

    payload = health_payload(args.root)
    sys.stdout.write(health_json(args.root))
    return 0 if payload.get("ok") else 1


def _cmd_validate(args: argparse.Namespace) -> int:
    result = validate_skill(Path(args.path))
    if result.ok:
        print(f"ok: {result.name}")
        return 0
    for err in result.errors:
        print(f"error: {err}", file=sys.stderr)
    return 1


def _cmd_install(args: argparse.Namespace) -> int:
    dest, err = install_skill(args.path, args.root, force=args.force)
    if err:
        print(f"error: {err}", file=sys.stderr)
        return 1
    assert dest is not None
    print(f"installed: {dest}")
    return 0


def _cmd_serve(args: argparse.Namespace) -> int:
    if not is_loopback_host(args.host):
        if not args.allow_public:
            print(
                f"error: refusing to bind {args.host} without --allow-public",
                file=sys.stderr,
            )
            return 1
        print(
            f"warning: binding {args.host} (not loopback); "
            "/health will omit skills_root",
            file=sys.stderr,
        )
    try:
        httpd = serve(
            host=args.host,
            port=args.port,
            root=args.root,
            redact_root=not is_loopback_host(args.host),
        )
    except OSError as exc:
        print(
            f"error: port {args.port} already in use: {exc}",
            file=sys.stderr,
        )
        return 1
    host, port = httpd.server_address[:2]
    print(f"skillpi serve listening on http://{host}:{port}/health", flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nshutting down", flush=True)
    finally:
        httpd.server_close()
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="skillpi",
        description=(
            "Headless skill rack for Agent Skills — store, list, validate, "
            "and health-check on a Pi or any Linux box"
        ),
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"skillpi {__version__}",
    )
    sub = parser.add_subparsers(dest="cmd", required=True)

    list_p = sub.add_parser("list", help="list installed skills under skills root")
    _add_root(list_p)
    list_p.set_defaults(func=_cmd_list)

    show_p = sub.add_parser("show", help="print SKILL.md summary for a named skill")
    show_p.add_argument("name", type=str, help="skill folder or frontmatter name")
    _add_root(show_p)
    show_p.set_defaults(func=_cmd_show)

    health_p = sub.add_parser("health", help="print JSON health (version, root, count)")
    _add_root(health_p)
    health_p.set_defaults(func=_cmd_health)

    validate_p = sub.add_parser(
        "validate",
        help="basic SKILL.md frontmatter check (name + description + body)",
    )
    validate_p.add_argument("path", type=str, help="path to a skill folder")
    validate_p.set_defaults(func=_cmd_validate)

    install_p = sub.add_parser(
        "install",
        help="copy a skill folder into skills root (refuse escaping symlinks)",
    )
    install_p.add_argument("path", type=str, help="path to a skill folder")
    _add_root(install_p)
    install_p.add_argument(
        "--force",
        action="store_true",
        help="overwrite existing destination",
    )
    install_p.set_defaults(func=_cmd_install)

    serve_p = sub.add_parser(
        "serve",
        help="stdlib HTTP server with GET /health (default port 8787)",
    )
    _add_root(serve_p)
    serve_p.add_argument(
        "--host",
        default="127.0.0.1",
        help="bind host (default 127.0.0.1; non-loopback requires --allow-public)",
    )
    serve_p.add_argument(
        "--allow-public",
        action="store_true",
        help="allow binding a non-loopback address such as 0.0.0.0",
    )
    serve_p.add_argument(
        "--port",
        type=int,
        default=8787,
        help="bind port (default: 8787)",
    )
    serve_p.set_defaults(func=_cmd_serve)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    sys.exit(main())
