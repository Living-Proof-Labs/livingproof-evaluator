# SPDX-License-Identifier: Apache-2.0
"""Mock evaluators and their demo reports site (issue 98).

Two plainly fake advisory evaluators write card information only. The released
Reports Action runs them on one G1 hallway run. Pull requests build the site as a
check; only a released main push deploys it inside the sealed manual.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
import tomllib

import pytest

from support import ROOT, SCHEMA_ROOT, load_json, schema_errors

MOCKS = {"a": "Mock Evaluator A", "b": "Mock Evaluator B"}
LABEL = "demo data from mock evaluators"
ACTION = "Living-Proof-Labs/verification-reports-action"
VERIFY = ROOT / ".github/workflows/verify.yml"
MANUAL = ROOT / ".github/workflows/manual.yml"
DEMO_DOC = ROOT / "docs/demo-reports.md"


def descriptor(name: str) -> dict:
    return load_json(ROOT / "mock" / f"mock-evaluator-{name}.json")


def job(path, name: str) -> str:
    """The text of one top-level job block in a workflow file."""
    text = path.read_text()
    match = re.search(
        rf"^  {re.escape(name)}:\n(.*?)(?=^  [\w-]+:\n|\Z)", text, re.MULTILINE | re.DOTALL
    )
    assert match, name
    return match[1]


@pytest.mark.parametrize("name", sorted(MOCKS))
def test_mock_descriptor_is_a_valid_advisory_implementation(name):
    document = descriptor(name)
    assert schema_errors(load_json(SCHEMA_ROOT / "implementation.schema.json"), document) == []
    assert document["id"] == f"mock-evaluator-{name}"
    assert "kind" not in document
    assert document["grading"] == "none"
    project = tomllib.loads((ROOT / "pyproject.toml").read_text())
    # The loader installs this repository's root at the descriptor's commit.
    assert document["package"]["name"] == project["project"]["name"]
    assert project["build-system"]["build-backend"]
    module = document["entrypoint"]["module"]
    assert "mock" in module
    packages = project["tool"]["hatch"]["build"]["targets"]["wheel"]["packages"]
    assert f"src/{module}" in packages
    assert (ROOT / "src" / module / "__main__.py").is_file()


def _evidence(tmp_path, count=2):
    evidence = tmp_path / "evidence"
    evidence.mkdir()
    results = []
    for index in range(1, count + 1):
        data = json.dumps({"trial": index}).encode()
        (evidence / f"trial-{index:02d}.json").write_bytes(data)
        results.append(
            {
                "index": index,
                "path": f"trial-{index:02d}.json",
                "sha256": hashlib.sha256(data).hexdigest(),
            }
        )
    manifest = evidence / "manifest.json"
    manifest.write_text(
        json.dumps({"format": "livingproof-hallway-evidence/2.0.0", "trials": {"results": results}})
    )
    return manifest, results


def _run(name, manifest, out):
    document = descriptor(name)
    values = {"evidence_manifest": str(manifest), "result": str(out)}
    arguments = [
        re.sub(r"\{(\w+)\}", lambda match: values[match[1]], item)
        for item in document["arguments"]
        if isinstance(item, str)
    ]
    env = dict(os.environ, PYTHONPATH=str(ROOT / "src"))
    return subprocess.run(
        [sys.executable, "-m", document["entrypoint"]["module"], *arguments],
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )


@pytest.mark.parametrize("name", sorted(MOCKS))
def test_mock_writes_a_trial_bound_card_only_result(tmp_path, name):
    manifest, results = _evidence(tmp_path)
    out = tmp_path / "out" / "result.json"
    completed = _run(name, manifest, out)
    assert completed.returncode == 0, completed.stderr
    document = json.loads(out.read_text())
    assert schema_errors(load_json(SCHEMA_ROOT / "evaluator-result.schema.json"), document) == []
    assert document["format"] == descriptor(name)["result"]
    assert document["evaluator"]["id"] == descriptor(name)["id"]
    assert document["descriptor"]["title"] == MOCKS[name]
    assert LABEL in document["descriptor"]["purpose"].lower()
    assert LABEL in document["advisory"]["summary"].lower()
    assert document["advisory"]["trials"] == [
        {"index": item["index"], "observation_sha256": item["sha256"]} for item in results
    ]
    # Card information only: no details file, no scenario or integrity payload.
    assert set(document["advisory"]) == {"summary", "details", "trials"}
    assert "scenario" not in document and "integrity" not in document


def test_mock_refuses_an_observation_that_does_not_match_its_digest(tmp_path):
    manifest, _ = _evidence(tmp_path, count=1)
    (manifest.parent / "trial-01.json").write_text("changed")
    out = tmp_path / "out" / "result.json"
    completed = _run("a", manifest, out)
    assert completed.returncode == 2
    assert descriptor("a")["exit_codes"]["2"] == "refused"
    assert not out.exists()


def _action_pins() -> set[str]:
    text = VERIFY.read_text() + MANUAL.read_text()
    return set(re.findall(rf"uses: {ACTION}/[\w./-]+@([0-9a-f]{{40}})", text))


@pytest.mark.skip(
    reason="Demo jobs are off until #182: https://github.com/Living-Proof-Labs/livingproof-evaluator/issues/182"
)
def test_demo_run_uses_the_released_action_with_only_the_mocks():
    demo = job(VERIFY, "demo-run")
    assert re.search(rf"uses: {ACTION}/\.github/workflows/report\.yml@[0-9a-f]{{40}} # ", demo)
    assert len(_action_pins()) == 1, "report.yml and site must use one Action commit"
    commit = "${{ github.event.pull_request.head.sha }}"
    declared = re.findall(r"^\s+- (Living-Proof-Labs/.+)$", demo, re.MULTILINE)
    assert declared == [
        f"Living-Proof-Labs/livingproof-evaluator@{commit}/mock/mock-evaluator-{name}.json"
        for name in sorted(MOCKS)
    ]
    assert "repository: Living-Proof-Labs/livingproof-unitree-g1" in demo
    assert re.search(r"^      ref: [0-9a-f]{40}$", demo, re.MULTILINE)
    assert "comment:" not in demo
    gate = job(VERIFY, "verification-gate")
    assert re.search(r"needs: \[[^\]]*\bdemo-run\b", gate)
    assert re.search(r"needs: \[[^\]]*\bdemo-run\b", job(VERIFY, "manual"))


def test_pull_requests_build_the_demo_site_and_only_a_released_main_push_deploys():
    assert re.search(r"demo-reports-artifact: \S+", job(VERIFY, "manual"))
    build = MANUAL.read_text()
    site_at = build.index(f"uses: {ACTION}/site@")
    site = build[site_at : build.index("\n      - ", site_at)]
    assert "output-dir: artifacts/manual/html/demo-reports" in site
    assert "reset-history: 'true'" in site
    assert "upload-artifact: 'false'" in site
    # Added after the manual checks, so they never see the reports pages, and sealed with it.
    assert build.index("run: task manual:verify") < site_at < build.index("id: seal")
    text = VERIFY.read_text()
    assert text.count("pages: write") == 1
    assert "pages: write" in job(VERIFY, "deploy-manual")
    deploy = job(VERIFY, "deploy-manual")
    assert "github.event_name == 'push'" in deploy
    assert "github.ref == 'refs/heads/main'" in deploy
    assert "needs.release.outputs.published == 'true'" in deploy


def test_the_manual_links_the_plainly_labelled_demo_site():
    text = DEMO_DOC.read_text()
    assert LABEL in text.lower()
    assert "https://docs.livingprooflabs.com/livingproof-evaluator/demo-reports/" in text
    for title in MOCKS.values():
        assert title in text
    nav = (ROOT / "tools/manual/mkdocs.yml").read_text()
    assert "  - Demo reports: docs/demo-reports.md\n" in nav
