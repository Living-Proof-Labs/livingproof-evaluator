# SPDX-License-Identifier: Apache-2.0
"""Boundary probes for optional per-step details (issue 95), added in verification.

These cover the cases checked by hand during review: non-number values that a
loose validator might coerce, a details value that is not a full object, every
earlier 1.x minor, the shipped example, and that the shared definition names no
evaluator.
"""

from __future__ import annotations

import json

import pytest
from validate_contract import validate_document

from support import EXAMPLES, SCHEMA_ROOT, load_json

DETAILS = {"observed": 0.62, "threshold": 0.5, "margin": -0.12, "unit": "meters"}


def _with(details: object, fmt: str = "livingproof-evaluator-result/1.4.0") -> dict:
    document = json.loads(json.dumps(load_json(EXAMPLES / "scenario" / "graded" / "result.json")))
    document["format"] = fmt
    document["scenario"]["steps"][1]["details"] = details
    return document


@pytest.mark.parametrize("key", ["observed", "threshold", "margin"])
@pytest.mark.parametrize("value", [True, None, [1], {"value": 1}])
def test_numbers_reject_booleans_null_and_containers(key: str, value: object) -> None:
    assert validate_document(_with({**DETAILS, key: value})), (key, value)


@pytest.mark.parametrize("value", [None, True, [], ["meters"]])
def test_unit_rejects_non_strings(value: object) -> None:
    assert validate_document(_with({**DETAILS, "unit": value})), value


@pytest.mark.parametrize("details", [{}, [0.62, 0.5, -0.12, "meters"], "0.62 m", 0.62, None])
def test_details_must_be_the_full_object(details: object) -> None:
    assert validate_document(_with(details)), details


def test_integers_and_a_negative_margin_are_numbers() -> None:
    assert (
        validate_document(_with({"observed": 1, "threshold": 2, "margin": -1, "unit": "s"})) == []
    )


@pytest.mark.parametrize("minor", ["1.1.0", "1.2.0", "1.3.0", "1.4.0"])
def test_every_minor_from_1_1_accepts_and_omits_details(minor: str) -> None:
    fmt = f"livingproof-evaluator-result/{minor}"
    assert validate_document(_with(DETAILS, fmt)) == []
    document = _with(DETAILS, fmt)
    del document["scenario"]["steps"][1]["details"]
    assert validate_document(document) == []


def test_the_example_validates_and_its_inconclusive_step_omits_details() -> None:
    document = load_json(EXAMPLES / "scenario" / "graded-with-details" / "result.json")
    assert document["format"] == "livingproof-evaluator-result/1.4.0"
    assert validate_document(document) == []
    steps = document["scenario"]["steps"]
    assert all("details" in s for s in steps if s["verdict"] in {"PASS", "FAIL"})
    assert all("details" not in s for s in steps if s["verdict"] == "INCONCLUSIVE")


def test_the_shared_definition_names_no_evaluator() -> None:
    text = json.dumps(load_json(SCHEMA_ROOT / "defs.schema.json")["$defs"]["step_details"]).lower()
    for word in ("scenario", "integrity", "advisory", "const", "enum"):
        assert word not in text, word
