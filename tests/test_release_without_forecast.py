# SPDX-License-Identifier: Apache-2.0
"""Release-first without a pre-release forecast on main (#109), added in verification.

collaboration-guidelines v9.10.11 docs/releases.md L175-180: on normal main pushes,
do not resolve a separate forecast before `release`; run `release` after
verification and pass its outputs downstream. L163-167: `expected-version` and
`expected-commit` belong to the retired pre-release design and are not used in new
or updated workflows. Pull requests (and replay-tag retries) keep the candidate.
"""

from __future__ import annotations

import re

from test_mock_evaluators import VERIFY, job

RELEASE_WORKFLOW = VERIFY.parent / "release.yml"
POST_RELEASE = ["release", "demo-run-release", "manual-release", "deploy-manual"]


def _runs(expr: str, context: dict) -> bool:
    """Evaluate a one-line `if:` made of ==/!= clauses joined by || and && (no parentheses)."""
    assert "(" not in expr, expr

    def clause(text: str) -> bool:
        match = re.fullmatch(r"\s*([\w.-]+)\s*(==|!=)\s*'([^']*)'\s*", text)
        assert match, text
        left, operation, right = match.groups()
        return (context.get(left, "") == right) is (operation == "==")

    return any(all(clause(part) for part in alt.split("&&")) for alt in expr.split("||"))


def test_the_candidate_forecast_does_not_run_on_main_pushes():
    condition = re.search(r"^    if: (.+)$", job(VERIFY, "version"), re.MULTILINE)
    assert condition, "version needs a one-line if that excludes main pushes"
    push = {"github.event_name": "push", "github.ref": "refs/heads/main", "github.base_ref": ""}
    pull = {"github.event_name": "pull_request", "github.base_ref": "main"}
    assert not _runs(condition[1], push)
    assert _runs(condition[1], pull)


def test_release_and_the_jobs_after_it_use_no_forecast_outputs():
    for name in POST_RELEASE:
        body = job(VERIFY, name)
        assert "needs.version." not in body, name
        needs = re.search(r"^    needs: \[?([^\]\n]+)\]?$", body, re.MULTILINE)[1]
        assert "version" not in [item.strip() for item in needs.split(",")], name


def test_the_release_writer_gets_no_deprecated_expected_inputs():
    text = RELEASE_WORKFLOW.read_text()
    assert "expected-version" not in text
    assert "expected-commit" not in text
