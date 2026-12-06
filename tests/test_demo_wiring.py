# SPDX-License-Identifier: Apache-2.0
"""Workflow wiring for the mock evaluators' demo reports site (issue 98), added in verification.

Pins what the gate may skip, that a replay rebuilds the manual without the demo,
and that on main the demo run and manual follow the release (#109).
"""

from __future__ import annotations

import json
import re

import pytest

from test_mock_evaluators import MANUAL, VERIFY, job
from test_verification_gate import GATE_NEEDS, _run_gate

REPLAY = VERIFY.parent / "replay-manual.yml"


@pytest.mark.skip(
    reason="Demo jobs are off until #182: https://github.com/Living-Proof-Labs/livingproof-evaluator/issues/182"
)
def test_the_gate_skips_the_pull_request_demo_run_and_manual_only_outside_pull_requests():
    gate = job(VERIFY, "verification-gate")
    allowed = json.loads(re.search(r"ALLOWED_SKIPS: '([^']*)'", gate)[1])
    assert allowed == {
        "merge_group": ["version", "demo-run", "manual"],
        "push": ["version", "demo-run", "manual"],
    }
    assert "if: github.event_name == 'pull_request'" in job(VERIFY, "demo-run")


def test_a_skipped_or_failed_demo_run_fails_the_gate_outside_the_merge_queue():
    for event in ("pull_request", "workflow_dispatch", "schedule"):
        for bad in ("skipped", "failure", "cancelled"):
            results = {name: "success" for name in GATE_NEEDS}
            results["demo-run"] = bad
            assert _run_gate(results, event).returncode != 0, (event, bad)
    results = {name: "success" for name in GATE_NEEDS}
    results.update({"version": "skipped", "demo-run": "skipped", "manual": "skipped"})
    assert _run_gate(results, "merge_group").returncode == 0
    results["verify"] = "skipped"
    assert _run_gate(results, "merge_group").returncode != 0


def test_a_replay_builds_the_manual_without_the_demo():
    assert "demo-reports-artifact" not in REPLAY.read_text()
    text = MANUAL.read_text()
    assert re.search(r"demo-reports-artifact:\n(?:\s+.*\n)*?\s+required: false", text)
    assert "default: ''" in text
    steps = re.findall(r"- name: ([^\n]+)\n\s+if: ([^\n]+)", text)
    demo = [condition for name, condition in steps if "demo" in name.lower()]
    assert demo == ["inputs.demo-reports-artifact != ''"] * 2


def test_each_manual_and_the_deploy_wait_on_a_successful_demo_run():
    manual = job(VERIFY, "manual")
    assert re.search(r"needs: \[[^\]]*\bdemo-run\b", manual)
    assert "needs.demo-run.result == 'success'" in manual
    released = job(VERIFY, "manual-release")
    assert re.search(r"needs: \[[^\]]*\bdemo-run-release\b", released)
    assert "needs.demo-run-release.result == 'success'" in released
    deploy = job(VERIFY, "deploy-manual")
    assert re.search(r"needs: \[[^\]]*\bmanual-release\b", deploy)
    assert "needs.release.outputs.published == 'true'" in deploy
