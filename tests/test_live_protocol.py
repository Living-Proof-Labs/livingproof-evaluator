# SPDX-License-Identifier: Apache-2.0
"""Tests for livingproof-evaluator-live/1 descriptor, wire schema, and reference API."""

from __future__ import annotations

import copy
import io
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
from jsonschema import Draft202012Validator
from referencing import Registry, Resource
from referencing.jsonschema import DRAFT202012

from support import ROOT, SCHEMA_ROOT

SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from livingproof_evaluator_schema.live import (
    LIVE_PROTOCOL,
    Open,
    Settled,
    StepSample,
    StepStatus,
    TrialContext,
    TrialEnd,
    run_live,
    run_replay,
)

AJV = ROOT / "tools" / "ajv" / "validate.mjs"


def _registry() -> Registry:
    resources = []
    for path in sorted(SCHEMA_ROOT.glob("*.schema.json")):
        doc = json.loads(path.read_text(encoding="utf-8"))
        resources.append(
            (doc["$id"], Resource.from_contents(doc, default_specification=DRAFT202012))
        )
    return Registry().with_resources(resources)


def _impl_validator() -> Draft202012Validator:
    schema = json.loads((SCHEMA_ROOT / "implementation.schema.json").read_text(encoding="utf-8"))
    return Draft202012Validator(schema, registry=_registry())


def _protocol_validator() -> Draft202012Validator:
    schema = json.loads((SCHEMA_ROOT / "live-protocol.schema.json").read_text(encoding="utf-8"))
    return Draft202012Validator(schema, registry=_registry())


def _ajv_valid(tmp_path: Path, descriptor: dict[str, Any]) -> bool:
    doc = tmp_path / "descriptor.json"
    doc.write_text(json.dumps(descriptor), encoding="utf-8")
    proc = subprocess.run(["node", str(AJV), str(doc)], check=False, capture_output=True, text=True)
    return proc.returncode == 0


def _base_descriptor(*, grading: str = "robot") -> dict[str, Any]:
    return {
        "format": "livingproof-evaluator-implementation/2",
        "id": "scenario",
        "grading": grading,
        "package": {"name": "livingproof-evaluator-scenario"},
        "runtime": {"python": "3.12"},
        "entrypoint": {"module": "livingproof_evaluator_scenario"},
        "arguments": ["{evidence_manifest}", "--out", "{result}"],
        "exit_codes": {"0": "result", "2": "refused"},
        "result": "livingproof-evaluator-result/2.0.0",
    }


def test_live_descriptor_accepts_robot_can_end_trial_and_rejects_none_grading(
    tmp_path: Path,
) -> None:
    validator = _impl_validator()

    robot_live = _base_descriptor(grading="robot")
    robot_live["live"] = {
        "protocol": LIVE_PROTOCOL,
        "arguments": ["--live", "--out", "{result}"],
        "can_end_trial": True,
    }
    assert list(validator.iter_errors(robot_live)) == []
    assert _ajv_valid(tmp_path, robot_live) is True

    none_monitor = _base_descriptor(grading="none")
    none_monitor["live"] = {
        "protocol": LIVE_PROTOCOL,
        "arguments": ["--live", "--out", "{result}"],
        "can_end_trial": False,
    }
    assert list(validator.iter_errors(none_monitor)) == []
    assert _ajv_valid(tmp_path, none_monitor) is True

    none_can_end = copy.deepcopy(none_monitor)
    none_can_end["live"]["can_end_trial"] = True
    errors = list(validator.iter_errors(none_can_end))
    assert errors
    assert any(
        err.validator == "const" and tuple(err.absolute_path) == ("grading",) for err in errors
    )
    assert _ajv_valid(tmp_path, none_can_end) is False


@pytest.mark.parametrize(
    "bad_live",
    [
        {"protocol": "livingproof-evaluator-live/2", "arguments": ["--live", "{result}"]},
        {"protocol": LIVE_PROTOCOL, "arguments": ["--live"]},
        {"protocol": LIVE_PROTOCOL, "arguments": ["--live", "{result}", "{result_dir}"]},
        {"protocol": LIVE_PROTOCOL, "arguments": ["--live", "{result}"], "extra": 1},
    ],
)
def test_live_descriptor_rejects_invalid_live_sections(
    tmp_path: Path, bad_live: dict[str, Any]
) -> None:
    descriptor = _base_descriptor(grading="robot")
    descriptor["live"] = bad_live
    assert list(_impl_validator().iter_errors(descriptor))
    assert _ajv_valid(tmp_path, descriptor) is False


def test_live_protocol_schema_validates_all_wire_messages() -> None:
    validator = _protocol_validator()
    valid_messages = [
        {
            "type": "begin",
            "protocol": LIVE_PROTOCOL,
            "trial": {
                "name": "hallway",
                "duration_s": 10.0,
                "control_dt_s": 0.02,
                "planned_steps": 500,
            },
            "thresholds": {"min_height_m": 0.35},
        },
        {"type": "step", "tick": 1, "time_s": 0.02, "values": {"height_m": 0.5}},
        {"type": "end", "reason": "verdict-settled", "tick": 3},
        {"type": "status", "tick": 1, "state": "open"},
        {
            "type": "settled",
            "tick": 2,
            "verdict": "FAIL",
            "check": "fall",
            "detail": "height dropped below 0.35m",
        },
    ]
    for msg in valid_messages:
        assert list(validator.iter_errors(msg)) == [], msg

    invalid_messages = [
        {"type": "step", "tick": 0, "time_s": 0.0, "values": {}},
        {"type": "status", "tick": 1, "state": "closed"},
        {"type": "settled", "tick": 2, "verdict": "INCONCLUSIVE", "check": "fall", "detail": ""},
        {"type": "settled", "tick": 2, "verdict": "FAIL", "check": "", "detail": ""},
        {"type": "end", "reason": "crash", "tick": 1},
        {"type": "status", "tick": 1, "state": "open", "extra": True},
    ]
    for msg in invalid_messages:
        assert list(validator.iter_errors(msg)), msg


class _FallThresholdEvaluator:
    """Minimal LiveEvaluator that settles FAIL when height_m drops below threshold."""

    def __init__(self) -> None:
        self.min_height = 0.35
        self.fell_tick: int | None = None
        self.steps_seen = 0

    def begin(self, trial: TrialContext) -> None:
        if isinstance(trial.thresholds, dict) and "min_height_m" in trial.thresholds:
            self.min_height = float(trial.thresholds["min_height_m"])

    def on_step(self, sample: StepSample) -> StepStatus:
        self.steps_seen += 1
        if self.fell_tick is None and float(sample.values["height_m"]) < self.min_height:
            self.fell_tick = sample.tick
            return Settled(
                verdict="FAIL",
                check="fall",
                detail=f"height {sample.values['height_m']} < {self.min_height}",
            )
        return Open()

    def finalize(self, end: TrialEnd) -> dict[str, Any]:
        verdict = "FAIL" if self.fell_tick is not None else "PASS"
        return {
            "format": "livingproof-evaluator-result/2.0.0",
            "verdict": verdict,
            "fell_tick": self.fell_tick,
            "steps_seen": self.steps_seen,
            "end_reason": end.reason,
            "end_tick": end.tick,
        }


def test_run_live_and_run_replay_produce_identical_results(tmp_path: Path) -> None:
    validator = _protocol_validator()
    records = [
        {"step": 1, "time_s": 0.02, "values": {"height_m": 0.50}},
        {"step": 2, "time_s": 0.04, "values": {"height_m": 0.20}},
        {"step": 3, "time_s": 0.06, "values": {"height_m": 0.45}},
    ]
    wire_in = (
        "\n".join(
            json.dumps(msg)
            for msg in [
                {
                    "type": "begin",
                    "protocol": LIVE_PROTOCOL,
                    "trial": {
                        "name": "hallway",
                        "duration_s": 10.0,
                        "control_dt_s": 0.02,
                        "planned_steps": 500,
                    },
                    "thresholds": {"min_height_m": 0.35},
                },
                *[
                    {
                        "type": "step",
                        "tick": r["step"],
                        "time_s": r["time_s"],
                        "values": r["values"],
                    }
                    for r in records
                ],
                {"type": "end", "reason": "verdict-settled", "tick": 3},
            ]
        )
        + "\n"
    )

    live_out = tmp_path / "live-result.json"
    stdout = io.StringIO()
    rc = run_live(_FallThresholdEvaluator(), live_out, stdin=io.StringIO(wire_in), stdout=stdout)
    assert rc == 0

    replies = [json.loads(line) for line in stdout.getvalue().splitlines() if line.strip()]
    for reply in replies:
        assert list(validator.iter_errors(reply)) == [], reply
    assert replies == [
        {"type": "status", "tick": 1, "state": "open"},
        {
            "type": "settled",
            "tick": 2,
            "verdict": "FAIL",
            "check": "fall",
            "detail": "height 0.2 < 0.35",
        },
    ]

    trial_file = tmp_path / "trial.json"
    trial_file.write_text(
        json.dumps({"end": "verdict-settled", "records": records}),
        encoding="utf-8",
    )
    manifest_file = tmp_path / "manifest.json"
    manifest_file.write_text(
        json.dumps(
            {
                "trial": {"name": "hallway", "path": "trial.json"},
                "thresholds": {"min_height_m": 0.35},
            }
        ),
        encoding="utf-8",
    )
    replay_out = tmp_path / "replay-result.json"
    assert run_replay(_FallThresholdEvaluator(), manifest_file, replay_out) == 0
    assert live_out.read_bytes() == replay_out.read_bytes()


def test_run_live_refuses_protocol_mismatch_or_missing_begin(tmp_path: Path) -> None:
    out = tmp_path / "result.json"
    bad_begin = json.dumps({"type": "begin", "protocol": "wrong/1", "trial": {"name": "t"}}) + "\n"
    assert (
        run_live(_FallThresholdEvaluator(), out, stdin=io.StringIO(bad_begin), stdout=io.StringIO())
        == 2
    )
    assert not out.exists()

    step_first = json.dumps({"type": "step", "tick": 1, "time_s": 0.02, "values": {}}) + "\n"
    assert (
        run_live(
            _FallThresholdEvaluator(), out, stdin=io.StringIO(step_first), stdout=io.StringIO()
        )
        == 2
    )
    assert not out.exists()
