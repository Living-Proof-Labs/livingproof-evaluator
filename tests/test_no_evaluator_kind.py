# SPDX-License-Identifier: Apache-2.0
"""Issue 105: the evaluator kind is gone from the 2.x contract.

What a result or request carries now decides the rules, not a declared kind. Every check here
goes through the repository validator (tools/validate_contract.py) or the published schemas.
"""

from __future__ import annotations

import copy

import pytest
from validate_contract import validate_document

from support import EXAMPLES, SCHEMA_ROOT, load_json, schema_errors

RESULTS = {
    "scenario": EXAMPLES / "scenario" / "graded" / "result.json",
    "integrity": EXAMPLES / "integrity" / "clean" / "result.json",
    "advisory": EXAMPLES / "advisory" / "battery-thermal" / "result.json",
}
REQUESTS = {
    "scenario": EXAMPLES / "scenario" / "graded" / "request.json",
    "integrity": EXAMPLES / "integrity" / "clean" / "request.json",
}
KINDS = ("scenario", "integrity", "advisory")


def result(payload: str) -> dict:
    return copy.deepcopy(load_json(RESULTS[payload]))


def request(payload: str) -> dict:
    return copy.deepcopy(load_json(REQUESTS[payload]))


def no_payload_result() -> dict:
    """A result with a descriptor and no scenario, integrity or advisory payload."""
    document = result("advisory")
    document.pop("advisory")
    return document


@pytest.mark.parametrize("payload", sorted(RESULTS))
def test_a_result_without_a_kind_validates(payload: str) -> None:
    document = result(payload)
    assert "kind" not in document["evaluator"]
    assert validate_document(document) == []


def test_a_result_with_only_a_descriptor_validates() -> None:
    assert validate_document(no_payload_result()) == []


@pytest.mark.parametrize("payload", sorted(RESULTS))
@pytest.mark.parametrize("kind", KINDS)
def test_a_result_that_still_declares_a_kind_is_refused(payload: str, kind: str) -> None:
    document = result(payload)
    document["evaluator"]["kind"] = kind
    assert any(error.startswith("evaluator") for error in validate_document(document))


@pytest.mark.parametrize("payload", sorted(REQUESTS))
def test_a_request_without_a_kind_validates_and_with_one_is_refused(payload: str) -> None:
    document = request(payload)
    assert validate_document(document) == []
    document["evaluator"]["kind"] = payload
    assert validate_document(document) != []


def test_a_request_with_both_payloads_is_refused() -> None:
    document = request("scenario")
    document["integrity"] = request("integrity")["integrity"]
    assert validate_document(document) != []


@pytest.mark.parametrize(
    ("first", "second"),
    [("scenario", "integrity"), ("scenario", "advisory"), ("integrity", "advisory")],
)
def test_a_result_carries_at_most_one_payload(first: str, second: str) -> None:
    document = result(first)
    if "descriptor" not in document:
        # A descriptor that matches this result, so only the second payload can refuse it.
        descriptor = copy.deepcopy(result("advisory")["descriptor"])
        descriptor["title"] = document["evaluator"]["display_name"]
        descriptor["version"] = document["evaluator"]["version"]
        document["descriptor"] = descriptor
    assert validate_document(document) == []
    document[second] = result(second)[second]
    errors = validate_document(document)
    assert errors != []
    assert all(error.startswith("<root>") for error in errors)


def test_a_result_with_no_payload_needs_a_descriptor() -> None:
    document = no_payload_result()
    document.pop("descriptor")
    assert validate_document(document) != []


@pytest.mark.parametrize("build", [lambda: result("advisory"), no_payload_result])
def test_an_evaluator_without_a_scenario_payload_may_declare_a_verdict_finding(build) -> None:
    document = build()
    assert "scenario" not in document
    document["descriptor"]["tier"] = "verdict"
    document["descriptor"]["findings"] = [
        {"text": "The pack stayed inside its rated range.", "tier": "verdict"}
    ]
    assert validate_document(document) == []


@pytest.mark.parametrize("payload", sorted(RESULTS))
@pytest.mark.parametrize(
    ("version", "accepted"),
    [("2.0.0", True), ("2.7.3", True), ("1.13.0", False), ("1.0.0", False), ("3.0.0", False)],
)
def test_the_result_format_major_is_2(payload: str, version: str, accepted: bool) -> None:
    document = result(payload)
    document["format"] = f"livingproof-evaluator-result/{version}"
    assert (validate_document(document) == []) is accepted


@pytest.mark.parametrize("payload", sorted(REQUESTS))
@pytest.mark.parametrize(
    ("version", "accepted"), [("2.0.0", True), ("2.4.1", True), ("1.9.0", False), ("3.0.0", False)]
)
def test_the_request_format_major_is_2(payload: str, version: str, accepted: bool) -> None:
    document = request(payload)
    document["format"] = f"livingproof-evaluator-request/{version}"
    assert (validate_document(document) == []) is accepted


@pytest.mark.parametrize(("value", "accepted"), [("/2", True), ("/1", False), ("/3", False)])
def test_the_implementation_format_is_2(value: str, accepted: bool) -> None:
    schema = load_json(SCHEMA_ROOT / "implementation.schema.json")
    document = copy.deepcopy(load_json(EXAMPLES / "implementation" / "scenario.json"))
    document["format"] = f"livingproof-evaluator-implementation{value}"
    assert (schema_errors(schema, document) == []) is accepted


def test_an_implementation_that_declares_a_kind_is_refused() -> None:
    schema = load_json(SCHEMA_ROOT / "implementation.schema.json")
    document = copy.deepcopy(load_json(EXAMPLES / "implementation" / "scenario.json"))
    assert schema_errors(schema, document) == []
    document["kind"] = "scenario"
    assert schema_errors(schema, document) != []


def test_an_integrity_payload_is_dispatched_to_the_check_registry_without_a_kind() -> None:
    document = result("integrity")
    document["integrity"]["checks"][0]["id"] = "no-such-check"
    assert validate_document(document) != []


def test_a_duplicate_advisory_trial_index_is_refused_without_a_kind() -> None:
    document = result("advisory")
    trials = document["advisory"]["trials"]
    trials[1]["index"] = trials[0]["index"]
    assert any("index" in error for error in validate_document(document))
