# SPDX-License-Identifier: Apache-2.0
"""Read-only fixtures for the Evaluator PyPI handoff; no GitHub or PyPI writes."""

import hashlib
import shutil
import subprocess
from pathlib import Path
from unittest.mock import Mock

import pypi_handoff as p
import pytest

SHA = "1" * 40
RUN, ATTEMPT, REPO_ID = "22", "3", "42"


def original():
    repo = {"full_name": p.REPO, "id": int(REPO_ID)}
    common = {"status": "completed", "conclusion": "success"}
    run = {
        "id": 22,
        "run_attempt": 3,
        "path": p.VERIFY,
        "event": "push",
        "head_branch": "main",
        "head_sha": SHA,
        "head_repository": repo,
        **common,
    }
    identity = {"run_id": 22, "run_attempt": 3, "head_sha": SHA}
    step = {
        "name": p.PUBLISH_STEP,
        "started_at": "2026-12-02T10:00:00Z",
        "completed_at": "2026-12-02T10:00:02Z",
        **common,
    }
    jobs = {
        "total_count": 3,
        "jobs": [
            {"name": p.GATE, **common, **identity},
            {"name": p.PUBLISH_JOB, **common, **identity, "steps": [step]},
            {
                "name": p.BUILD_JOB,
                **common,
                **identity,
                "steps": [{"name": p.BUILD_STEP, **common}],
            },
        ],
    }
    release = {
        "tag_name": "v1.2.3",
        "immutable": True,
        "draft": False,
        "prerelease": False,
        "published_at": "2026-12-02T10:00:01Z",
    }
    relay = {
        "id": 33,
        "event": "workflow_run",
        "path": p.RELAY,
        "head_branch": "main",
        "head_repository": repo,
        "display_title": f"Evaluator PyPI handoff @ {SHA} (Verify 22 attempt 3)",
    }
    responses = {
        "actions/runs/22/attempts/3": run,
        "actions/runs/22/attempts/3/jobs?per_page=100": jobs,
        "actions/runs/33": relay,
        "releases/tags/v1.2.3": release,
    }
    return responses, Mock(side_effect=responses.__getitem__)


def git_response(*args):
    if args[0] == "tag":
        return "v1.2.3\n"
    if args[0] == "rev-parse":
        return SHA
    return ""


def test_authenticates_only_exact_original_attempt():
    responses, api = original()
    assert (
        p.authenticate("33", "v1.2.3", SHA, REPO_ID, api, git_response)
        == (responses["releases/tags/v1.2.3"])
    )
    assert all("/attempts/3" in call.args[0] for call in api.call_args_list[1:3])


@pytest.mark.parametrize(
    ("path", "key", "value"),
    [
        ("actions/runs/22/attempts/3", "event", "pull_request"),
        ("actions/runs/22/attempts/3", "head_repository", {"full_name": p.REPO, "id": 43}),
        ("actions/runs/22/attempts/3", "run_attempt", 4),
        ("actions/runs/22/attempts/3", "conclusion", "cancelled"),
        ("actions/runs/22/attempts/3/jobs?per_page=100", "total_count", 4),
        ("releases/tags/v1.2.3", "published_at", "2026-12-02T10:00:03Z"),
        ("releases/tags/v1.2.3", "immutable", False),
        ("releases/tags/v1.2.3", "prerelease", True),
        ("actions/runs/33", "path", p.VERIFY),
        (
            "actions/runs/33",
            "display_title",
            f"Evaluator PyPI handoff @ {SHA} (Verify 22 attempt 4)",
        ),
    ],
)
def test_refuses_crossed_or_absent_proof(path, key, value):
    responses, api = original()
    responses[path][key] = value
    with pytest.raises((ValueError, KeyError)):
        p.authenticate("33", "v1.2.3", SHA, REPO_ID, api, git_response)


def test_skipped_writer_does_not_dispatch():
    responses, api = original()
    responses["actions/runs/22/attempts/3/jobs?per_page=100"]["jobs"][1]["conclusion"] = "skipped"
    assert p.verified_release(RUN, ATTEMPT, SHA, REPO_ID, api, git_response) is None


def test_refuses_cross_attempt_publisher_and_nonpublication_step():
    responses, api = original()
    writer = responses["actions/runs/22/attempts/3/jobs?per_page=100"]["jobs"][1]
    writer["run_attempt"] = 2
    with pytest.raises(ValueError, match="publisher attempt"):
        p.authenticate("33", "v1.2.3", SHA, REPO_ID, api, git_response)
    writer["run_attempt"] = 3
    writer["steps"][0]["conclusion"] = "skipped"
    with pytest.raises(ValueError, match="did not verify"):
        p.authenticate("33", "v1.2.3", SHA, REPO_ID, api, git_response)


def test_refuses_prior_attempt_build_even_if_publisher_succeeds():
    responses, api = original()
    builder = responses["actions/runs/22/attempts/3/jobs?per_page=100"]["jobs"][2]
    builder["run_attempt"] = 2
    with pytest.raises(ValueError, match="tagged distribution build"):
        p.authenticate("33", "v1.2.3", SHA, REPO_ID, api, git_response)


def test_old_release_without_checked_in_receiver_fails_closed():
    _, api = original()

    def old_git(*args):
        if args == ("cat-file", "-e", f"{SHA}:{p.RECEIVER}"):
            raise subprocess.CalledProcessError(1, args)
        return git_response(*args)

    with pytest.raises(subprocess.CalledProcessError):
        p.authenticate("33", "v1.2.3", SHA, REPO_ID, api, old_git)


def record(directory):
    return {
        "assets": [
            {
                "name": x.name,
                "state": "uploaded",
                "size": x.stat().st_size,
                "digest": "sha256:" + hashlib.sha256(x.read_bytes()).hexdigest(),
            }
            for x in directory.iterdir()
        ]
    }


def test_manifest_rejects_extra_and_mismatched_entries_before_staging(tmp_path):
    downloads = tmp_path / "downloads"
    downloads.mkdir()
    for name in p.filenames("1.2.3"):
        (downloads / name).write_bytes(b"example data")
    (downloads / "SHA256SUMS").write_text("bad manifest")
    with pytest.raises(ValueError, match="manifest must list"):
        p.stage(tmp_path, downloads, tmp_path / "out", "1.2.3", record(downloads))
    assert not (tmp_path / "out").exists()
    (downloads / "more.tar.gz").write_bytes(b"more content")
    with pytest.raises(ValueError, match="Expected only"):
        p.stage(tmp_path, downloads, tmp_path / "out", "1.2.3", record(downloads))


def test_stages_or_refuses_actual_tagged_archives(tmp_path, monkeypatch):
    import os

    original_assets = os.environ.get("EVALUATOR_TEST_RELEASE_ASSETS")
    if not original_assets:
        pytest.skip("Run with the local candidate's tagged wheel and sdist")
    downloads = tmp_path / "downloads"
    shutil.copytree(original_assets, downloads)
    source = Path(__file__).resolve().parents[1]
    version = "99.0.0"
    out = tmp_path / "out"
    p.stage(source, downloads, out, version, record(downloads))
    assert {x.name for x in out.iterdir()} == set(p.filenames(version))
    assert all(
        (out / name).read_bytes() == (downloads / name).read_bytes()
        for name in p.filenames(version)
    )

    # A recomputed digest cannot make an archive built from other code match this source.
    different = tmp_path / "other-source"
    for directory in ("src", "schema"):
        shutil.copytree(source / directory, different / directory)
    shutil.copy(source / "pyproject.toml", different)
    (different / "src" / "livingproof_evaluator_mock" / "__main__.py").write_bytes(b"wrong source")
    with pytest.raises(ValueError, match="Wheel differs from exact tagged source"):
        p.stage(different, downloads, tmp_path / "refusal", version, record(downloads))
    assert not (tmp_path / "refusal").exists()
