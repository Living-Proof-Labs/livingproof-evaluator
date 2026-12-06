# SPDX-License-Identifier: Apache-2.0
"""Optional Run Integrity rows on the descriptor (issue 86).

``descriptor.facts`` is an optional array of rows. A row has a ``state`` (passed,
failed, not_checked or setting), a plain ``label`` and a plain ``detail``. A
setting row may also carry ``default: true``. A result without ``facts`` is
unchanged.
"""

from __future__ import annotations

import json

import pytest
from validate_contract import consumer_accepts, validate_document

from support import EXAMPLES, ROOT, SCHEMA_ROOT, load_json, schema_errors

EXAMPLE = EXAMPLES / "descriptor" / "integrity-with-facts" / "result.json"
STATES = ("passed", "failed", "not_checked", "setting")
ORDER = ("failed", "passed", "not_checked", "setting")
ROW = {
    "passed": {
        "state": "passed",
        "label": "Runner, world and settings match the lock",
        "detail": "Nothing wrong.",
    },
    "failed": {"state": "failed", "label": "Trial evidence", "detail": "A trial is missing."},
    "not_checked": {
        "state": "not_checked",
        "label": "Verifier",
        "detail": "The run did not record its verifier, so it could not be compared.",
    },
    "setting": {"state": "setting", "label": "Longest gap allowed", "detail": "0.05 s"},
}


def _copy(document: dict) -> dict:
    return json.loads(json.dumps(document))


def _base() -> dict:
    document = _copy(load_json(EXAMPLES / "descriptor" / "integrity-without-icon" / "result.json"))
    assert "facts" not in document["descriptor"]
    return document


def _with_rows(rows: object) -> dict:
    document = _base()
    document["descriptor"]["facts"] = rows
    return document


def test_results_without_facts_still_validate() -> None:
    document = _base()
    assert "facts" not in document["descriptor"]
    assert validate_document(document) == []
    older = load_json(EXAMPLES / "descriptor" / "scenario-with-icon" / "result.json")
    assert validate_document(older) == []
    clean = load_json(EXAMPLES / "descriptor" / "integrity-without-icon" / "result.json")
    clean.pop("descriptor")
    assert validate_document(clean) == []


@pytest.mark.parametrize("state", STATES)
def test_a_valid_row_of_each_state(state: str) -> None:
    assert validate_document(_with_rows([ROW[state]])) == []


def test_an_empty_facts_array_is_valid() -> None:
    assert validate_document(_with_rows([])) == []


def test_a_setting_row_may_carry_default_true_or_false() -> None:
    for flag in (True, False):
        row = {**ROW["setting"], "default": flag}
        assert validate_document(_with_rows([row])) == []


def test_every_state_together_validates_in_the_documented_order() -> None:
    rows = [ROW["failed"], ROW["passed"], ROW["not_checked"], ROW["setting"]]
    assert validate_document(_with_rows(rows)) == []


def test_the_published_example_validates_and_matches_the_row_shape() -> None:
    document = load_json(EXAMPLE)
    assert validate_document(document) == []
    rows = document["descriptor"]["facts"]
    assert [row["state"] for row in rows] == sorted(
        (row["state"] for row in rows), key=ORDER.index
    ), "failed, then passed, then not_checked, then setting"
    assert {row["state"] for row in rows} == set(STATES)
    for row in rows:
        assert set(row) <= {"state", "label", "detail", "default"}
        if "default" in row:
            assert row["state"] == "setting"
            assert row["default"] is True
            assert "(Default)" not in row["detail"]
    assert any("default" in row for row in rows)


def test_an_unknown_state_is_rejected() -> None:
    for state in ("pass", "fail", "info", "Passed", "", None, 1):
        assert validate_document(_with_rows([{**ROW["passed"], "state": state}])), state


def test_a_missing_state_label_or_detail_is_rejected() -> None:
    for key in ("state", "label", "detail"):
        row = {k: v for k, v in ROW["passed"].items() if k != key}
        assert validate_document(_with_rows([row])), key


def test_an_empty_label_or_detail_is_rejected() -> None:
    for key in ("label", "detail"):
        for value in ("", "   ", "\u200b", None, 3):
            assert validate_document(_with_rows([{**ROW["passed"], key: value}])), (key, value)


def test_label_and_detail_are_plain_text_with_limits() -> None:
    assert validate_document(_with_rows([{**ROW["passed"], "label": "R&D"}])) == []
    for key in ("label", "detail"):
        assert validate_document(_with_rows([{**ROW["passed"], key: "<b>x</b>"}])), key
        assert validate_document(_with_rows([{**ROW["passed"], key: "a\nb"}])), key
    assert validate_document(_with_rows([{**ROW["passed"], "label": "x" * 80}])) == []
    assert validate_document(_with_rows([{**ROW["passed"], "label": "x" * 81}]))
    assert validate_document(_with_rows([{**ROW["passed"], "detail": "x" * 280}])) == []
    assert validate_document(_with_rows([{**ROW["passed"], "detail": "x" * 281}]))


def test_an_extra_key_on_a_row_is_rejected() -> None:
    for key in ("status", "value", "color", "icon", "group", "extra"):
        assert validate_document(_with_rows([{**ROW["passed"], key: "x"}])), key


def test_default_on_a_row_that_is_not_a_setting_is_rejected() -> None:
    for state in ("passed", "failed", "not_checked"):
        for flag in (True, False):
            row = {**ROW[state], "default": flag}
            assert validate_document(_with_rows([row])), (state, flag)


def test_a_default_that_is_not_a_boolean_is_rejected() -> None:
    for value in ("true", "yes", 1, 0, None, [], {}):
        row = {**ROW["setting"], "default": value}
        assert validate_document(_with_rows([row])), value


def test_facts_must_be_an_array_of_objects() -> None:
    for value in ({}, "rows", None, [None], ["passed"], [[ROW["passed"]]]):
        assert validate_document(_with_rows(value)), value


def test_facts_holds_at_most_fifty_rows() -> None:
    assert validate_document(_with_rows([ROW["passed"]] * 50)) == []
    assert validate_document(_with_rows([ROW["passed"]] * 51))


def test_a_consumer_drops_an_unknown_field_beside_facts() -> None:
    document = _with_rows([ROW["passed"]])
    assert validate_document(document) == []
    document["future_field"] = {"ignored": True}
    assert validate_document(document)
    assert consumer_accepts(document) is True


def test_a_request_does_not_carry_facts() -> None:
    request = load_json(EXAMPLES / "descriptor" / "integrity-without-icon" / "request.json")
    request["descriptor"] = {"tier": "test_system_status", "facts": [ROW["passed"]]}
    assert validate_document(request)


def test_the_schema_states_the_row_shape_and_the_cap() -> None:
    schema = load_json(SCHEMA_ROOT / "descriptor.schema.json")
    facts = schema["properties"]["facts"]
    assert facts["maxItems"] == 50
    assert "facts" not in schema["required"]
    row = schema["$defs"]["fact"]
    assert row["additionalProperties"] is False
    assert row["required"] == ["state", "label", "detail"]
    assert row["properties"]["state"]["enum"] == list(STATES)
    assert row["properties"]["default"]["type"] == "boolean"


def test_the_guide_documents_facts_and_the_example() -> None:
    text = (ROOT / "docs" / "evaluator-descriptor.md").read_text()
    for needle in (
        "`facts`",
        "`not_checked`",
        "`setting`",
        "`default`",
        "integrity-with-facts",
        "at most 50",
    ):
        assert needle in text, needle


def test_a_strict_validator_on_v1_11_2_refuses_facts() -> None:
    """A consumer that validates strictly against the previous release refuses facts."""
    older = load_json(ROOT / "tests" / "data" / "descriptor.schema.v1.11.2.json")
    assert "facts" not in older["properties"]
    assert older["additionalProperties"] is False
    document = load_json(EXAMPLE)
    errors = schema_errors(older, document["descriptor"])
    assert any("facts" in item and "unexpected" in item for item in errors), errors
    stripped = {key: value for key, value in document["descriptor"].items() if key != "facts"}
    assert schema_errors(older, stripped) == []
    guide = (ROOT / "docs" / "evaluator-descriptor.md").read_text()
    assert "validates strictly against a release older" in guide
    assert "refuses a result that has it" in guide
