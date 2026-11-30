# SPDX-License-Identifier: Apache-2.0
"""Re-running only deploy-manual keeps the sealed manual's attempt (#109 follow-up).

The sealed manual records the attempt that built it, and deploy-manual.yml checks
the archive against its `attempt` input. GitHub's "Re-run failed jobs" raises
github.run_attempt for the rerun job only, so deploy-manual must pass the build's
attempt (an output of the manual build), as capability-report does.
"""

from __future__ import annotations

from test_mock_evaluators import VERIFY, job

MANUAL = VERIFY.parent / "manual.yml"


def test_deploy_manual_passes_the_attempt_that_built_the_sealed_manual():
    assert "attempt: ${{ needs.manual-release.outputs.attempt }}" in job(VERIFY, "deploy-manual")


def test_the_manual_build_exposes_the_attempt_it_sealed():
    text = MANUAL.read_text()
    outputs = text[text.index("    outputs:") : text.index("permissions:")]
    assert "attempt:" in outputs
