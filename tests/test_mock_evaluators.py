# SPDX-License-Identifier: Apache-2.0
"""Mock evaluators (issue 203).

pass, fail, and advisory are test fixtures only. Each checks nothing and writes
a fixed result in the current contract format.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import re
import subprocess
import sys
import tarfile
import tomllib
import zipfile
from pathlib import Path

import pytest
from validate_contract import validate_document

from support import ROOT, SCHEMA_ROOT, load_json, schema_errors

TITLES = {"pass": "Mock pass", "fail": "Mock fail", "advisory": "Mock advisory"}
FIXTURE_LABEL = "Test fixture only. Mock evaluators check nothing."
VERIFY = ROOT / ".github/workflows/verify.yml"
MANUAL = ROOT / ".github/workflows/manual.yml"
README = ROOT / "README.md"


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


def _mismatched_manifest(tmp_path: Path) -> Path:
    evidence = tmp_path / "evidence"
    evidence.mkdir(parents=True)
    (evidence / "trial-01.json").write_bytes(b"changed")
    digest = hashlib.sha256(b'{"trial": 1}').hexdigest()
    manifest = evidence / "manifest.json"
    manifest.write_text(
        json.dumps(
            {
                "format": "livingproof-hallway-evidence/2.0.0",
                "trials": {"results": [{"index": 1, "path": "trial-01.json", "sha256": digest}]},
            }
        )
    )
    return manifest


def _manifest(tmp_path: Path, body: bytes) -> Path:
    evidence = tmp_path / "evidence"
    evidence.mkdir(parents=True)
    manifest = evidence / "manifest.json"
    manifest.write_bytes(body)
    return manifest


def _run(name: str, manifest: Path, out: Path) -> subprocess.CompletedProcess[str]:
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


def _written(tmp_path: Path, name: str, manifest: Path | None = None) -> dict:
    if manifest is None:
        manifest = _manifest(tmp_path, b'{"trials": []}')
    out = tmp_path / "out" / "result.json"
    completed = _run(name, manifest, out)
    assert completed.returncode == 0, completed.stderr
    return json.loads(out.read_text())


def _fixed_body(document: dict) -> dict:
    return {key: value for key, value in document.items() if key not in {"inputs", "timestamps"}}


def _grade_keys(value: object) -> list[str]:
    if isinstance(value, dict):
        found = ["grade"] if "grade" in value else []
        return found + [item for child in value.values() for item in _grade_keys(child)]
    if isinstance(value, list):
        return [item for child in value for item in _grade_keys(child)]
    return []


def _mock_module():
    spec = importlib.util.spec_from_file_location(
        "livingproof_evaluator_mock_main",
        ROOT / "src/livingproof_evaluator_mock/__main__.py",
    )
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def _mock_label() -> str:
    return _mock_module().LABEL


@pytest.mark.parametrize("name", sorted(TITLES))
def test_mock_descriptor_is_a_valid_implementation(name):
    document = descriptor(name)
    assert schema_errors(load_json(SCHEMA_ROOT / "implementation.schema.json"), document) == []
    assert document["id"] == f"mock-evaluator-{name}"
    assert "kind" not in document
    assert document["grading"] == "none"
    project = tomllib.loads((ROOT / "pyproject.toml").read_text())
    assert document["package"]["name"] == project["project"]["name"]
    assert project["build-system"]["build-backend"]
    module = document["entrypoint"]["module"]
    assert module == "livingproof_evaluator_mock"
    packages = project["tool"]["hatch"]["build"]["targets"]["wheel"]["packages"]
    assert f"src/{module}" in packages
    assert (ROOT / "src" / module / "__main__.py").is_file()
    assert document["result"] == "livingproof-evaluator-result/2.0.0"
    assert name in document["arguments"]
    assert document["exit_codes"]["0"] == "result"
    assert document["exit_codes"]["2"] == "refused"


def test_mock_directory_holds_the_three_fixture_descriptors():
    found = sorted(path.name for path in (ROOT / "mock").glob("*.json"))
    assert found == [
        "mock-evaluator-advisory.json",
        "mock-evaluator-fail.json",
        "mock-evaluator-pass.json",
    ]


@pytest.mark.parametrize("name", sorted(TITLES))
def test_mock_result_validates_against_the_contract_schema(tmp_path, name):
    document = _written(tmp_path, name)
    schema = load_json(SCHEMA_ROOT / "evaluator-result.schema.json")
    assert schema_errors(schema, document) == []
    assert validate_document(document) == []
    assert document["format"] == descriptor(name)["result"]


def test_pass_writes_a_result_that_passes(tmp_path):
    document = _written(tmp_path, "pass")
    assert document["scenario"]["verdict"] == "PASS"
    assert "advisory" not in document
    assert "integrity" not in document
    assert "findings" not in document["descriptor"]
    assert document["descriptor"]["tier"] == "verdict"


def test_fail_writes_a_result_that_fails(tmp_path):
    document = _written(tmp_path, "fail")
    assert document["scenario"]["verdict"] == "FAIL"
    assert "advisory" not in document
    assert "integrity" not in document
    findings = document["descriptor"]["findings"]
    assert findings
    assert findings[0].get("tier", document["descriptor"]["tier"]) == "verdict"


def test_advisory_writes_an_advisory_result_with_no_grade(tmp_path):
    document = _written(tmp_path, "advisory")
    assert set(document["advisory"]) == {"summary", "details"}
    assert "scenario" not in document
    assert "integrity" not in document
    assert document["descriptor"]["tier"] == "observation"
    assert "findings" not in document["descriptor"]
    assert _grade_keys(document) == []


@pytest.mark.parametrize("name", sorted(TITLES))
def test_mock_result_is_labelled_as_a_test_fixture(tmp_path, name):
    document = _written(tmp_path, name)
    assert document["descriptor"]["title"] == TITLES[name]
    assert document["evaluator"]["display_name"] == TITLES[name]
    assert document["evaluator"]["id"] == f"mock-evaluator-{name}"
    assert document["evaluator"]["publisher"] == "Living Proof Labs (mock)"
    assert FIXTURE_LABEL in document["descriptor"]["purpose"]
    assert FIXTURE_LABEL in json.dumps(document)


@pytest.mark.parametrize("name", sorted(TITLES))
def test_mock_checks_nothing_and_keeps_its_fixed_result(tmp_path, name):
    manifests = [
        _mismatched_manifest(tmp_path / "mismatch"),
        _manifest(tmp_path / "raw", b"not json and not a manifest"),
        _manifest(tmp_path / "empty", b""),
    ]
    documents = []
    for manifest in manifests:
        out = manifest.parent / "result.json"
        completed = _run(name, manifest, out)
        assert completed.returncode == 0, completed.stderr
        documents.append(json.loads(out.read_text()))
    assert _fixed_body(documents[0]) == _fixed_body(documents[1]) == _fixed_body(documents[2])
    assert [document["inputs"] for document in documents] == [
        [
            {
                "role": "evidence-manifest",
                "uri": manifest.name,
                "sha256": hashlib.sha256(manifest.read_bytes()).hexdigest(),
            }
        ]
        for manifest in manifests
    ]


@pytest.mark.parametrize("name", sorted(TITLES))
def test_mock_refuses_an_unreadable_manifest(tmp_path, name):
    out = tmp_path / "out" / "result.json"
    completed = _run(name, tmp_path / "missing.json", out)
    assert completed.returncode == 2
    assert descriptor(name)["exit_codes"]["2"] == "refused"
    assert not out.exists()


def test_readme_names_the_three_mocks_as_test_fixtures_only():
    text = README.read_text()
    assert "test fixtures only" in text
    for name in sorted(TITLES):
        assert f"mock-evaluator-{name}" in text
    assert re.search(r"mock-evaluator-a(?![a-z])", text) is None
    assert re.search(r"mock-evaluator-b(?![a-z])", text) is None


def test_release_probes_cite_the_fixture_label():
    assert _mock_label() == FIXTURE_LABEL
    for path in (ROOT / "tools/installed_archive.py", ROOT / "tools/package_release.py"):
        assert FIXTURE_LABEL in path.read_text()


def test_wheel_ships_each_mock_descriptor(tmp_path):
    out = tmp_path / "wheel"
    subprocess.run(
        [sys.executable, "-m", "hatchling", "build", "-t", "wheel", "-d", str(out)],
        cwd=ROOT,
        check=True,
        capture_output=True,
    )
    [wheel] = sorted(out.glob("*.whl"))
    target = tmp_path / "site"
    with zipfile.ZipFile(wheel) as archive:
        for name in sorted(TITLES):
            shipped = f"livingproof_evaluator_mock/descriptors/mock-evaluator-{name}.json"
            source = (ROOT / "mock" / f"mock-evaluator-{name}.json").read_bytes()
            assert archive.read(shipped) == source
        archive.extractall(target)
    probe = (
        "import json, sys\n"
        "from livingproof_evaluator_mock import DESCRIPTORS_ROOT\n"
        "names = sorted(path.name for path in DESCRIPTORS_ROOT.iterdir())\n"
        "print(json.dumps(names))\n"
    )
    shown = subprocess.run(
        [sys.executable, "-I", "-c", f"import sys; sys.path.insert(0, {str(target)!r})\n{probe}"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()
    assert json.loads(shown) == [
        "mock-evaluator-advisory.json",
        "mock-evaluator-fail.json",
        "mock-evaluator-pass.json",
    ]


def _run_descriptor(document: dict, manifest: Path, out: Path) -> subprocess.CompletedProcess[str]:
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


def test_primary_descriptor_is_valid_and_distinct_from_mock_ids():
    primary = load_json(ROOT / "livingproof-evaluator.json")
    assert schema_errors(load_json(SCHEMA_ROOT / "implementation.schema.json"), primary) == []
    assert primary["id"] == "mock-evaluator"
    assert primary["grading"] == "none"
    project = tomllib.loads((ROOT / "pyproject.toml").read_text())
    assert primary["package"]["name"] == project["project"]["name"]
    assert primary["entrypoint"]["module"] == "livingproof_evaluator_mock"
    assert primary["exit_codes"] == {"0": "result", "2": "refused"}
    assert primary["result"] == "livingproof-evaluator-result/2.0.0"

    all_ids = [primary["id"], *(descriptor(name)["id"] for name in sorted(TITLES))]
    assert len(all_ids) == len(set(all_ids)) == 4


def test_primary_descriptor_runs_pass_mock_with_matching_evaluator_id(tmp_path):
    primary = load_json(ROOT / "livingproof-evaluator.json")
    manifest = _manifest(tmp_path, b'{"trials": []}')
    out = tmp_path / "out" / "result.json"
    completed = _run_descriptor(primary, manifest, out)
    assert completed.returncode == 0, completed.stderr
    document = json.loads(out.read_text())
    assert validate_document(document) == []
    assert document["format"] == primary["result"]
    assert document["evaluator"]["id"] == primary["id"] == "mock-evaluator"
    assert document["scenario"]["verdict"] == "PASS"
    assert FIXTURE_LABEL in json.dumps(document)

    missing_out = tmp_path / "out" / "missing.json"
    refused = _run_descriptor(primary, tmp_path / "absent.json", missing_out)
    assert refused.returncode == 2
    assert not missing_out.exists()


@pytest.mark.parametrize("bad_id", ["", "Not a slug", "Mock-Evaluator", "mock-evaluator\n", "-a"])
def test_mock_runner_refuses_invalid_evaluator_id(tmp_path, bad_id):
    from datetime import UTC, datetime

    mock_mod = _mock_module()
    manifest = _manifest(tmp_path, b'{"trials": []}')
    out = tmp_path / "out" / "result.json"
    env = dict(os.environ, PYTHONPATH=str(ROOT / "src"))
    completed = subprocess.run(
        [
            sys.executable,
            "-m",
            "livingproof_evaluator_mock",
            "--mock",
            "pass",
            f"--id={bad_id}",
            str(manifest),
            "--out",
            str(out),
        ],
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )
    assert completed.returncode == 2
    assert "expected lowercase slug" in completed.stderr
    assert not out.exists()

    with pytest.raises(ValueError, match="expected lowercase slug"):
        mock_mod.result("pass", manifest, datetime.now(UTC), evaluator_id=bad_id)


def test_wheel_and_sdist_ship_primary_descriptor_with_unique_ids(tmp_path):
    out = tmp_path / "dist"
    subprocess.run(
        [sys.executable, "-m", "hatchling", "build", "-t", "wheel", "-t", "sdist", "-d", str(out)],
        cwd=ROOT,
        check=True,
        capture_output=True,
    )
    [wheel] = sorted(out.glob("*.whl"))
    [sdist] = sorted(out.glob("*.tar.gz"))
    source_bytes = (ROOT / "livingproof-evaluator.json").read_bytes()

    with zipfile.ZipFile(wheel) as archive:
        shipped = "livingproof_evaluator_mock/livingproof-evaluator.json"
        assert archive.read(shipped) == source_bytes
        primary_matches = [
            name for name in archive.namelist() if Path(name).name == "livingproof-evaluator.json"
        ]
        assert primary_matches == [shipped]

    sdist_extract = tmp_path / "sdist_src"
    with tarfile.open(sdist, "r:gz") as archive:
        members = [
            member
            for member in archive.getmembers()
            if member.name.count("/") == 1 and member.name.endswith("/livingproof-evaluator.json")
        ]
        assert len(members) == 1
        extracted = archive.extractfile(members[0])
        assert extracted is not None
        assert extracted.read() == source_bytes
        archive.extractall(sdist_extract, filter="data")

    [sdist_root] = [p for p in sdist_extract.iterdir() if p.is_dir()]
    rebuilt = tmp_path / "rebuilt"
    subprocess.run(
        [sys.executable, "-m", "hatchling", "build", "-t", "wheel", "-d", str(rebuilt)],
        cwd=sdist_root,
        check=True,
        capture_output=True,
    )
    [rebuilt_wheel] = sorted(rebuilt.glob("*.whl"))

    for label, archive_path in (("wheel", wheel), ("sdist_wheel", rebuilt_wheel)):
        venv = tmp_path / f"venv_{label}"
        subprocess.run([sys.executable, "-m", "venv", str(venv)], check=True, capture_output=True)
        python = venv / "bin" / "python"
        subprocess.run(
            [str(python), "-m", "pip", "install", "--no-deps", "--no-index", str(archive_path)],
            check=True,
            capture_output=True,
        )
        probe = (
            "import json\n"
            "from importlib.metadata import distribution\n"
            "from pathlib import Path\n"
            "dist = distribution('livingproof-evaluator')\n"
            "files = [f for f in (dist.files or ()) if f.suffix == '.json' and (\n"
            "    f.name == 'livingproof-evaluator.json' or 'descriptors' in f.parts\n"
            ")]\n"
            "loaded = {}\n"
            "for rel in files:\n"
            "    doc = json.loads(Path(str(dist.locate_file(rel))).read_text(encoding='utf-8'))\n"
            "    loaded[rel.as_posix()] = doc['id']\n"
            "print(json.dumps(loaded))\n"
        )
        shown = subprocess.run(
            [str(python), "-I", "-c", probe],
            cwd=tmp_path,
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()
        loaded = json.loads(shown)
        assert loaded == {
            "livingproof_evaluator_mock/descriptors/mock-evaluator-advisory.json": "mock-evaluator-advisory",
            "livingproof_evaluator_mock/descriptors/mock-evaluator-fail.json": "mock-evaluator-fail",
            "livingproof_evaluator_mock/descriptors/mock-evaluator-pass.json": "mock-evaluator-pass",
            "livingproof_evaluator_mock/livingproof-evaluator.json": "mock-evaluator",
        }, label


def test_only_a_released_main_push_deploys_the_manual():
    assert VERIFY.read_text().count("pages: write") == 1
    deploy = job(VERIFY, "deploy-manual")
    assert "pages: write" in deploy
    assert "github.event_name == 'push'" in deploy
    assert "github.ref == 'refs/heads/main'" in deploy
    assert "needs.release.outputs.published == 'true'" in deploy
