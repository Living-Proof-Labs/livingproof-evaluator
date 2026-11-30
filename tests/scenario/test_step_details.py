# SPDX-License-Identifier: Apache-2.0
"""Optional generic per-step details on the result (issue 95).

A step may carry ``details`` with ``observed``, ``threshold``, ``margin`` and
``unit``. The object is not Scenario-specific. Existing
``livingproof-evaluator-result/1.1.0`` results that omit it stay valid. The
change is additive: a 1.1.0 document may also include the field.
"""

from __future__ import annotations

import json

import pytest
from validate_contract import consumer_accepts, validate_document

from support import EXAMPLES, ROOT, SCHEMA_ROOT, load_json

DETAILS = {
    "observed": 12.4,
    "threshold": 30,
    "margin": 17.6,
    "unit": "s",
}


def _copy(document: dict) -> dict:
    return json.loads(json.dumps(document))


def _graded() -> dict:
    return _copy(load_json(EXAMPLES / "scenario" / "graded" / "result.json"))


def _with_details(
    *,
    format: str = "livingproof-evaluator-result/1.4.0",
    details: dict | None = DETAILS,
    step: int = 0,
) -> dict:
    document = _graded()
    document["format"] = format
    if details is not None:
        document["scenario"]["steps"][step]["details"] = _copy(details)
    return document


def test_existing_1_1_0_results_that_omit_details_still_validate() -> None:
    document = load_json(EXAMPLES / "descriptor" / "scenario-with-icon" / "result.json")
    assert document["format"] == "livingproof-evaluator-result/1.1.0"
    assert all("details" not in step for step in document["scenario"]["steps"])
    assert validate_document(document) == []
    graded = _graded()
    assert graded["format"] == "livingproof-evaluator-result/1.0.0"
    assert validate_document(graded) == []
    assert (
        validate_document(_with_details(format="livingproof-evaluator-result/1.1.0", details=None))
        == []
    )
    assert (
        validate_document(_with_details(format="livingproof-evaluator-result/1.3.0", details=None))
        == []
    )
    assert validate_document(_with_details(details=None)) == []


def test_details_is_a_shared_definition_not_scenario_specific() -> None:
    defs = load_json(SCHEMA_ROOT / "defs.schema.json")["$defs"]["step_details"]
    assert defs["type"] == "object"
    assert defs["additionalProperties"] is False
    assert defs["required"] == ["observed", "threshold", "margin", "unit"]
    assert set(defs["properties"]) == {"observed", "threshold", "margin", "unit"}
    assert defs["properties"]["observed"]["type"] == "number"
    assert defs["properties"]["threshold"]["type"] == "number"
    assert defs["properties"]["margin"]["type"] == "number"
    assert defs["properties"]["unit"]["type"] == "string"
    step = load_json(SCHEMA_ROOT / "scenario" / "result.schema.json")["$defs"]["step"]
    assert "details" not in step["required"]
    ref = step["properties"]["details"]["$ref"]
    assert ref.endswith("defs.schema.json#/$defs/step_details")


def test_a_1_4_0_step_with_details_validates() -> None:
    document = _with_details()
    assert document["format"] == "livingproof-evaluator-result/1.4.0"
    assert validate_document(document) == []


def test_a_1_4_0_result_may_omit_details() -> None:
    assert validate_document(_with_details(details=None)) == []


def test_a_1_1_0_step_with_details_validates() -> None:
    document = _with_details(format="livingproof-evaluator-result/1.1.0")
    assert document["format"] == "livingproof-evaluator-result/1.1.0"
    assert validate_document(document) == []


def test_a_1_0_consumer_accepts_a_1_4_0_result_with_details() -> None:
    document = _with_details()
    assert consumer_accepts(document) is True


@pytest.mark.parametrize("key", ["observed", "threshold", "margin", "unit"])
def test_details_require_all_four_fields(key: str) -> None:
    details = {k: v for k, v in DETAILS.items() if k != key}
    assert validate_document(_with_details(details=details)), key


@pytest.mark.parametrize(
    "key,value",
    [
        ("observed", "12.4"),
        ("threshold", "30"),
        ("margin", "17.6"),
        ("unit", 1),
        ("unit", ""),
    ],
)
def test_details_reject_the_wrong_type_or_an_empty_unit(key: str, value: object) -> None:
    details = {**DETAILS, key: value}
    assert validate_document(_with_details(details=details)), (key, value)


def test_details_reject_an_unknown_field() -> None:
    assert validate_document(_with_details(details={**DETAILS, "note": "extra"}))


def test_the_current_result_format_is_1_4_0() -> None:
    schema = load_json(SCHEMA_ROOT / "evaluator-result.schema.json")
    assert schema["title"] == "livingproof-evaluator-result/1.4.0"
    assert "1.4.0" in schema["description"]
    assert "details" in schema["description"]


def test_the_guide_describes_optional_generic_step_details() -> None:
    text = (ROOT / "docs" / "run-integrity.md").read_text(encoding="utf-8")
    assert "livingproof-evaluator-result/1.4.0" in text
    assert "`details`" in text
    assert "`observed`" in text
    assert "`threshold`" in text
    assert "`margin`" in text
    assert "`unit`" in text
    assert "generic" in text or "not Scenario-specific" in text
    assert "omit" in text or "optional" in text
