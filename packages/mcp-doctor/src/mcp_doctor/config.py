from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal


@dataclass
class ServerSpec:
    name: str
    kind: Literal["stdio", "http"]
    command: list[str] | None = None
    url: str | None = None
    env: dict[str, str] = field(default_factory=dict)


def read(path: Path) -> list[ServerSpec]:
    path = Path(path)
    data = json.loads(path.read_text(encoding="utf-8"))
    raw = data.get("mcpServers") or {}
    if not isinstance(raw, dict):
        raise ValueError("mcpServers must be an object")

    specs: list[ServerSpec] = []
    for name, entry in raw.items():
        if not isinstance(entry, dict):
            raise ValueError(f"server {name!r} must be an object")
        url = entry.get("url")
        if url:
            specs.append(ServerSpec(name=name, kind="http", url=url, env=dict(entry.get("env") or {})))
            continue
        cmd = entry.get("command")
        if not cmd:
            raise ValueError(f"server {name!r} has neither command nor url")
        argv = [cmd, *(entry.get("args") or [])]
        specs.append(ServerSpec(name=name, kind="stdio", command=argv, env=dict(entry.get("env") or {})))

    specs.sort(key=lambda s: s.name)
    return specs
