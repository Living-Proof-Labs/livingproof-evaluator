# SPDX-License-Identifier: Apache-2.0
"""The release task refuses ambiguous source identities and false package metadata."""

from __future__ import annotations

import subprocess

import pytest
from package_release import release_version, require_metadata


def test_release_needs_the_exact_clean_tagged_source(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)

    def git(*args):
        return subprocess.check_output(["git", *args], text=True).strip()

    git("init", "-q")
    git(
        "-c",
        "user.name=Fixture",
        "-c",
        "user.email=fixture@example.invalid",
        "commit",
        "--allow-empty",
        "-qm",
        "first",
    )
    git("tag", "v1.2.3")
    commit = git("rev-parse", "HEAD")
    assert release_version("v1.2.3", commit) == "1.2.3"
    with pytest.raises(ValueError, match="stable"):
        release_version("v1.2.3rc1", commit)
    (tmp_path / "untracked").touch()
    with pytest.raises(ValueError, match="clean"):
        release_version("v1.2.3", commit)
    (tmp_path / "untracked").unlink()
    git(
        "-c",
        "user.name=Fixture",
        "-c",
        "user.email=fixture@example.invalid",
        "commit",
        "--allow-empty",
        "-qm",
        "second",
    )
    with pytest.raises(ValueError, match="Checkout"):
        release_version("v1.2.3", commit)
    with pytest.raises(ValueError, match="source commit differ"):
        release_version("v1.2.3", git("rev-parse", "HEAD"))


def test_archive_metadata_is_only_the_expected_contract():
    metadata = (
        b"Metadata-Version: 2.5\nName: livingproof-evaluator\nVersion: 1.2.3\n"
        b"License-Expression: Apache-2.0\n"
    )
    require_metadata(metadata, "1.2.3")
    for wrong in (
        metadata.replace(b"1.2.3", b"0.0.0"),
        metadata.replace(b"Apache-2.0", b"MIT"),
        metadata.replace(b"livingproof-evaluator", b"implementation"),
        metadata + b"Requires-Dist: scenario\n",
    ):
        with pytest.raises(ValueError, match="Unexpected package"):
            require_metadata(wrong, "1.2.3")
