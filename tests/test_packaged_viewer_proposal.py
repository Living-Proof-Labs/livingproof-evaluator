# SPDX-License-Identifier: Apache-2.0
"""Non-executing reference proof for the proposed package/data binding, not a loader."""

import copy
import hashlib
import json
import re
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator, ValidationError

from support import EXAMPLES, SCHEMA_ROOT, load_json, schema_errors

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = json.loads((ROOT / "proposals/packaged-recording-viewer/contract.schema.json").read_text())
VALIDATOR = Draft202012Validator(SCHEMA)
ASSET = b"<!doctype html><title>Non-executed reference fixture</title>"
# Synthetic values with the real G1 nesting: trial identity is not on the wrapper.
RECORDING = json.dumps(
    {
        "format": "example-recording/1",
        "trials": [
            {
                "trial": {
                    "run_id": "run-1",
                    "configuration": "stock",
                    "index": 1,
                    "observation_sha256": "a" * 64,
                },
                "simulator": {"status": "available", "sample_count": 1, "snapshots": []},
                "robot": {"status": "empty"},
            }
        ],
    }
).encode()


def example_format_validator(raw, expected_format):
    """A format-owned reference adapter, not a complete Health format validator.

    Both consumers must delegate to the same released format validator; neither
    publisher independently guesses where trial identity lives.
    """
    document = json.loads(raw)
    if document["format"] != expected_format:
        raise ValueError("recording format mismatch")
    identities = []
    for record in document["trials"]:
        if not isinstance(record.get("simulator"), dict) or not isinstance(
            record.get("robot"), dict
        ):
            raise TypeError("missing recording sections")
        trial = record["trial"]
        if type(trial.get("index")) is not int or trial["index"] <= 0:
            raise ValueError("invalid recorded trial")
        identities.append(trial)
    return identities


def sha(data):
    return hashlib.sha256(data).hexdigest()


def contribution():
    return {
        "kind": "packaged-recording-viewer/1",
        "asset": {"path": "assets/player.html", "sha256": sha(ASSET), "media_type": "text/html"},
        "recording_format": "example-recording/1",
        "binding": "details-file-and-trial/1",
    }


def reference_binding(
    declaration, package_files, provenance, selected, raw, expected_digest, trial, format_validator
):
    """Selected/provenance are inputs from an external trusted loader, not assertions in data.

    Returns digests only. This does not grant execution authority or implement archive extraction.
    """
    VALIDATOR.validate(declaration)
    if selected.get("immutable") is not True or not re.fullmatch(
        r"v[0-9]+\.[0-9]+\.[0-9]+", selected.get("tag", "")
    ):
        raise ValueError("expected immutable stable release")
    if provenance != {key: value for key, value in selected.items() if key != "immutable"}:
        raise ValueError("selected release and actual evaluator provenance differ")
    asset = package_files[declaration["asset"]["path"]]
    if sha(asset) != declaration["asset"]["sha256"] or sha(raw) != expected_digest:
        raise ValueError("asset or recording digest mismatch")
    if type(trial["index"]) is not int or trial["index"] <= 0:
        raise ValueError("invalid selected trial")
    identities = format_validator(raw, declaration["recording_format"])
    matches = [identity for identity in identities if identity == trial]
    if len(matches) != 1:
        raise ValueError("missing or ambiguous exact trial")
    return sha(asset), sha(raw)


def fixture():
    return [
        contribution(),
        {"assets/player.html": ASSET},
        {
            "repository": "example/evaluator",
            "tag": "v1.2.3",
            "commit": "b" * 40,
            "installed_version": "1.2.3",
            "descriptor_sha256": "c" * 64,
        },
        None,
        RECORDING,
        sha(RECORDING),
        json.loads(RECORDING)["trials"][0]["trial"],
        example_format_validator,
    ]


def test_contract_vector_binds_asset_and_nested_trial_recording():
    args = fixture()
    args[3] = dict(copy.deepcopy(args[2]), immutable=True)
    assert reference_binding(*args) == (sha(ASSET), sha(RECORDING))


@pytest.mark.parametrize(
    "path",
    [
        "../player.html",
        "/player.html",
        "a//player.html",
        "a/./player.html",
        "https://example.com/player.html",
        "a\\player.html",
        "player.html\n",
    ],
)
def test_rejects_paths_outside_the_selected_package(path):
    candidate = contribution()
    candidate["asset"]["path"] = path
    with pytest.raises(ValidationError):
        VALIDATOR.validate(candidate)


@pytest.mark.parametrize(
    "field", ["url", "repository", "version", "sandbox", "script", "permissions", "approval"]
)
def test_rejects_second_source_pin_or_execution_grant(field):
    candidate = contribution()
    candidate[field] = "not-authorized"
    with pytest.raises(ValidationError):
        VALIDATOR.validate(candidate)


@pytest.mark.parametrize(
    "case",
    [
        "mutable-release",
        "dev-provenance",
        "asset",
        "recording",
        "missing-asset",
        "format",
        "duplicate",
        "wrong-run",
        "bool-index",
        "flat-trial",
        "recorded-bool-index",
    ],
)
def test_refuses_mismatched_input(case):
    args = fixture()
    args[3] = dict(copy.deepcopy(args[2]), immutable=True)
    if case == "mutable-release":
        args[3]["immutable"] = False
    elif case == "dev-provenance":
        args[2]["installed_version"] = "1.2.3.dev1"
    elif case == "asset":
        args[1]["assets/player.html"] += b"changed"
    elif case == "recording":
        args[4] += b" "
    elif case == "missing-asset":
        args[1] = {}
    elif case == "wrong-run":
        args[6]["run_id"] = "another-run"
    elif case == "bool-index":
        args[6]["index"] = True
    else:
        data = json.loads(RECORDING)
        if case == "format":
            data["format"] = "other/1"
        elif case == "flat-trial":
            data["trials"][0] = data["trials"][0]["trial"]
        elif case == "recorded-bool-index":
            data["trials"][0]["trial"]["index"] = True
        else:
            data["trials"] *= 2
        args[4] = json.dumps(data).encode()
        args[5] = sha(args[4])
    with pytest.raises((ValueError, KeyError, TypeError)):
        reference_binding(*args)


def test_proposal_does_not_activate_executable_fields_in_existing_contract():
    descriptor = load_json(EXAMPLES / "implementation/run-integrity.json")
    assert not schema_errors(load_json(SCHEMA_ROOT / "implementation.schema.json"), descriptor)
    descriptor["presentation"] = contribution()
    assert schema_errors(load_json(SCHEMA_ROOT / "implementation.schema.json"), descriptor)
