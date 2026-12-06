# SPDX-License-Identifier: Apache-2.0
"""The shared envelope. Each evaluator owns and validates its own payload (#185)."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from urllib.parse import urljoin

import pytest

from support import (
    EXAMPLES,
    SCHEMA_ROOT,
    assert_invalid,
    assert_valid,
    example_dirs,
    load_json,
    request_schema,
    result_schema,
    schema_errors,
    schema_registry,
    validator_for,
)

CONTRACT_IDS = "https://github.com/Living-Proof-Labs/livingproof-evaluator/schema/"
PAYLOADS = ("scenario", "integrity")


def payload_key(document: dict) -> str:
    """The one request payload that is present. The payload decides, not a kind field."""
    present = [key for key in PAYLOADS if key in document]
    assert len(present) == 1
    return present[0]


def canonical(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def refs(value: object) -> list[str]:
    found: list[str] = []
    if isinstance(value, dict):
        if isinstance(value.get("$ref"), str):
            found.append(value["$ref"])
        for child in value.values():
            found.extend(refs(child))
    elif isinstance(value, list):
        for child in value:
            found.extend(refs(child))
    return found


def test_schemas_are_draft_2020_12() -> None:
    registry = schema_registry()
    assert registry.contents(CONTRACT_IDS + "defs.schema.json")
    for path in SCHEMA_ROOT.rglob("*.schema.json"):
        schema = load_json(path)
        validator_for(schema)


def test_the_contract_holds_only_the_shared_shapes() -> None:
    """No evaluator-specific schema is left in the generic contract (#185)."""
    assert [path for path in SCHEMA_ROOT.iterdir() if path.is_dir()] == []
    for path in SCHEMA_ROOT.glob("*.schema.json"):
        assert load_json(path)["$id"] == CONTRACT_IDS + path.name


def test_shared_schemas_reference_no_evaluator_specific_schema() -> None:
    """Every $ref is local or names a shared schema that is in this directory (#185)."""
    shared = {CONTRACT_IDS + path.name for path in SCHEMA_ROOT.glob("*.schema.json")}
    for path in SCHEMA_ROOT.rglob("*.schema.json"):
        schema = load_json(path)
        for ref in refs(schema):
            if ref.startswith("#"):
                continue
            target = urljoin(schema["$id"], ref).split("#", 1)[0]
            assert target in shared, f"{path.name}: {ref}"


def test_every_shared_def_is_used_by_a_shared_schema() -> None:
    """defs.schema.json holds only defs the shared schemas use, so no evaluator-specific def
    such as the scenario step_details lingers there (#189)."""
    defs_id = CONTRACT_IDS + "defs.schema.json"
    defs = load_json(SCHEMA_ROOT / "defs.schema.json")
    used = set()
    for path in SCHEMA_ROOT.glob("*.schema.json"):
        schema = load_json(path)
        for ref in refs(schema):
            target, _, pointer = urljoin(schema["$id"], ref).partition("#")
            if target == defs_id and pointer.startswith("/$defs/"):
                used.add(pointer.removeprefix("/$defs/").split("/", 1)[0])
    assert "step_details" not in defs["$defs"]
    assert set(defs["$defs"]) == used


@pytest.mark.parametrize("payload", PAYLOADS)
def test_the_envelope_accepts_any_payload_object(payload: str) -> None:
    """The envelope checks only that a payload is an object. Its evaluator validates the rest."""
    request = load_json(EXAMPLES / "descriptor" / "scenario-with-icon" / "request.json")
    result = load_json(EXAMPLES / "descriptor" / "scenario-with-icon" / "result.json")
    arbitrary = {"not_a_contract_field": [1, {"nested": "value"}], "steps": "anything"}
    for schema, document in ((request_schema(), request), (result_schema(), result)):
        document = json.loads(json.dumps(document))
        document.pop("scenario")
        document[payload] = arbitrary
        assert_valid(schema, document)
        document[payload] = {}
        assert_valid(schema, document)
        for not_an_object in ("text", [arbitrary], 1, None):
            document[payload] = not_an_object
            assert_invalid(schema, document)


def test_a_document_carries_at_most_one_payload() -> None:
    request = load_json(EXAMPLES / "descriptor" / "scenario-with-icon" / "request.json")
    result = load_json(EXAMPLES / "descriptor" / "scenario-with-icon" / "result.json")
    for schema, document in ((request_schema(), request), (result_schema(), result)):
        both = json.loads(json.dumps(document))
        both["integrity"] = {}
        assert_invalid(schema, both)


@pytest.mark.parametrize(
    "example", example_dirs(), ids=lambda path: str(path.relative_to(EXAMPLES))
)
def test_example_validates_against_the_envelope(example: Path) -> None:
    request = load_json(example / "request.json")
    result = load_json(example / "result.json")
    assert_valid(request_schema(), request)
    assert_valid(result_schema(), result)
    assert "kind" not in request["evaluator"]
    assert result["evaluator"] == request["evaluator"]
    assert result["inputs"] == request["inputs"]
    payload = payload_key(request)
    assert payload in result
    other = next(key for key in PAYLOADS if key != payload)
    assert other not in request
    assert other not in result
    assert request["timestamps"]["requested_at"] <= result["timestamps"]["started_at"]
    assert result["timestamps"]["started_at"] <= result["timestamps"]["completed_at"]


@pytest.mark.parametrize(
    "example", example_dirs(), ids=lambda path: str(path.relative_to(EXAMPLES))
)
def test_embedded_inputs_match_their_hashes(example: Path) -> None:
    request = load_json(example / "request.json")
    payload = request[payload_key(request)]
    for ref in request["inputs"]:
        if ref["role"] in payload:
            digest = hashlib.sha256(canonical(payload[ref["role"]])).hexdigest()
            assert ref["sha256"] == digest


def test_a_2_0_consumer_accepts_a_later_minor_with_unknown_fields_and_payloads() -> None:
    from validate_contract import consumer_accepts, validate_document

    clean = load_json(EXAMPLES / "descriptor" / "integrity-with-icon" / "result.json")
    with_field = json.loads(json.dumps(clean))
    with_field["format"] = "livingproof-evaluator-result/2.1.0"
    with_field["future_field"] = {"note": "ignored by a 2.0 consumer"}
    assert consumer_accepts(with_field) is True
    assert schema_errors(result_schema(), with_field)
    observed = load_json(EXAMPLES / "advisory" / "battery-thermal" / "result.json")
    health = {
        "format": "livingproof-evaluator-result/2.1.0",
        "evaluator": observed["evaluator"],
        "inputs": observed["inputs"],
        "timestamps": observed["timestamps"],
        "descriptor": observed["descriptor"],
        "health": {"score": 1},
        "future_field": True,
    }
    assert consumer_accepts(health) is True
    assert schema_errors(result_schema(), health)
    assert validate_document(clean) == []


def test_a_1_x_document_is_not_a_2_0_document() -> None:
    from validate_contract import consumer_accepts

    clean = load_json(EXAMPLES / "descriptor" / "integrity-with-icon" / "result.json")
    old = json.loads(json.dumps(clean))
    old["format"] = "livingproof-evaluator-result/1.4.0"
    old["evaluator"]["kind"] = "integrity"
    assert consumer_accepts(old) is False
    assert schema_errors(result_schema(), old)
