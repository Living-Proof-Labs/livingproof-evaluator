# SPDX-License-Identifier: Apache-2.0
"""Prove the evaluator package an environment imports is the installed release archive.

Run with ``python -I`` from the environment under test. The copies must sit inside that
environment and name the expected release, so neither a copy bundled in the shared image nor
the checkout's source tree can satisfy the check.
"""

import json
import sys
from pathlib import Path


def require_inside(module_file, prefix):
    """Return the module path, or refuse one that is not inside the environment prefix."""
    module = Path(module_file).resolve()
    environment = Path(prefix).resolve()
    if not module.is_relative_to(environment):
        raise SystemExit(f"{module} is not inside the environment {environment}")
    return module


def check(version):
    from importlib.metadata import distribution
    from importlib.resources import files

    from livingproof_evaluator_mock import DESCRIPTORS_ROOT
    from livingproof_evaluator_mock import __main__ as mock
    from livingproof_evaluator_schema import SCHEMA_ROOT

    dist = distribution("livingproof-evaluator")
    if dist.version != version:
        raise SystemExit(f"installed {dist.version}, expected {version}")
    assert not dist.requires
    assert SCHEMA_ROOT.is_dir() and any(SCHEMA_ROOT.glob("*.json"))
    assert DESCRIPTORS_ROOT.is_dir() and any(DESCRIPTORS_ROOT.glob("*.json"))
    primary = files("livingproof_evaluator_mock") / "livingproof-evaluator.json"
    assert primary.is_file()
    assert json.loads(primary.read_text(encoding="utf-8"))["id"] == "mock-evaluator"
    assert mock.LABEL == "Test fixture only. Mock evaluators check nothing."
    for module_file in (mock.__file__, str(SCHEMA_ROOT), str(DESCRIPTORS_ROOT), str(primary)):
        require_inside(module_file, sys.prefix)
    print(f"installed livingproof-evaluator {dist.version} from {SCHEMA_ROOT}", flush=True)


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] != "check":
        raise SystemExit("usage: installed_archive.py check VERSION")
    check(sys.argv[2])
