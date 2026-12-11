#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.registry_contract import load_registry, validate_registry, validate_candidate_dispositions
from tools.registry_doctor import DRIFT_REPOSITORY, GitHubUnavailable, UrllibGitHubTransport, ensure_drift_issue, run_doctor
from tools.strict_json import loads_strict
from tools.registry_projection import projection_matches, render_table, replace_projection

REGISTRY = ROOT / "registry" / "research-lines.json"
DISPOSITIONS = ROOT / "registry" / "candidate-dispositions.json"
README_EN = ROOT / "README.md"
README_RU = ROOT / "README.ru.md"


def _dump(payload: object) -> str:
    return json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n"


def _load_valid_registry() -> tuple[dict[str, object] | None, list[str]]:
    try:
        document = load_registry(REGISTRY)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        return None, [str(exc)]
    errors = validate_registry(document)
    return document, errors


def _load_dispositions(document: dict[str, object]) -> tuple[object, list[str]]:
    try:
        dispositions = loads_strict(DISPOSITIONS.read_bytes().decode("utf-8"))
    except (OSError, ValueError) as exc:
        return None, [str(exc)]
    return dispositions, validate_candidate_dispositions(document, dispositions)


def _projection_mismatches(document: dict[str, object]) -> list[str]:
    mismatches = []
    if not projection_matches(README_EN, render_table(document, "en")):
        mismatches.append("README.md")
    if not projection_matches(README_RU, render_table(document, "ru")):
        mismatches.append("README.ru.md")
    return mismatches


def cmd_validate(_: argparse.Namespace) -> int:
    document, errors = _load_valid_registry()
    if document is not None and not errors:
        _, errors = _load_dispositions(document)
    status = "PASS" if not errors else "INVALID"
    sys.stdout.write(_dump({"status": status, "errors": errors}))
    return 0 if not errors else 4


def cmd_render(args: argparse.Namespace) -> int:
    document, errors = _load_valid_registry()
    if document is None or errors:
        sys.stdout.write(_dump({"status": "INVALID", "errors": errors}))
        return 4

    if args.check:
        mismatches = _projection_mismatches(document)
        status = "PASS" if not mismatches else "PROJECTION_MISMATCH"
        sys.stdout.write(_dump({"status": status, "mismatched_files": mismatches}))
        return 0 if not mismatches else 4

    rendered = ((README_EN, "en"), (README_RU, "ru"))
    written = []
    originals: dict[Path, bytes] = {}
    try:
        outputs = []
        for path, language in rendered:
            original = path.read_bytes()
            source = original.decode("utf-8")
            originals[path] = original
            output = replace_projection(source, render_table(document, language))
            outputs.append((path, output))
        for path, output in outputs:
            path.write_text(output, encoding="utf-8")
            written.append(path.name)
    except (OSError, UnicodeError, ValueError) as exc:
        rollback_errors = []
        for path, original in originals.items():
            try:
                path.write_bytes(original)
            except OSError as rollback_exc:
                rollback_errors.append(f"rollback failed for {path.name}: {rollback_exc}")
        errors = [str(exc), *rollback_errors]
        sys.stdout.write(_dump({"status": "INVALID", "errors": errors}))
        return 4
    sys.stdout.write(_dump({"status": "PASS", "written_files": written}))
    return 0


def cmd_doctor(args: argparse.Namespace) -> int:
    output = Path(args.json_output)
    output.parent.mkdir(parents=True, exist_ok=True)

    document, errors = _load_valid_registry()
    if document is None or errors:
        payload = {"status": "INVALID", "errors": errors}
        output.write_text(_dump(payload), encoding="utf-8")
        return 4

    mismatches = _projection_mismatches(document)
    if mismatches:
        payload = {"status": "PROJECTION_MISMATCH", "mismatched_files": mismatches}
        output.write_text(_dump(payload), encoding="utf-8")
        return 4

    dispositions, errors = _load_dispositions(document)
    if errors:
        output.write_text(_dump({"status": "INVALID", "errors": errors}), encoding="utf-8")
        return 4
    transport = UrllibGitHubTransport()
    report = run_doctor(document, args.owner, transport, dispositions=dispositions)
    output.write_text(_dump(report), encoding="utf-8")

    if args.drift_issue == "write" and report["status"] in {
        "DECLARED_DRIFT",
        "CANDIDATE_UNDECLARED",
    }:
        try:
            report["drift_issue"] = ensure_drift_issue(DRIFT_REPOSITORY, report, transport)
        except GitHubUnavailable as exc:
            report["drift_issue"] = {"status": "UNREACHABLE", "error": str(exc)}
        output.write_text(_dump(report), encoding="utf-8")

    return {
        "PASS": 0,
        "DECLARED_DRIFT": 2,
        "CANDIDATE_UNDECLARED": 2,
        "UNREACHABLE": 3,
    }.get(str(report.get("status")), 4)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Validate and observe the Theseus research-line registry.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    validate = subparsers.add_parser("validate")
    validate.set_defaults(func=cmd_validate)

    render = subparsers.add_parser("render")
    mode = render.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--write", action="store_true")
    render.set_defaults(func=cmd_render)

    doctor = subparsers.add_parser("doctor")
    doctor.add_argument("--owner", required=True)
    doctor.add_argument("--json-output", required=True)
    doctor.add_argument("--drift-issue", choices=("off", "write"), default="off")
    doctor.set_defaults(func=cmd_doctor)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
