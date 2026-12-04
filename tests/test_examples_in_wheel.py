# SPDX-License-Identifier: Apache-2.0
"""The wheel ships the contract examples and the reference integrity rules (#141).

Consumers test their evaluators against the example requests and results and the
integrity reference rules. The built wheel is installed in a clean virtual environment
with no network, and the examples and rules are found through the package.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "examples"
RULES = ROOT / "tests" / "integrity_rules.py"

PROBE = """
import json, socket
from importlib.metadata import distribution


def blocked(*args, **kwargs):
    raise AssertionError("network access is blocked")


socket.socket.connect = blocked
socket.create_connection = blocked

report = {"requires": distribution("livingproof-evaluator").requires}
try:
    from livingproof_evaluator_schema import EXAMPLES_ROOT, integrity_rules

    found = {}
    stack = [EXAMPLES_ROOT]
    while stack:
        node = stack.pop()
        for child in node.iterdir():
            if child.is_dir():
                stack.append(child)
            else:
                relative = str(child)[len(str(EXAMPLES_ROOT)) + 1 :]
                found[relative] = child.read_bytes().hex()
    report["examples"] = found
    report["rules"] = open(integrity_rules.__file__, "rb").read().hex()
    report["summary"] = integrity_rules.run_summary.__name__
except ImportError as error:
    report["import_error"] = str(error)
print(json.dumps(report))
"""


@pytest.fixture(scope="module")
def installed(tmp_path_factory) -> dict:
    work = tmp_path_factory.mktemp("clean")
    out = work / "wheel"
    subprocess.run(
        [sys.executable, "-m", "hatchling", "build", "-t", "wheel", "-d", str(out)],
        cwd=ROOT,
        check=True,
        capture_output=True,
    )
    [wheel] = sorted(out.glob("*.whl"))
    venv = work / "venv"
    subprocess.run([sys.executable, "-m", "venv", str(venv)], check=True, capture_output=True)
    python = venv / "bin" / "python"
    subprocess.run(
        [str(python), "-m", "pip", "install", "--no-deps", "--no-index", str(wheel)],
        check=True,
        capture_output=True,
    )
    shown = subprocess.run(
        [str(python), "-I", "-c", PROBE],
        cwd=work,
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    return json.loads(shown)


def test_every_example_is_found_through_the_package_byte_for_byte(installed):
    expected = {
        path.relative_to(EXAMPLES).as_posix(): path.read_bytes().hex()
        for path in sorted(EXAMPLES.rglob("*"))
        if path.is_file()
    }
    assert expected
    assert installed.get("import_error") is None
    assert installed["examples"] == expected


def test_the_integrity_rules_are_importable_and_equal_the_repository_copy(installed):
    assert installed.get("import_error") is None
    assert installed["rules"] == RULES.read_bytes().hex()
    assert installed["summary"] == "run_summary"


def test_the_package_still_has_no_runtime_dependencies(installed):
    assert installed["requires"] is None


def test_the_examples_cover_every_published_directory(installed):
    names = {Path(name).parts[0] for name in installed.get("examples", {})}
    assert names == {path.name for path in EXAMPLES.iterdir() if path.is_dir()}
