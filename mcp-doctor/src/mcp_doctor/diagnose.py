from __future__ import annotations

from .probe import ProbeResult


def summary_line(result: ProbeResult) -> str:
    if result.ok:
        return f"ok      {result.name:<24} ({result.elapsed_ms}ms)"
    return f"{result.failure:<13} {result.name:<24} ({result.elapsed_ms}ms) {result.hint or ''}".rstrip()
