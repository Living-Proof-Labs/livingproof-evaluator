# SPDX-License-Identifier: Apache-2.0
"""Write one fixed mock result. A mock checks nothing.

``pass`` writes a result that passes: scenario verdict PASS, and no findings.
``fail`` writes a result that fails: scenario verdict FAIL, and one finding in
the verdict tier. ``advisory`` writes an advisory result and records no grade.

The scenario verdict is the fixed marker livingproof-verifier reads. The mock
does not grade a scenario. It cites the evidence manifest and does not read it.
Exit 0 writes a result. Exit 2 refuses an unreadable manifest and writes nothing.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from datetime import UTC, datetime
from pathlib import Path

VERSION = "0.0.0"
RESULT_FORMAT = "livingproof-evaluator-result/2.0.0"
LABEL = "Test fixture only. Mock evaluators check nothing."
ICON = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16">'
    '<rect width="16" height="16" fill="none"/></svg>'
)
MOCKS = {"pass": "Mock pass", "fail": "Mock fail", "advisory": "Mock advisory"}
SLUG = re.compile(r"[a-z][a-z0-9]*(?:-[a-z0-9]+)*")


class Refused(Exception):
    pass


def _descriptor(name: str, title: str) -> dict:
    descriptor = {
        "title": title,
        "purpose": f"{LABEL} {title} is a test fixture. It checks nothing.",
        "version": VERSION,
        "tier": "observation" if name == "advisory" else "verdict",
        "kind": "Test fixture",
        "icon": ICON,
        "icon_accessible_name": title,
    }
    if name == "pass":
        descriptor["success_copy"] = f"{LABEL} {title} passed because it always passes."
    elif name == "fail":
        descriptor["findings"] = [
            {
                "text": f"{LABEL} {title} always fails.",
                "severity": "Needs attention",
            }
        ]
    return descriptor


def result(name: str, manifest: Path, started: datetime, evaluator_id: str | None = None) -> dict:
    if evaluator_id is not None and SLUG.fullmatch(evaluator_id) is None:
        raise ValueError(
            f"invalid evaluator id {evaluator_id!r}: expected lowercase slug like 'mock-evaluator'"
        )
    title = MOCKS[name]
    try:
        data = manifest.read_bytes()
    except OSError as exc:
        raise Refused(f"unreadable evidence manifest: {exc}") from exc
    stamp = "%Y-%m-%dT%H:%M:%SZ"
    resolved_id = f"mock-evaluator-{name}" if evaluator_id is None else evaluator_id
    document = {
        "format": RESULT_FORMAT,
        "evaluator": {
            "id": resolved_id,
            "version": VERSION,
            "execution": "deterministic",
            "display_name": title,
            "publisher": "Living Proof Labs (mock)",
            "icon": ICON,
        },
        "inputs": [
            {
                "role": "evidence-manifest",
                "uri": manifest.name,
                "sha256": hashlib.sha256(data).hexdigest(),
            }
        ],
        "timestamps": {
            "started_at": started.strftime(stamp),
            "completed_at": datetime.now(UTC).strftime(stamp),
        },
        "descriptor": _descriptor(name, title),
    }
    if name == "advisory":
        document["advisory"] = {
            "summary": f"{LABEL} {title} checked nothing and recorded no grade.",
            "details": (
                f"{LABEL} {title} is a test fixture. It writes this fixed observation "
                "and does not grade."
            ),
        }
    else:
        verdict = "PASS" if name == "pass" else "FAIL"
        word = "passes" if name == "pass" else "fails"
        document["scenario"] = {
            "verdict": verdict,
            "summary": f"{LABEL} {title} always {word}.",
        }
    return document


def _slug(value: str) -> str:
    if SLUG.fullmatch(value) is None:
        raise argparse.ArgumentTypeError(
            f"invalid evaluator id {value!r}: expected lowercase slug matching "
            "[a-z][a-z0-9]*(?:-[a-z0-9]+)*, e.g. 'mock-evaluator'"
        )
    return value


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m livingproof_evaluator_mock",
        description=(
            "Write a fixed test-fixture result. pass always passes, fail always fails, "
            "and advisory records no grade. A mock checks nothing."
        ),
    )
    parser.add_argument("--mock", choices=sorted(MOCKS), required=True)
    parser.add_argument(
        "--id",
        type=_slug,
        default=None,
        dest="evaluator_id",
        help="Override evaluator.id (lowercase slug; defaults to mock-evaluator-<mock>).",
    )
    parser.add_argument("evidence_manifest", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    started = datetime.now(UTC)
    try:
        document = result(args.mock, args.evidence_manifest, started, args.evaluator_id)
    except Refused as exc:
        print(f"{MOCKS[args.mock]} refused: {exc}", file=sys.stderr)
        return 2
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(document, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
