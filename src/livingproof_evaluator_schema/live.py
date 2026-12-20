# SPDX-License-Identifier: Apache-2.0
"""Reference Python API for livingproof-evaluator-live/1 live and replay evaluators.

An evaluator author implements LiveEvaluator once and runs it either:
- live alongside a closed-loop trial via run_live (speaking NDJSON over stdin/stdout), or
- offline on a recorded trial via run_replay (feeding the recorded evidence manifest
  through the exact same begin / on_step / finalize calls).
"""

from __future__ import annotations

import json
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal, Protocol, TextIO

LIVE_PROTOCOL = "livingproof-evaluator-live/1"

_END_REASON_MAP = {
    "time_limit": "time-limit",
    "time-limit": "time-limit",
    "crossed_exit": "mission-done",
    "mission-done": "mission-done",
    "left_hallway": "left-world",
    "left_world": "left-world",
    "left-world": "left-world",
    "verdict_settled": "verdict-settled",
    "verdict-settled": "verdict-settled",
}


@dataclass(frozen=True)
class TrialContext:
    """Trial metadata and static inputs delivered in the begin message."""

    trial: dict[str, Any]
    scenario: Any = None
    world: Any = None
    thresholds: Any = None
    robot: Any = None
    simulator: Any = None

    @classmethod
    def from_begin_message(cls, message: dict[str, Any]) -> TrialContext:
        return cls(
            trial=dict(message["trial"]),
            scenario=message.get("scenario"),
            world=message.get("world"),
            thresholds=message.get("thresholds"),
            robot=message.get("robot"),
            simulator=message.get("simulator"),
        )


@dataclass(frozen=True)
class StepSample:
    """One control-period observation delivered in a step message or recorded trial."""

    tick: int
    time_s: float
    values: dict[str, Any]


@dataclass(frozen=True)
class Open:
    """Reply indicating the evaluator verdict is still open at this tick."""


@dataclass(frozen=True)
class Settled:
    """Reply indicating the evaluator verdict has permanently settled at this tick."""

    verdict: Literal["FAIL", "PASS"]
    check: str
    detail: str = ""


StepStatus = Open | Settled


@dataclass(frozen=True)
class TrialEnd:
    """Final trial end notification delivered in the end message."""

    reason: str
    tick: int


class LiveEvaluator(Protocol):
    """Protocol implemented by evaluators that support both live streaming and offline replay."""

    def begin(self, trial: TrialContext) -> None: ...

    def on_step(self, sample: StepSample) -> StepStatus: ...

    def finalize(self, end: TrialEnd) -> dict[str, Any]: ...


def wire_end_reason(trial_end: str | None) -> str:
    """Translate a recorded trial file end word into the live wire end.reason."""
    if not trial_end:
        return "time-limit"
    return _END_REASON_MAP.get(trial_end, trial_end)


def _write_result(result_path: Path, document: dict[str, Any]) -> None:
    result_path.parent.mkdir(parents=True, exist_ok=True)
    result_path.write_text(
        json.dumps(document, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
    )


def run_live(
    evaluator: LiveEvaluator,
    result_path: Path,
    *,
    stdin: TextIO | None = None,
    stdout: TextIO | None = None,
) -> int:
    """Run evaluator over the livingproof-evaluator-live/1 NDJSON stdin/stdout protocol.

    Returns 0 after writing result_path on end, or 2 if the input stream violates the protocol.
    Once evaluator.on_step returns Settled, the runner emits that one settled reply and never
    un-settles or emits a second reply, while continuing to deliver subsequent steps until end.
    """
    in_stream = sys.stdin if stdin is None else stdin
    out_stream = sys.stdout if stdout is None else stdout

    began = False
    settled = False

    for raw_line in in_stream:
        stripped = raw_line.strip()
        if not stripped:
            continue
        try:
            msg = json.loads(stripped)
        except json.JSONDecodeError:
            return 2
        if not isinstance(msg, dict):
            return 2

        msg_type = msg.get("type")
        if not began:
            if msg_type != "begin" or msg.get("protocol") != LIVE_PROTOCOL:
                return 2
            if not isinstance(msg.get("trial"), dict):
                return 2
            evaluator.begin(TrialContext.from_begin_message(msg))
            began = True
            continue

        if msg_type == "step":
            tick = msg.get("tick")
            time_s = msg.get("time_s")
            values = msg.get("values")
            if (
                not isinstance(tick, int)
                or isinstance(tick, bool)
                or tick < 1
                or not isinstance(time_s, (int, float))
                or isinstance(time_s, bool)
                or not isinstance(values, dict)
            ):
                return 2
            status = evaluator.on_step(StepSample(tick=tick, time_s=float(time_s), values=values))
            if not settled:
                if isinstance(status, Settled):
                    if status.verdict not in ("FAIL", "PASS") or not status.check.strip():
                        return 2
                    reply: dict[str, Any] = {
                        "type": "settled",
                        "tick": tick,
                        "verdict": status.verdict,
                        "check": status.check,
                        "detail": status.detail,
                    }
                    settled = True
                elif isinstance(status, Open):
                    reply = {"type": "status", "tick": tick, "state": "open"}
                else:
                    return 2
                out_stream.write(json.dumps(reply, allow_nan=False) + "\n")
                out_stream.flush()
            continue

        if msg_type == "end":
            reason = msg.get("reason")
            tick = msg.get("tick")
            if (
                not isinstance(reason, str)
                or not reason
                or not isinstance(tick, int)
                or isinstance(tick, bool)
                or tick < 0
            ):
                return 2
            document = evaluator.finalize(TrialEnd(reason=reason, tick=tick))
            _write_result(Path(result_path), document)
            return 0

        return 2

    return 2


def run_replay(
    evaluator: LiveEvaluator,
    evidence_manifest: Path,
    result_path: Path,
) -> int:
    """Replay a recorded trial evidence manifest through evaluator and write result_path."""
    manifest_path = Path(evidence_manifest)
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    trial_meta = manifest.get("trial")
    if not isinstance(trial_meta, dict) or not isinstance(trial_meta.get("path"), str):
        return 2

    trial_path = manifest_path.parent / trial_meta["path"]
    trial_doc = json.loads(trial_path.read_text(encoding="utf-8"))
    if isinstance(trial_doc, dict):
        records = trial_doc.get("records")
        raw_end = trial_doc.get("end")
    elif isinstance(trial_doc, list):
        records = trial_doc
        raw_end = None
    else:
        return 2

    if not isinstance(records, list):
        return 2

    ctx = TrialContext(
        trial=dict(trial_meta),
        scenario=manifest.get("scenario"),
        world=manifest.get("world"),
        thresholds=manifest.get("thresholds"),
        robot=manifest.get("robot"),
        simulator=manifest.get("simulator"),
    )
    evaluator.begin(ctx)

    last_tick = 0
    for index, record in enumerate(records, start=1):
        if not isinstance(record, dict):
            return 2
        tick = record.get("step", index)
        time_s = record.get("time_s", 0.0)
        values = record.get("values")
        if not isinstance(values, dict):
            return 2
        last_tick = int(tick)
        evaluator.on_step(StepSample(tick=last_tick, time_s=float(time_s), values=values))

    document = evaluator.finalize(TrialEnd(reason=wire_end_reason(raw_end), tick=last_tick))
    _write_result(Path(result_path), document)
    return 0
