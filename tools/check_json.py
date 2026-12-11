#!/usr/bin/env python3
"""Check all tracked JSON/JSONL with the runtime strict decoder."""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.strict_json import loads_strict


def verify_path(path: Path) -> int:
    text = path.read_bytes().decode("utf-8")
    if path.suffix == ".json":
        loads_strict(text)
        return 1
    if path.suffix != ".jsonl":
        raise ValueError("unsupported JSON suffix")
    lines = text.split("\n")
    if lines[-1] == "":
        lines.pop()
    if not lines:
        raise ValueError("empty JSONL")
    for number, line in enumerate(lines, 1):
        try:
            loads_strict(line)
        except (ValueError, RecursionError) as exc:
            raise ValueError(f"line {number}: {exc}") from exc
    return len(lines)


def main() -> int:
    try:
        raw = subprocess.check_output(
            ["git", "ls-files", "-z", "--", "*.json", "*.jsonl"], cwd=ROOT
        )
    except (OSError, subprocess.CalledProcessError) as exc:
        print(f"JSON enumeration failed: {exc}", file=sys.stderr)
        return 1
    paths = [ROOT / os.fsdecode(name) for name in raw.split(b"\0") if name]
    if not paths:
        print("No tracked JSON files", file=sys.stderr)
        return 1
    records = 0
    failed = False
    for path in paths:
        try:
            records += verify_path(path)
        except (OSError, ValueError, RecursionError) as exc:
            print(f"{path.relative_to(ROOT)}: {exc}", file=sys.stderr)
            failed = True
    if failed:
        return 1
    print(f"STRICT_JSON_PASS files={len(paths)} records={records}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
