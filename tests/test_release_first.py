# SPDX-License-Identifier: Apache-2.0
"""Release-first on main (#109): the manual runs after `release`.

The guidelines' rule is that verification gates `release`, `release` tags main
first, and every main job that builds a versioned artifact depends on it and
uses its `version`, `git-tag` and `commit`. Pull requests keep building their
previews from the candidate.
"""

from __future__ import annotations

import json
import re

from test_mock_evaluators import MANUAL, VERIFY, job
from test_release_gate_race import CONTEXT, allows, condition

POST_RELEASE = ["manual-release"]

RELEASED = CONTEXT | {
    "needs.release.result": "success",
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


def test_release_waits_only_on_verification_not_on_the_manual():
    assert needs("release") == ["verify"]
    assert "needs.manual" not in job(VERIFY, "release")


def test_main_manual_depends_on_the_published_release():
    name = "manual-release"
    assert "release" in needs(name)
    gate = condition(VERIFY, name)
    assert allows(gate, RELEASED)
    for overrides in NOT_RELEASED:
        assert not allows(gate, RELEASED | overrides), overrides


def test_the_main_manual_is_built_from_the_release_outputs():
    manual = job(VERIFY, "manual-release")
    assert needs("manual-release") == ["release"]
    assert "version: ${{ needs.release.outputs.version }}" in manual
    assert "commit: ${{ needs.release.outputs.commit }}" in manual
    assert "semver-version" not in manual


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


def test_pull_requests_keep_building_previews_from_the_candidate():
    manual = job(VERIFY, "manual")
    assert "github.event_name == 'pull_request'" in manual
    assert "version: ${{ needs.version.outputs.semver-version }}" in manual


def test_the_gate_lets_a_main_push_skip_the_pull_request_previews():
    gate = job(VERIFY, "verification-gate")
    allowed = json.loads(re.search(r"ALLOWED_SKIPS: '([^']*)'", gate)[1])
    assert allowed["push"] == ["version", "manual"]
    for name in POST_RELEASE:
        assert name not in gate
