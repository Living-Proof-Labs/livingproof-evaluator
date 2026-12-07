# SPDX-License-Identifier: Apache-2.0
"""The wheel ships the contract examples (#141), and no evaluator-specific rules (#185).

Consumers test their evaluators against the example requests and results. The integrity
reference rules moved to livingproof-evaluator-run. The built wheel is installed in a clean
virtual environment with no network, and the examples are found through the package.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "examples"

PROBE = """
import json, socket
from importlib.metadata import distribution


def blocked(*args, **kwargs):
    raise AssertionError("network access is blocked")


socket.socket.connect = blocked
socket.create_connection = blocked

report = {"requires": distribution("livingproof-evaluator").requires}
try:
    from livingproof_evaluator_schema import EXAMPLES_ROOT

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
except ImportError as error:
    report["import_error"] = str(error)
try:
    from livingproof_evaluator_schema import integrity_rules  # noqa: F401

    report["integrity_rules"] = True
except ImportError:
    report["integrity_rules"] = False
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


def test_the_wheel_no_longer_ships_the_integrity_rules(installed):
    assert installed.get("import_error") is None
    assert installed["integrity_rules"] is False


def test_the_package_still_has_no_runtime_dependencies(installed):
    assert installed["requires"] is None


def test_the_examples_cover_every_published_directory(installed):
    names = {Path(name).parts[0] for name in installed.get("examples", {})}
    assert names == {path.name for path in EXAMPLES.iterdir() if path.is_dir()}
