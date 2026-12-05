# SPDX-License-Identifier: Apache-2.0
"""Independent schema probes for the INCONCLUSIVE run reading (livingproof-evaluator#38)."""

from __future__ import annotations

import copy

import pytest
from validate_contract import validate_document

from support import ROOT, load_json, result_schema, schema_errors

NA = load_json(ROOT / "examples" / "integrity" / "all-not-applicable" / "result.json")
CLEAN = load_json(ROOT / "examples" / "integrity" / "clean" / "result.json")
INCONCLUSIVE = {
    "test_system_status": "INCONCLUSIVE",
    "conclusion": "INCONCLUSIVE",
    "success": False,
}
COMPLETED = {"test_system_status": "COMPLETED", "success": True, "percentage": 100}


def _doc(base: dict, run_edit: dict, drop: tuple[str, ...] = ()) -> dict:
    document = copy.deepcopy(base)
    run = document["integrity"]["run"]
    for key in drop:
        run.pop(key, None)
    run.update(run_edit)
    return document


def _mixed() -> dict:
    document = copy.deepcopy(CLEAN)
    not_applicable = copy.deepcopy(NA["integrity"]["checks"][0])
    checks = document["integrity"]["checks"]
    document["integrity"]["checks"] = [c for c in checks if c["id"] != not_applicable["id"]]
    document["integrity"]["checks"].append(not_applicable)
    return document


def _valid(document: dict) -> bool:
    return schema_errors(result_schema(), document) == [] and validate_document(document) == []


@pytest.mark.parametrize(
    ("edit", "drop", "expected"),
    [
        ({}, (), True),
        ({"percentage": 100}, (), False),
        ({"success": True}, (), False),
        ({}, ("conclusion",), False),
        ({**COMPLETED}, ("conclusion",), False),
        ({"test_system_status": "ERROR", "success": False, "percentage": 0}, (), False),
    ],
)
def test_all_not_applicable_probe_matrix(edit, drop, expected) -> None:
    assert _valid(_doc(NA, edit, drop)) is expected


def test_mixed_run_reads_as_before() -> None:
    assert _valid(_mixed())


def test_empty_checks_are_refused() -> None:
    document = copy.deepcopy(NA)
    document["integrity"]["checks"] = []
    assert not _valid(document)


def test_a_run_with_an_applicable_check_cannot_be_inconclusive() -> None:
    for base in (_mixed(), _doc(CLEAN, {}, ())):
        document = _doc(base, INCONCLUSIVE, ("percentage",))
        assert not _valid(document)
