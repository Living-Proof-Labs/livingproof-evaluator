# SPDX-License-Identifier: Apache-2.0
"""Verify one exact same-repository Evaluator release and stage its original Python files."""

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import tarfile
from pathlib import Path
from zipfile import ZipFile

from package_release import COMMIT, MODULE, TAG, validate_files

REPO = "Living-Proof-Labs/livingproof-evaluator"
VERIFY = ".github/workflows/verify.yml"
RELAY = ".github/workflows/dispatch-pypi.yml"
RECEIVER = ".github/workflows/publish-pypi.yml"
PUBLISHER = ".github/workflows/release.yml"
BUILD_JOB = "release / package"
# The protected builder now separates exact source, creation, and archive evidence.
BUILD_PROOF_STEPS = (
    "Retain the existing exact tag and clean checkout guard",
    "Build wheel, source archive and checksums",
    "Verify the released schemas, wheel identity and source archive",
)
PUBLISH_JOB = "release / publish"
# The jobs that built and published the release, named exactly as GitHub reports them. The relay
# passes the same list to the shared dispatch-pypi action as `required-jobs`. A Verify run that
# failed elsewhere (the docs deploy guard refusing a stale main) still hands off when these
# succeeded in the exact attempt.
RELEASE_JOB = "release / release / release"
REQUIRED_JOBS = (RELEASE_JOB, PUBLISH_JOB)
VERIFY_CONCLUSIONS = {"success", "failure"}
PUBLISH_STEP = "Attach assets, publish draft release, and verify public downloads"
GATE = "Repository verification gate"
ID = re.compile(r"[1-9][0-9]{0,19}")
WHEN = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def api(path):
    return json.loads(
        subprocess.check_output(["gh", "api", f"repos/{REPO}/{path}"], text=True, timeout=30)
    )


def git(*args):
    return subprocess.check_output(["git", *args], text=True, timeout=30).strip()


def same_run(run, run_id, repo_id, path, event):
    require(
        str(run.get("id")) == run_id
        and run.get("path") == path
        and run.get("event") == event
        and run.get("head_branch") == "main"
        and run.get("head_repository", {}).get("full_name") == REPO
        and str(run.get("head_repository", {}).get("id")) == repo_id,
        "Expected an exact same-repository main workflow run",
    )


def one(entries, name):
    choices = [entry for entry in entries if entry.get("name") == name]
    require(len(choices) == 1, f"Expected exactly one {name}")
    return choices[0]


def done(job):
    return job.get("status") == "completed" and job.get("conclusion") == "success"


def in_attempt(job, run_id, attempt, sha):
    return (
        str(job.get("run_id")) == run_id
        and str(job.get("run_attempt")) == attempt
        and job.get("head_sha") == sha
    )


def stable(tag):
    return len(tag) <= 64 and tag != "v0.0.0" and TAG.fullmatch(tag)


def verified_release(run_id, attempt, sha, repo_id, request=api, command=git):
    require(
        ID.fullmatch(run_id)
        and ID.fullmatch(attempt)
        and ID.fullmatch(repo_id)
        and COMMIT.fullmatch(sha),
        "Invalid Verify run, attempt, repository or source identity",
    )
    path = f"actions/runs/{run_id}/attempts/{attempt}"
    run = request(path)
    same_run(run, run_id, repo_id, VERIFY, "push")
    require(
        str(run.get("run_attempt")) == attempt
        and run.get("head_sha") == sha
        and run.get("status") == "completed"
        and run.get("conclusion") in VERIFY_CONCLUSIONS,
        "Exact protected-main Verify attempt must have succeeded or failed, not been "
        "cancelled or skipped",
    )
    result = request(f"{path}/jobs?per_page=100")
    jobs = result["jobs"]
    require(result["total_count"] == len(jobs), "Incomplete Verify attempt job listing")
    gate = one(jobs, GATE)
    require(done(gate) and in_attempt(gate, run_id, attempt, sha), "Release gate did not succeed")
    writer = one(jobs, PUBLISH_JOB)
    require(in_attempt(writer, run_id, attempt, sha), "Unexpected GitHub publisher attempt")
    if writer.get("status") == "completed" and writer.get("conclusion") == "skipped":
        return None
    require(done(writer), "GitHub publisher did not succeed")
    for name in REQUIRED_JOBS:
        job = one(jobs, name)
        require(
            done(job) and in_attempt(job, run_id, attempt, sha),
            f"Required job {name} did not succeed in the exact Verify attempt",
        )
    builder = one(jobs, BUILD_JOB)
    require(
        done(builder) and in_attempt(builder, run_id, attempt, sha),
        "Exact tagged distribution build did not succeed in the publishing attempt",
    )
    for name in BUILD_PROOF_STEPS:
        require(
            done(one(builder["steps"], name)),
            f"Exact tagged distribution proof step did not succeed: {name}",
        )
    step = one(writer["steps"], PUBLISH_STEP)
    require(done(step), "Original GitHub publish step did not verify its public assets")

    command("merge-base", "--is-ancestor", sha, "HEAD")
    tags = [tag for tag in command("tag", "--points-at", sha).splitlines() if stable(tag)]
    require(len(tags) == 1, "Expected one stable release tag at exact Verify SHA")
    tag = tags[0]
    require(
        command("rev-parse", "--verify", f"refs/tags/{tag}^{{commit}}") == sha,
        "Release tag points to a different source",
    )
    # A Verify run and stable release from before this receiver was checked in are ineligible.
    for workflow in (VERIFY, PUBLISHER, RELAY, RECEIVER):
        command("cat-file", "-e", f"{sha}:{workflow}")
    release = request(f"releases/tags/{tag}")
    started, finished, publication = (
        step.get("started_at") or "",
        step.get("completed_at") or "",
        release.get("published_at") or "",
    )
    require(
        release.get("tag_name") == tag
        and release.get("immutable") is True
        and release.get("draft") is False
        and release.get("prerelease") is False
        and all(WHEN.fullmatch(instant) for instant in (started, finished, publication))
        and started <= publication <= finished,
        "Expected an immutable stable release published during the exact successful step",
    )
    return release


def authenticate(relay_id, tag, sha, repo_id, request=api, command=git):
    require(ID.fullmatch(relay_id) and stable(tag) and COMMIT.fullmatch(sha), "Bad dispatch input")
    relay = request(f"actions/runs/{relay_id}")
    same_run(relay, relay_id, repo_id, RELAY, "workflow_run")
    match = re.fullmatch(
        rf"Evaluator PyPI handoff @ {sha} \(Verify ({ID.pattern}) attempt ({ID.pattern})\)",
        relay.get("display_title", ""),
    )
    require(match, "Relay did not name the same source and exact Verify attempt")
    # Relay can still be returning the dispatch receipt; authenticate the original producer instead.
    release = verified_release(match[1], match[2], sha, repo_id, request, command)
    require(release and release["tag_name"] == tag, "Dispatch did not identify the exact release")
    return release


def filenames(version):
    return f"{MODULE}-{version}-py3-none-any.whl", f"{MODULE}-{version}.tar.gz"


def sha256(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def stage(source, downloads, output, version, release):
    wheel, sdist = filenames(version)
    names = {wheel, sdist, "SHA256SUMS"}
    require(
        downloads.is_dir()
        and not downloads.is_symlink()
        and {member.name for member in downloads.iterdir()} == names
        and len(release["assets"]) == len(names)
        and {asset.get("name") for asset in release["assets"]} == names,
        "Expected only the exact release wheel, source and checksum manifest",
    )
    checksums = {}
    for name in sorted(names):
        path = downloads / name
        require(path.is_file() and not path.is_symlink(), f"Not an ordinary release file: {name}")
        digest = sha256(path)
        asset = one(release["assets"], name)
        require(
            asset.get("state") == "uploaded"
            and asset.get("size") == path.stat().st_size
            and asset.get("digest") == f"sha256:{digest}",
            f"Immutable release digest or size differed for {name}",
        )
        checksums[name] = digest
    manifest = "".join(f"{checksums[name]}  {name}\n" for name in sorted((wheel, sdist)))
    require(
        (downloads / "SHA256SUMS").read_bytes() == manifest.encode("ascii"),
        "Checksum manifest must list the two original distributions",
    )
    validate_files(downloads / wheel, downloads / sdist, version, source / "schema")
    modules = (f"{MODULE}_mock", f"{MODULE}_schema")
    expected = {
        file.relative_to(source / "src").as_posix(): file.read_bytes()
        for module in modules
        for file in (source / "src" / module).rglob("*.py")
    }
    require(
        expected
        and all(any(key.startswith(f"{module}/") for key in expected) for module in modules),
        "Missing tagged Python sources",
    )
    with ZipFile(downloads / wheel) as archive:
        for key, data in expected.items():
            require(
                archive.namelist().count(key) == 1 and archive.read(key) == data,
                f"Wheel differs from exact tagged source: {key}",
            )
    with tarfile.open(downloads / sdist, "r:gz") as archive:
        root = f"{MODULE}-{version}/"
        files = archive.getmembers()
        tagged = {"src/" + key: data for key, data in expected.items()}
        tagged["pyproject.toml"] = (source / "pyproject.toml").read_bytes()
        for key, data in tagged.items():
            matches = [member for member in files if member.name == root + key]
            require(
                len(matches) == 1
                and matches[0].isfile()
                and matches[0].size == len(data)
                and archive.extractfile(matches[0]).read() == data,
                f"Source archive differs from exact tagged source: {key}",
            )
    output.mkdir()
    for name in (wheel, sdist):
        shutil.copyfile(downloads / name, output / name)
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=("discover", "authenticate", "stage"))
    parser.add_argument("--record", type=Path)
    parser.add_argument("--downloads", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    require(os.environ["GITHUB_REPOSITORY"] == REPO, "Unexpected repository")
    repo_id, sha = os.environ["GITHUB_REPOSITORY_ID"], os.environ["SOURCE_SHA"]
    if args.operation == "discover":
        release = verified_release(
            os.environ["VERIFY_RUN_ID"],
            os.environ["VERIFY_RUN_ATTEMPT"],
            sha,
            repo_id,
        )
        if release:
            with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf8") as handle:
                handle.write(f"tag={release['tag_name']}\n")
    elif args.operation == "authenticate":
        release = authenticate(os.environ["RELEASE_RUN_ID"], os.environ["TAG"], sha, repo_id)
        args.record.write_text(json.dumps(release), encoding="utf8")
    else:
        tag = os.environ["TAG"]
        require(
            stable(tag)
            and git("rev-parse", "HEAD") == sha
            and git("rev-parse", "--verify", f"refs/tags/{tag}^{{commit}}") == sha,
            "Archive verification must use the exact tagged checkout",
        )
        release = json.loads(args.record.read_text(encoding="utf8"))
        require(release.get("tag_name") == tag, "Invalid staged release record")
        checksums = stage(Path.cwd(), args.downloads, args.output, tag[1:], release)
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf8") as handle:
            handle.write(f"checksums<<PACKAGE_HASHES\n{checksums}PACKAGE_HASHES\n")


if __name__ == "__main__":
    main()
