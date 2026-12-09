# SPDX-License-Identifier: Apache-2.0
"""Build and verify the source and wheel from one exact stable Git tag."""

from __future__ import annotations

import argparse
import hashlib
import os
import re
import subprocess
import sys
import tarfile
import tempfile
import zipfile
from email.parser import BytesParser
from pathlib import Path

NAME = "livingproof-evaluator"
MODULE = "livingproof_evaluator"
TAG = re.compile(r"v(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)")
COMMIT = re.compile(r"[0-9a-f]{40}")


def git(*args: str) -> str:
    return subprocess.check_output(["git", *args], text=True, timeout=15).strip()


def release_version(tag: str, commit: str) -> str:
    if not TAG.fullmatch(tag) or tag == "v0.0.0" or not COMMIT.fullmatch(commit):
        raise ValueError("Expected a stable vX.Y.Z tag and exact source commit")
    if git("rev-parse", "--verify", f"refs/tags/{tag}^{{commit}}") != commit:
        raise ValueError("Release tag and expected source commit differ")
    if git("rev-parse", "HEAD") != commit:
        raise ValueError("Checkout does not match the release commit")
    if git("status", "--porcelain", "--untracked-files=all"):
        raise ValueError("Release build requires a clean source checkout")
    return tag.removeprefix("v")


def require_metadata(metadata: bytes, version: str) -> None:
    headers = BytesParser().parsebytes(metadata)
    if (
        headers.get_all("Name") != [NAME]
        or headers.get_all("Version") != [version]
        or headers.get_all("Requires-Dist")
        or headers.get_all("License-Expression") != ["Apache-2.0"]
    ):
        raise ValueError("Unexpected package name, version, license or runtime dependencies")


def validate_files(wheel: Path, sdist: Path, version: str, source: Path) -> None:
    expected = {
        path.relative_to(source).as_posix(): path.read_bytes()
        for path in source.rglob("*")
        if path.is_file()
    }
    if not expected:
        raise ValueError("No source schemas found")
    with zipfile.ZipFile(wheel) as zipped:
        require_metadata(zipped.read(f"{MODULE}-{version}.dist-info/METADATA"), version)
        prefix = f"{MODULE}_schema/schema/"
        members = [name for name in zipped.namelist() if name.startswith(prefix)]
        if (
            len(members) != len(expected)
            or {name.removeprefix(prefix): zipped.read(name) for name in members} != expected
        ):
            raise ValueError("Wheel schema bytes do not match schema/")
    with tarfile.open(sdist, "r:gz") as tar:
        root = f"{MODULE}-{version}/"
        metadata = tar.extractfile(f"{root}PKG-INFO")
        if metadata is None:
            raise ValueError("Source distribution has no PKG-INFO")
        require_metadata(metadata.read(), version)
        prefix = f"{root}schema/"
        members = [member for member in tar.getmembers() if member.name.startswith(prefix)]
        actual = {}
        for member in members:
            if not member.isfile():
                raise ValueError("Source schema must be a regular file")
            stream = tar.extractfile(member)
            if stream is None:
                raise ValueError("Unreadable source schema")
            actual[member.name.removeprefix(prefix)] = stream.read()
        if len(members) != len(expected) or actual != expected:
            raise ValueError("Source archive schema bytes do not match schema/")


def run(*args: str, cwd: Path | None = None) -> None:
    subprocess.run(args, cwd=cwd, check=True)


def verify(output: Path, version: str) -> tuple[Path, Path]:
    output = output.resolve()
    wheel = output / f"{MODULE}-{version}-py3-none-any.whl"
    sdist = output / f"{MODULE}-{version}.tar.gz"
    assets = set(output.iterdir()) - {output / "SHA256SUMS"}
    if assets != {wheel, sdist}:
        raise ValueError("Build did not produce the exact universal wheel and source archive")
    schema = Path("schema").resolve()
    validate_files(wheel, sdist, version, schema)
    probe = """
from importlib.metadata import distribution
from pathlib import Path
import sys
from livingproof_evaluator_schema import SCHEMA_ROOT
from livingproof_evaluator_mock import __main__ as mock

dist = distribution("livingproof-evaluator")
assert dist.version == sys.argv[1] and not dist.requires
assert mock.LABEL == "Test fixture only. Mock evaluators check nothing."
for path in Path(sys.argv[2]).rglob("*"):
    if path.is_file():
        assert SCHEMA_ROOT.joinpath(*path.relative_to(sys.argv[2]).parts).read_bytes() == path.read_bytes()
"""
    with tempfile.TemporaryDirectory(prefix="evaluator-release-") as work:
        scratch = Path(work)
        for archive, kind in ((wheel, "wheel"), (sdist, "source")):
            venv = scratch / kind
            run("uv", "--no-config", "venv", "--python", sys.executable, str(venv), cwd=scratch)
            python = str(venv / "bin" / "python")
            run(
                "uv",
                "--no-config",
                "pip",
                "install",
                "--python",
                python,
                "--index-url",
                "https://pypi.org/simple/",
                "--no-deps",
                str(archive),
                cwd=scratch,
            )
            run("uv", "--no-config", "pip", "check", "--python", python, cwd=scratch)
            run(python, "-I", "-c", probe, version, str(schema), cwd=scratch)
    return wheel, sdist


def build(tag: str, commit: str, output: Path) -> None:
    version = release_version(tag, commit)
    output = output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    if tuple(output.iterdir()):
        raise ValueError("Packaging needs an empty output directory")
    run(sys.executable, "-m", "hatchling", "build", "-t", "wheel", "-t", "sdist", "-d", str(output))
    wheel, sdist = verify(output, version)
    (output / "SHA256SUMS").write_text(
        "".join(
            f"{hashlib.sha256(path.read_bytes()).hexdigest()}  {path.name}\n"
            for path in sorted((wheel, sdist))
        ),
        encoding="ascii",
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--tag", default=os.environ.get("RELEASE_TAG"), required="RELEASE_TAG" not in os.environ
    )
    parser.add_argument(
        "--commit",
        default=os.environ.get("RELEASE_COMMIT"),
        required="RELEASE_COMMIT" not in os.environ,
    )
    parser.add_argument("--out", type=Path, required=True)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check-source-only", action="store_true")
    mode.add_argument("--verify-only", action="store_true")
    args = parser.parse_args()
    try:
        if args.check_source_only:
            release_version(args.tag, args.commit)
        elif args.verify_only:
            verify(args.out, release_version(args.tag, args.commit))
        else:
            build(args.tag, args.commit, args.out)
    except (ValueError, subprocess.SubprocessError, OSError) as exc:
        parser.exit(1, f"Release package refused: {exc}\n")


if __name__ == "__main__":
    main()
