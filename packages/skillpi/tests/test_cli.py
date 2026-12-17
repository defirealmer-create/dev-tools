"""CLI smoke tests via skillpi.cli.main."""

from __future__ import annotations

import json
from pathlib import Path

from skillpi.cli import main


def test_cli_validate_ok(good_skill: Path, capsys) -> None:
    code = main(["validate", str(good_skill)])
    assert code == 0
    assert "ok: good-skill" in capsys.readouterr().out


def test_cli_validate_fail(fixtures_dir: Path, capsys) -> None:
    code = main(["validate", str(fixtures_dir / "missing-name")])
    assert code == 1
    err = capsys.readouterr().err
    assert "name" in err.lower()


def test_cli_install_list_show_health(
    tmp_skills_root: Path, good_skill: Path, capsys
) -> None:
    root = str(tmp_skills_root)
    assert main(["install", str(good_skill), "--root", root]) == 0
    out = capsys.readouterr().out
    assert "installed:" in out

    assert main(["list", "--root", root]) == 0
    out = capsys.readouterr().out
    assert "good-skill" in out

    assert main(["show", "good-skill", "--root", root]) == 0
    out = capsys.readouterr().out
    assert "name: good-skill" in out

    assert main(["health", "--root", root]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["count"] == 1
    assert payload["version"]


def test_cli_health_broken_skill_exits_1(tmp_path: Path, capsys) -> None:
    rack = tmp_path / "rack"
    broken = rack / "broken"
    broken.mkdir(parents=True)
    (broken / "SKILL.md").write_text(
        "---\nname: broken\n---\n\nMissing description must fail health.\n",
        encoding="utf-8",
    )
    assert main(["health", "--root", str(rack)]) == 1


def test_cli_list_missing_root(tmp_path: Path, capsys) -> None:
    missing = tmp_path / "no-such-rack"
    rc = main(["list", "--root", str(missing)])
    captured = capsys.readouterr()
    assert rc == 1
    assert "(empty)" not in captured.out
    assert "error:" in captured.err


def test_cli_refuses_public_bind_without_flag(capsys) -> None:
    rc = main(["serve", "--host", "0.0.0.0", "--port", "9"])
    captured = capsys.readouterr()
    assert rc == 1
    assert "allow-public" in captured.err
    assert "Traceback" not in captured.err


def test_cli_public_bind_warns(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    import skillpi.cli as cli_mod

    class _Dummy:
        server_address = ("0.0.0.0", 9)

        def serve_forever(self) -> None:
            raise KeyboardInterrupt

        def server_close(self) -> None:
            return None

    monkeypatch.setattr(cli_mod, "serve", lambda **_kwargs: _Dummy())
    rc = main(
        [
            "serve",
            "--host",
            "0.0.0.0",
            "--allow-public",
            "--root",
            str(tmp_path),
        ]
    )
    assert rc == 0
    assert "warning:" in capsys.readouterr().err


def test_cli_port_in_use(tmp_path: Path, capsys) -> None:
    from skillpi.serve import serve

    httpd = serve(host="127.0.0.1", port=0, root=tmp_path)
    port = httpd.server_address[1]
    try:
        rc = main(
            [
                "serve",
                "--host",
                "127.0.0.1",
                "--port",
                str(port),
                "--root",
                str(tmp_path),
            ]
        )
    finally:
        httpd.server_close()
    captured = capsys.readouterr()
    assert rc == 1
    assert "error:" in captured.err
    assert "already in use" in captured.err
    assert "Traceback" not in captured.err


def test_cli_list_empty(tmp_skills_root: Path, capsys) -> None:
    assert main(["list", "--root", str(tmp_skills_root)]) == 0
    assert "(empty)" in capsys.readouterr().out
