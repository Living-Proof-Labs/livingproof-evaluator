# SPDX-License-Identifier: Apache-2.0
"""The wheel ships every contract schema byte for byte (#127).

verification-reports-action installs this repository at a released tag as a test
dependency and validates against the schemas it installs, so the wheel must carry
all of `schema/` and the installed package must say where they are.
"""

from __future__ import annotations

import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = ROOT / "schema"
PACKAGE = "livingproof_evaluator_schema"


@pytest.fixture(scope="module")
def wheel(tmp_path_factory) -> Path:
    out = tmp_path_factory.mktemp("wheel")
    subprocess.run(
        [sys.executable, "-m", "hatchling", "build", "-t", "wheel", "-d", str(out)],
        cwd=ROOT,
        check=True,
        capture_output=True,
    )
    [built] = sorted(out.glob("*.whl"))
    return built


def test_the_wheel_carries_every_schema_file_unchanged(wheel):
    expected = {
        f"{PACKAGE}/schema/{path.relative_to(SCHEMA).as_posix()}": path.read_bytes()
        for path in sorted(SCHEMA.rglob("*"))
        if path.is_file()
    }
    assert expected
    with zipfile.ZipFile(wheel) as archive:
        shipped = {
            name: archive.read(name)
            for name in archive.namelist()
            if name.startswith(f"{PACKAGE}/schema/")
        }
    assert sorted(shipped) == sorted(expected)
    for name, data in expected.items():
        assert shipped[name] == data, name


def test_the_installed_package_points_at_its_schemas(wheel, tmp_path):
    target = tmp_path / "site"
    with zipfile.ZipFile(wheel) as archive:
        archive.extractall(target)
    probe = (
        "import json, sys\n"
        f"from {PACKAGE} import SCHEMA_ROOT\n"
        "path = SCHEMA_ROOT / 'evaluator-result.schema.json'\n"
        "print(json.loads(path.read_text())['$id'])\n"
    )
    shown = subprocess.run(
        [sys.executable, "-I", "-c", f"import sys; sys.path.insert(0, {str(target)!r})\n{probe}"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()
    stored = (SCHEMA / "evaluator-result.schema.json").read_text()
    assert f'"$id": "{shown}"' in stored


def test_the_mock_package_is_still_in_the_wheel(wheel):
    with zipfile.ZipFile(wheel) as archive:
        names = archive.namelist()
    assert "livingproof_evaluator_mock/__main__.py" in names
