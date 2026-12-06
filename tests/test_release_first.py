# SPDX-License-Identifier: Apache-2.0
"""Release-first on main (#109): the demo run and the manual run after `release`.

The guidelines' rule is that verification gates `release`, `release` tags main
first, and every main job that builds a versioned artifact depends on it and
uses its `version`, `git-tag` and `commit`. Pull requests keep building their
previews from the candidate.
"""

from __future__ import annotations

import json
import re

import pytest

from test_mock_evaluators import ACTION, MANUAL, VERIFY, job
from test_release_gate_race import CONTEXT, allows, condition

POST_RELEASE = ["demo-run-release", "manual-release"]

RELEASED = CONTEXT | {
    "needs.release.result": "success",
    "needs.demo-run-release.result": "success",
}

NOT_RELEASED = [
    {"github.event_name": "pull_request"},
    {"github.event_name": "merge_group"},
    {"github.ref": "refs/heads/feature"},
    {"needs.release.result": "skipped"},
    {"needs.release.outputs.published": "false"},
    {"needs.release.outputs.version": "", "needs.release.outputs.git-tag": ""},
    {"needs.release.outputs.git-tag": "v1.8.6"},
    {"needs.release.outputs.commit": "old"},
]


def needs(name: str) -> list[str]:
    match = re.search(r"^    needs: \[?([^\]\n]+)\]?$", job(VERIFY, name), re.MULTILINE)
    assert match, name
    return sorted(item.strip() for item in match[1].split(","))


def test_release_waits_only_on_verification_not_on_the_demo_run_or_manual():
    assert needs("release") == ["verify"]
    assert "needs.manual" not in job(VERIFY, "release")


@pytest.mark.parametrize(
    "name",
    [
        pytest.param(
            "demo-run-release",
            marks=pytest.mark.skip(
                reason="Demo jobs are off until #182: https://github.com/Living-Proof-Labs/livingproof-evaluator/issues/182"
            ),
        ),
        "manual-release",
    ],
)
def test_main_demo_run_and_manual_depend_on_the_published_release(name):
    assert "release" in needs(name)
    gate = condition(VERIFY, name)
    assert allows(gate, RELEASED)
    for overrides in NOT_RELEASED:
        assert not allows(gate, RELEASED | overrides), overrides


def test_the_main_demo_run_declares_the_mocks_at_the_release_tag():
    demo = job(VERIFY, "demo-run-release")
    pr = job(VERIFY, "demo-run")
    pin = re.search(rf"uses: {ACTION}/\.github/workflows/report\.yml@\S+ # \S+", pr)[0]
    assert pin in demo
    declared = re.findall(r"^\s+- (Living-Proof-Labs/.+)$", demo, re.MULTILINE)
    tag = "${{ needs.release.outputs.git-tag }}"
    assert declared == [
        f"Living-Proof-Labs/livingproof-evaluator@{tag}/mock/mock-evaluator-{name}.json"
        for name in ("a", "b")
    ]
    assert "github.sha" not in "".join(declared)
    assert "semver-version" not in demo
    # The run's ref stays the G1 robot's commit; only the evaluator lines carry the tag.
    assert "repository: Living-Proof-Labs/livingproof-unitree-g1" in demo
    assert re.search(r"^      ref: [0-9a-f]{40}$", demo, re.MULTILINE)


def test_the_main_manual_is_built_from_the_release_outputs():
    manual = job(VERIFY, "manual-release")
    assert "demo-run-release" in needs("manual-release")
    assert "version: ${{ needs.release.outputs.version }}" in manual
    assert "commit: ${{ needs.release.outputs.commit }}" in manual
    assert "semver-version" not in manual
    assert "demo-reports-artifact: demo-verification-report" in manual


def test_pages_deploys_the_manual_built_after_the_release():
    deploy = job(VERIFY, "deploy-manual")
    assert "manual-release" in needs("deploy-manual")
    assert "artifact_id: ${{ needs.manual-release.outputs.artifact-id }}" in deploy
    assert "digest: ${{ needs.manual-release.outputs.digest }}" in deploy
    assert "needs.manual." not in deploy


def test_pages_deploys_with_the_attempt_the_manual_was_sealed_with():
    # Re-running only deploy-manual is attempt N+1; the seal carries attempt N (#121).
    deploy = job(VERIFY, "deploy-manual")
    assert "attempt: ${{ needs.manual-release.outputs.attempt }}" in deploy
    assert "github.run_attempt" not in deploy
    manual = MANUAL.read_text()
    assert "value: ${{ jobs.build.outputs.attempt }}" in manual
    assert "attempt: ${{ steps.seal.outputs.attempt }}" in manual
    assert 'echo "attempt=$PLAN_ATTEMPT" >> "$GITHUB_OUTPUT"' in job(MANUAL, "build")


@pytest.mark.skip(
    reason="Demo jobs are off until #182: https://github.com/Living-Proof-Labs/livingproof-evaluator/issues/182"
)
def test_pull_requests_keep_building_previews_from_the_candidate():
    assert "if: github.event_name == 'pull_request'" in job(VERIFY, "demo-run")
    pr_commit = "${{ github.event.pull_request.head.sha }}"
    declared = re.findall(r"^\s+- (Living-Proof-Labs/.+)$", job(VERIFY, "demo-run"), re.MULTILINE)
    assert all(f"@{pr_commit}/" in line for line in declared)
    manual = job(VERIFY, "manual")
    assert "github.event_name == 'pull_request'" in manual
    assert "version: ${{ needs.version.outputs.semver-version }}" in manual


def test_the_gate_lets_a_main_push_skip_the_pull_request_previews():
    gate = job(VERIFY, "verification-gate")
    allowed = json.loads(re.search(r"ALLOWED_SKIPS: '([^']*)'", gate)[1])
    assert allowed["push"] == ["version", "demo-run", "manual"]
    for name in POST_RELEASE:
        assert name not in gate


def _action_call(name: str) -> tuple[str, str]:
    """The Action pin and `with:` inputs, with the evaluator lines' commit or tag blanked."""
    body = job(VERIFY, name)
    uses = re.search(r"^    uses: (.+)$", body, re.MULTILINE)[1]
    inputs = re.search(r"^    with:\n((?:      .*\n)+)", body, re.MULTILINE)[1]
    evaluator = r"^(\s+- Living-Proof-Labs/livingproof-evaluator@).+?(/mock/[\w.-]+)$"
    assert len(re.findall(evaluator, inputs, re.MULTILINE)) == 2, name
    return uses, re.sub(evaluator, r"\1<ref>\2", inputs, flags=re.MULTILINE)


def test_the_preview_and_release_demo_runs_differ_only_in_the_evaluator_lines():
    pr_uses, pr_inputs = _action_call("demo-run")
    release_uses, release_inputs = _action_call("demo-run-release")
    assert release_uses == pr_uses
    assert release_inputs == pr_inputs
    for key in ("definitions", "repository", "ref", "artifact-name", "evaluators"):
        assert re.search(rf"^      {key}: ", pr_inputs, re.MULTILINE), key
