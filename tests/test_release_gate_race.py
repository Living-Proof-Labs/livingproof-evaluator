# SPDX-License-Identifier: Apache-2.0
"""Exercise the real release condition as main advances during Verify (#44)."""

from __future__ import annotations

import os
import re
import urllib.request

import pytest

from test_release_workflow import RELEASE, VERIFY, _guidelines_pins, _job


def condition(path, name) -> str:
    job = _job(path.read_text(), name)
    match = re.search(r"    if: >-\n((?:      .*\n)+)", job)
    assert match
    return match.group(1).strip()


def allows(expr: str, context: dict) -> bool:
    """Evaluate the exact workflow condition, rejecting unsupported syntax."""
    clauses = [clause.strip() for clause in expr.split("&&")]
    # With no explicit status check GitHub adds an implicit success(), so an
    # intentionally skipped ancestor can block a job despite its direct needs succeeding.
    if "!cancelled()" not in clauses and (
        context.get("ancestor_skipped") or context.get("cancelled")
    ):
        return False
    results = []
    for clause in clauses:
        if clause == "!cancelled()":
            results.append(not context.get("cancelled", False))
            continue
        if clause == "github.ref_protected":
            results.append(context.get("github.ref_protected") is True)
            continue
        match = re.fullmatch(
            r"\s*([\w.-]+)\s*(==|!=)\s*('[^']*'|[\w.-]+|format\('v\{0\}', [\w.-]+\))\s*",
            clause,
        )
        assert match, clause
        left, operation, right = match.groups()
        if right.startswith("format"):
            expected = "v" + context.get(right.removesuffix(")").split(", ")[1], "")
        else:
            expected = right[1:-1] if right.startswith("'") else context.get(right, "")
        equal = context.get(left, "") == expected
        results.append(equal if operation == "==" else not equal)
    return all(results)


CONTEXT = {
    "github.repository": "Living-Proof-Labs/livingproof-evaluator",
    "github.event_name": "push",
    "github.ref": "refs/heads/main",
    "github.sha": "head",
    "github.ref_protected": True,
    "github.run_id": "100",
    "github.run_attempt": "3",
    "needs.verify.result": "success",
    "needs.release.result": "success",
    "needs.manual-release.result": "success",
    "needs.release.outputs.published": "true",
    "needs.release.outputs.git-tag": "v1.8.7",
    "needs.release.outputs.version": "1.8.7",
    "needs.release.outputs.commit": "head",
    "needs.manual-release.outputs.artifact-id": "42",
    "needs.manual-release.outputs.digest": "a" * 64,
}


BAD_CONTEXTS = [
    {"github.event_name": "workflow_run"},
    {"github.event_name": "pull_request"},
    {"github.event_name": "workflow_dispatch"},
    {"github.event_name": "merge_group"},
    {"github.ref": "refs/heads/feature"},
    {"needs.verify.result": "failure"},
    {"needs.verify.result": "skipped"},
]


@pytest.mark.parametrize("overrides", BAD_CONTEXTS)
def test_only_a_verified_main_push_releases(overrides):
    gate = condition(VERIFY, "release")
    assert allows(gate, CONTEXT)
    assert not allows(gate, CONTEXT | overrides)


def test_removing_any_gate_clause_admits_an_invalid_context():
    clauses = condition(VERIFY, "release").split("&&")
    for index in range(len(clauses)):
        if clauses[index].strip() == "!cancelled()":
            continue  # Removing the explicit status function instead suppresses valid work.
        weakened = "&&".join(clauses[:index] + clauses[index + 1 :])
        assert any(allows(weakened, CONTEXT | case) for case in BAD_CONTEXTS), clauses[index]


@pytest.mark.parametrize(
    "overrides",
    [
        {"github.event_name": "pull_request"},
        {"github.ref": "refs/heads/feature"},
        {"needs.release.result": "skipped"},
        {"needs.manual-release.result": "failure"},
        {"needs.release.outputs.published": "false"},
        {"needs.release.outputs.git-tag": "v1.8.6"},
        {"needs.release.outputs.version": "1.8.6"},
        {"needs.release.outputs.commit": "old"},
        {"needs.manual-release.outputs.artifact-id": ""},
        {"needs.manual-release.outputs.digest": ""},
    ],
)
def test_pages_only_consumes_an_exact_published_stable_release(overrides):
    gate = condition(VERIFY, "deploy-manual")
    assert allows(gate, CONTEXT)
    assert not allows(gate, CONTEXT | overrides)


@pytest.mark.parametrize("event", ["merge_group", "push"])
def test_verify_keeps_running_after_the_forecast_is_intentionally_skipped(event):
    gate = condition(VERIFY, "verify")
    context = {
        "github.event_name": event,
        "ancestor_skipped": True,
        "needs.package-candidate.result": "success",
    }
    assert allows(gate, context)
    assert not allows(gate, context | {"cancelled": True})
    for rejected in ("skipped", "failure", "cancelled"):
        assert not allows(gate, context | {"needs.package-candidate.result": rejected})


@pytest.mark.parametrize("name", ["release", "manual-release", "deploy-manual"])
def test_protected_main_release_chain_survives_skipped_forecast(name):
    gate = condition(VERIFY, name)
    context = CONTEXT | {"ancestor_skipped": True}
    assert allows(gate, context)
    assert not allows(gate, context | {"cancelled": True})


def test_release_child_still_requires_trusted_same_source():
    for name in ("current-main", "release"):
        gate = condition(RELEASE, name)
        assert allows(gate, CONTEXT)
        for invalid in ("pull_request", "workflow_dispatch", "workflow_run"):
            assert not allows(gate, CONTEXT | {"github.event_name": invalid})
        assert not allows(gate, CONTEXT | {"github.ref": "refs/heads/feature"})
        assert not allows(gate, CONTEXT | {"github.ref_protected": False})
        assert not allows(gate, CONTEXT | {"github.repository": "fork/livingproof-evaluator"})


@pytest.mark.skipif(not os.environ.get("LIVINGPROOF_NETWORK"), reason="set LIVINGPROOF_NETWORK=1")
def test_pinned_shared_release_checks_out_and_asserts_github_sha() -> None:
    """Default checkout uses the event SHA even if main moves while queued.

    Pin the shared runner's existing guard and non-cancelling concurrency too;
    no new privileged repository steps are needed in the caller.
    """
    [(sha, _tag)] = _guidelines_pins(RELEASE.read_text())

    def raw(path: str) -> str:
        url = f"https://raw.githubusercontent.com/Living-Proof-Labs/collaboration-guidelines/{sha}/{path}"
        with urllib.request.urlopen(url, timeout=30) as response:
            return response.read().decode()

    workflow = raw(".github/workflows/semantic-release.yml")
    assert "cancel-in-progress: false" in workflow
    assert "if: github.ref == 'refs/heads/main'" in workflow
    checkout = re.search(r"- uses: actions/checkout@[^\n]+\n((?:        .*\n)+)", workflow)
    assert checkout
    assert "ref:" not in checkout.group(1)
    assert "fetch-depth: 0" in checkout.group(1)
    assert "persist-credentials: false" in checkout.group(1)


def test_package_and_publish_require_the_exact_protected_release():
    context = CONTEXT | {
        "needs.release.outputs.draft-created": "true",
        "needs.package.result": "success",
        "needs.package.outputs.artifact-id": "75",
    }
    for name in ("package", "publish"):
        gate = condition(RELEASE, name)
        assert allows(gate, context)
        for rejected in (
            {"github.event_name": "pull_request"},
            {"github.repository": "fork/livingproof-evaluator"},
            {"github.ref_protected": False},
            {"needs.release.outputs.commit": "old"},
        ):
            assert not allows(gate, context | rejected)
    assert not allows(
        condition(RELEASE, "package"), context | {"needs.release.outputs.draft-created": "false"}
    )
    assert not allows(
        condition(RELEASE, "publish"), context | {"needs.package.outputs.artifact-id": ""}
    )
