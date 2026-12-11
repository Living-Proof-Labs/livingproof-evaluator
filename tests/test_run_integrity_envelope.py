# SPDX-License-Identifier: Apache-2.0
"""Run Integrity results on the shared 2.x envelope.

capability-verifier v7 validates a result with Draft 2020-12 against the installed
livingproof-evaluator ``evaluator-result`` schema. It resolves ``$id`` references from
that package and does not fetch them. This test does the same with this repository's
``schema/`` directory, which is what that package ships.

``plan-conformance-conformant.json`` is that commit's conformant plan-conformance
example with the format set to ``livingproof-evaluator-result/2.0.0`` and
``evaluator.kind`` removed. ``completeness-missing-trial-name.json`` is the
completeness result that commit writes when the manifest names no trial, on the
same envelope. Since #185 the envelope only requires an integrity payload to be
an object, so both validate.
"""

from __future__ import annotations

import json
from pathlib import Path

import jsonschema
import pytest
from referencing import Registry, Resource
from referencing.exceptions import Unretrievable
from referencing.jsonschema import DRAFT202012

from support import SCHEMA_ROOT

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "run-integrity"
PLAN = FIXTURES / "plan-conformance-conformant.json"
COMPLETENESS = FIXTURES / "completeness-missing-trial-name.json"
SCHEMA_ID_PREFIX = "https://github.com/Living-Proof-Labs/livingproof-evaluator/schema/"
RESULT_SCHEMA = "evaluator-result.schema.json"


def _read(relative: str) -> dict:
    """One schema file, the way capability-verifier v7 reads the installed package."""
    parts = relative.split("/")
    if not relative or any(part in {"", ".", ".."} for part in parts):
        raise AssertionError(f"schema {relative!r} is not a schema path")
    path = SCHEMA_ROOT.joinpath(*parts)
    if not path.is_file():
        raise AssertionError(f"schema {relative} is not in the contract")
    return json.loads(path.read_text())


def _registry() -> Registry:
    """Resolve schema ``$id`` values to files under ``schema/``, as v7 does."""

    def retrieve(uri: str):
        if not uri.startswith(SCHEMA_ID_PREFIX):
            raise Unretrievable(f"no schema for {uri}")
        relative = uri[len(SCHEMA_ID_PREFIX) :]
        try:
            document = _read(relative)
        except AssertionError as exc:
            raise Unretrievable(relative) from exc
        return Resource.from_contents(document, default_specification=DRAFT202012)

    return Registry(retrieve=retrieve)


def accept_result(document: dict) -> None:
    """Draft 2020-12 against ``evaluator-result.schema.json``, with its references."""
    schema = _read(RESULT_SCHEMA)
    jsonschema.Draft202012Validator(schema, registry=_registry()).validate(document)


def _load(path: Path) -> dict:
    document = json.loads(path.read_text())
    assert document["format"] == "livingproof-evaluator-result/2.0.0"
    assert "kind" not in document["evaluator"]
    return document


def test_plan_conformance_1_2_0_validates() -> None:
    """The conformant plan-conformance example, as a 2.x result with no kind."""
    document = _load(PLAN)
    check = document["integrity"]["checks"][0]
    assert check["id"] == "plan-conformance"
    assert check["version"] == "1.2.0"
    assert check["findings"] == []
    assert check["not_checked"] == []
    accept_result(document)


def test_completeness_missing_trial_name_validates() -> None:
    """A completeness finding with no trial id still passes the envelope."""
    document = _load(COMPLETENESS)
    finding = document["integrity"]["checks"][0]["findings"][0]
    assert document["integrity"]["checks"][0]["id"] == "completeness"
    assert finding["category"] == "missing-trial-name"
    assert "trial_id" not in finding
    assert document["integrity"]["trials"][0]["id"] == "unnamed"
    accept_result(document)


def test_an_invalid_envelope_is_still_rejected() -> None:
    """Format 1.x and ``evaluator.kind`` are still refused. The check payload is not why."""
    original = _load(PLAN)
    with_kind = json.loads(json.dumps(original))
    with_kind["evaluator"]["kind"] = "integrity"
    with pytest.raises(jsonschema.ValidationError, match="kind"):
        accept_result(with_kind)

    old_format = json.loads(json.dumps(original))
    old_format["format"] = "livingproof-evaluator-result/1.0.0"
    with pytest.raises(jsonschema.ValidationError, match="format"):
        accept_result(old_format)

    not_an_object = json.loads(json.dumps(original))
    not_an_object["integrity"] = []
    with pytest.raises(jsonschema.ValidationError, match="not of type 'object'"):
        accept_result(not_an_object)
