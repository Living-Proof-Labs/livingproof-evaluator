# SPDX-License-Identifier: Apache-2.0
"""The advisory payload on the result envelope (issue 80), without an evaluator kind (#105)."""

from __future__ import annotations

import hashlib
import json
import re
import subprocess

from validate_contract import consumer_accepts, validate_document

from support import (
    EXAMPLES,
    ROOT,
    SCHEMA_ROOT,
    load_json,
    result_schema,
    schema_errors,
)

INVALID = EXAMPLES / "advisory" / "invalid"
RECORDED = EXAMPLES / "advisory" / "recorded-observation"
BATTERY = EXAMPLES / "advisory" / "battery-thermal"


def _copy(document: dict) -> dict:
    return json.loads(json.dumps(document))


def _errors(document: dict) -> list[str]:
    return schema_errors(result_schema(), document)


def _recorded() -> dict:
    return load_json(RECORDED / "result.json")


def _drop_exclusivity(document: dict, pair: set[str]) -> dict:
    """The result schema with the rule that refuses this pair of payloads taken out.

    The rule that an advisory payload needs a descriptor goes too, so a fixture that carries
    two payloads and no descriptor fails only on the pair.
    """
    document["allOf"] = [
        clause
        for clause in document["allOf"]
        if set(clause.get("not", {}).get("required", [])) != pair
        and clause.get("if") != {"required": ["advisory"]}
    ]
    return document


def test_recorded_observation_and_battery_thermal_validate_on_the_same_schema() -> None:
    implementation = load_json(SCHEMA_ROOT / "implementation.schema.json")
    assert implementation["properties"]["id"]["$ref"] == "defs.schema.json#/$defs/slug"
    assert "kind" not in implementation["properties"]
    for name in ("advisory.json", "battery-thermal.json"):
        assert schema_errors(implementation, load_json(EXAMPLES / "implementation" / name)) == []
    recorded = _recorded()
    battery = load_json(BATTERY / "result.json")
    assert validate_document(recorded) == []
    assert validate_document(battery) == []
    assert recorded["evaluator"]["id"] != battery["evaluator"]["id"]
    notes = (BATTERY / "notes.txt").read_bytes()
    assert battery["advisory"]["details_file"]["sha256"] == hashlib.sha256(notes).hexdigest()
    blob = (RECORDED / "health.json").read_bytes()
    assert recorded["advisory"]["details_file"]["sha256"] == hashlib.sha256(blob).hexdigest()
    tool = json.loads(blob)
    assert tool["evaluator_version"] == "1.1.2"
    assert tool["trial"]["index"] == 1
    assert (
        tool["trial"]["observation_sha256"]
        == recorded["advisory"]["trials"][0]["observation_sha256"]
    )
    for text in (implementation, load_json(SCHEMA_ROOT / "evaluator-result.schema.json")):
        raw = json.dumps(text)
        assert "battery-thermal" not in raw
        assert "health" not in raw.lower()


_REPEATED_INDEX_GUIDE = (
    "JSON Schema cannot require unique `index` values when the hashes differ, "
    "so the schema alone accepts a repeated index. `tools/validate_contract.py` refuses it, "
    "and a consumer MUST also refuse it: a loader that validates only against the schema "
    "has to add this check."
)
_REPEATED_INDEX_SCHEMA = (
    "The schema cannot require unique index values; a consumer MUST refuse a repeated index "
    "(tools/validate_contract.py does)."
)


def test_a_1_x_advisory_document_is_refused() -> None:
    document = _recorded()
    document["format"] = "livingproof-evaluator-result/1.3.0"
    document["evaluator"]["kind"] = "advisory"
    assert _errors(document)
    assert validate_document(document)
    assert consumer_accepts(document) is False
    assert consumer_accepts(_recorded()) is True


def test_the_guide_states_what_advisory_may_not_do() -> None:
    guide = (ROOT / "docs" / "advisory.md").read_text()
    assert "It never grades the robot." in guide
    assert "It never changes Scenario, Run Integrity, or the evidence." in guide
    for path in (
        ROOT / "docs" / "index.md",
        ROOT / "docs" / "manual.md",
        ROOT / "tools" / "manual" / "mkdocs.yml",
        ROOT / "docs" / "implementation-descriptor.md",
        ROOT / "docs" / "evaluator-descriptor.md",
    ):
        assert "advisory.md" in path.read_text()
    banned = (
        SCHEMA_ROOT / "implementation.schema.json",
        SCHEMA_ROOT / "evaluator-result.schema.json",
        SCHEMA_ROOT / "defs.schema.json",
        SCHEMA_ROOT / "evaluator-request.schema.json",
        ROOT / "docs" / "advisory.md",
        ROOT / "docs" / "implementation-descriptor.md",
        ROOT / "docs" / "run-integrity.md",
    )
    for path in banned:
        assert "health" not in path.read_text().lower(), path


def test_html_in_details_is_refused() -> None:
    document = load_json(INVALID / "details-html.json")
    assert _errors(document)[0].startswith("advisory/details:")
    loosened = result_schema()
    loosened["$defs"]["advisory_text"]["pattern"] = "^[\\s\\S]*$"
    assert schema_errors(loosened, document) == []
    blank = _recorded()
    blank["advisory"]["summary"] = "   "
    assert _errors(blank)[0].startswith("advisory/summary:")
    newline = _recorded()
    newline["advisory"]["details"] = "line\nbreak"
    assert _errors(newline)[0].startswith("advisory/details:")


def test_summary_over_400_characters_is_refused() -> None:
    document = load_json(INVALID / "summary-too-long.json")
    assert _errors(document)[0].startswith("advisory/summary:")
    loosened = result_schema()
    del loosened["$defs"]["advisory"]["properties"]["summary"]["maxLength"]
    assert schema_errors(loosened, document) == []


def test_details_over_2000_characters_is_refused() -> None:
    document = _recorded()
    document["advisory"]["details"] = "a" * 2001
    assert _errors(document)[0].startswith("advisory/details:")
    loosened = result_schema()
    del loosened["$defs"]["advisory"]["properties"]["details"]["maxLength"]
    assert schema_errors(loosened, document) == []


def test_details_file_uri_rejects_traversal_and_a_scheme() -> None:
    for name in ("details-file-traversal.json", "details-file-scheme.json"):
        document = load_json(INVALID / name)
        assert _errors(document)[0].startswith("advisory/details_file/uri:")
    loosened = result_schema()
    uri = loosened["$defs"]["advisory"]["properties"]["details_file"]["properties"]["uri"]
    uri["pattern"] = "^[\\s\\S]*$"
    for name in ("details-file-traversal.json", "details-file-scheme.json"):
        assert schema_errors(loosened, load_json(INVALID / name)) == []
    for value in ("notes.json?x=1", "notes.json#part", "/tmp/notes.json", "file:notes.json"):
        document = _recorded()
        document["advisory"]["details_file"]["uri"] = value
        assert _errors(document)[0].startswith("advisory/details_file/uri:"), value


def test_details_file_uri_rejects_more_than_256_characters() -> None:
    document = _recorded()
    document["advisory"]["details_file"]["uri"] = ("a" * 252) + ".json"
    assert len(document["advisory"]["details_file"]["uri"]) == 257
    assert _errors(document)[0].startswith("advisory/details_file/uri:")
    loosened = result_schema()
    del loosened["$defs"]["advisory"]["properties"]["details_file"]["properties"]["uri"][
        "maxLength"
    ]
    assert schema_errors(loosened, document) == []


def test_details_file_sha256_must_be_64_hex_characters() -> None:
    document = load_json(INVALID / "details-file-sha256.json")
    assert _errors(document)[0].startswith("advisory/details_file/sha256:")
    loosened = result_schema()
    loosened["$defs"]["advisory"]["properties"]["details_file"]["properties"]["sha256"] = {
        "type": "string"
    }
    assert schema_errors(loosened, document) == []


def test_advisory_forbids_scenario_and_integrity() -> None:
    scenario = load_json(INVALID / "with-scenario.json")
    integrity = load_json(INVALID / "with-integrity.json")
    assert _errors(scenario)
    assert _errors(integrity)
    without_scenario = _drop_exclusivity(result_schema(), {"scenario", "advisory"})
    assert schema_errors(without_scenario, scenario) == []
    assert schema_errors(without_scenario, integrity)
    without_integrity = _drop_exclusivity(result_schema(), {"integrity", "advisory"})
    assert schema_errors(without_integrity, integrity) == []
    assert schema_errors(without_integrity, scenario)


def test_scenario_and_integrity_forbid_advisory() -> None:
    on_integrity = load_json(INVALID / "integrity-carries-advisory.json")
    on_scenario = load_json(INVALID / "scenario-carries-advisory.json")
    assert _errors(on_integrity)
    assert _errors(on_scenario)
    loosened = _drop_exclusivity(result_schema(), {"integrity", "advisory"})
    assert schema_errors(loosened, on_integrity) == []
    assert schema_errors(loosened, on_scenario)
    other = _drop_exclusivity(result_schema(), {"scenario", "advisory"})
    assert schema_errors(other, on_scenario) == []
    assert schema_errors(other, on_integrity)


def test_an_advisory_payload_requires_a_descriptor() -> None:
    missing_descriptor = load_json(INVALID / "missing-descriptor.json")
    assert _errors(missing_descriptor) == ["<root>: 'descriptor' is a required property"]
    loosened = result_schema()
    loosened["allOf"] = [
        clause for clause in loosened["allOf"] if clause.get("if") != {"required": ["advisory"]}
    ]
    assert schema_errors(loosened, missing_descriptor) == []


def test_an_advisory_descriptor_may_declare_any_tier() -> None:
    for tier in ("verdict", "health_finding", "test_system_status", "review", "observation"):
        document = _recorded()
        document["descriptor"]["tier"] = tier
        assert validate_document(document) == [], tier


def test_advisory_rejects_a_grade_and_trials_bind_a_hash() -> None:
    graded = _recorded()
    graded["advisory"]["grade"] = 1
    assert _errors(graded)[0].startswith("advisory:")
    loosened = result_schema()
    del loosened["$defs"]["advisory"]["additionalProperties"]
    assert schema_errors(loosened, graded) == []
    bad_trial = _recorded()
    bad_trial["advisory"]["trials"][0]["observation_sha256"] = "abcd"
    assert _errors(bad_trial)[0].startswith("advisory/trials/0/observation_sha256:")
    missing = _recorded()
    missing["advisory"]["trials"][0].pop("observation_sha256")
    assert _errors(missing)
    opened = result_schema()
    opened["$defs"]["advisory"]["properties"]["trials"]["items"]["required"].remove(
        "observation_sha256"
    )
    assert schema_errors(opened, missing) == []
    negative = _recorded()
    negative["advisory"]["trials"][0]["index"] = -1
    assert _errors(negative)[0].startswith("advisory/trials/0/index:")


_SHA = "ab" * 32
_INVISIBLE = (
    "\u200b",
    "\u200e",
    "\u200f",
    "\u202a",
    "\u202b",
    "\u202c",
    "\u202d",
    "\u202e",
    "\u2060",
    "\u2061",
    "\u2062",
    "\u2063",
    "\u2064",
    "\u2066",
    "\u2067",
    "\u2068",
    "\u2069",
)


def _summary(text: str) -> dict:
    document = _recorded()
    document["advisory"]["summary"] = text
    return document


def _assert_summary_refused(text: str) -> None:
    assert _errors(_summary(text))[0].startswith("advisory/summary:"), repr(text)


def test_plain_text_refuses_a_trailing_newline() -> None:
    assert _errors(_summary("abc")) == []
    _assert_summary_refused("abc\n")


def test_plain_text_refuses_each_angle_bracket_alone() -> None:
    assert _errors(_summary("a&b")) == []
    _assert_summary_refused("a<b")
    _assert_summary_refused("a>b")


def test_plain_text_refuses_c0_controls_other_than_lf() -> None:
    assert _errors(_summary("abc")) == []
    for control in ("\x00", "\t", "\r"):
        _assert_summary_refused(f"a{control}b")


def test_plain_text_refuses_del_and_c1() -> None:
    assert _errors(_summary("abc")) == []
    for control in ("\u007f", "\u0085", "\u009f"):
        _assert_summary_refused(f"a{control}b")


def test_plain_text_refuses_line_separators() -> None:
    assert _errors(_summary("abc")) == []
    _assert_summary_refused("a\u2028b")
    _assert_summary_refused("a\u2029b")


def test_summary_of_only_bom_is_refused() -> None:
    _assert_summary_refused("\ufeff")
    _assert_summary_refused("a\ufeffb")


def test_plain_text_refuses_invisible_and_bidi_controls() -> None:
    assert _errors(_summary("abc")) == []
    for character in _INVISIBLE:
        _assert_summary_refused(character)
        _assert_summary_refused(f"a{character}b")


def test_plain_text_refuses_mongolian_vowel_separator_and_a_lone_surrogate() -> None:
    _assert_summary_refused("\u180e")
    _assert_summary_refused("ab\ud800c")
    _assert_summary_refused("ab\udc00c")
    emoji = "😀" * 400
    assert len(emoji) == 400
    assert _errors(_summary(emoji)) == []
    _assert_summary_refused("😀" * 401)


def test_advisory_text_allows_joiners_inside_real_text() -> None:
    guide = (ROOT / "docs" / "advisory.md").read_text(encoding="utf-8")
    assert "Anything valid here also passes the Reporter's presentation check." in guide
    assert "U+200D" in guide and "U+200C" in guide
    for text in (
        "👩‍💻",
        "🏳️‍🌈",
        "می‌خواهم",
        "漢字のテスト",
        "مرحبا",
        "שלום",
        "e\u0301",
        "a\u200db",
        "a\u200cb",
    ):
        assert _errors(_summary(text)) == [], text
    details = _recorded()
    details["advisory"]["details"] = "The observation is on one line."
    assert _errors(details) == []


def test_advisory_text_refuses_a_value_made_only_of_joiners() -> None:
    _assert_summary_refused("\u200d")
    _assert_summary_refused("\u200c")
    _assert_summary_refused(" \u200d ")


def test_summary_and_details_accept_their_exact_limits() -> None:
    summary = _summary("a" * 400)
    assert len(summary["advisory"]["summary"]) == 400
    assert _errors(summary) == []
    _assert_summary_refused("a" * 401)
    details = _recorded()
    details["advisory"]["details"] = "b" * 2000
    assert _errors(details) == []
    details["advisory"]["details"] = "b" * 2001
    assert _errors(details)[0].startswith("advisory/details:")


def test_details_file_requires_both_fields_and_rejects_an_extra_key() -> None:
    present = _recorded()
    assert _errors(present) == []
    missing_hash = _recorded()
    del missing_hash["advisory"]["details_file"]["sha256"]
    assert _errors(missing_hash)[0].startswith("advisory/details_file:")
    missing_uri = _recorded()
    del missing_uri["advisory"]["details_file"]["uri"]
    assert _errors(missing_uri)[0].startswith("advisory/details_file:")
    extra = _recorded()
    extra["advisory"]["details_file"]["note"] = "x"
    assert _errors(extra)[0].startswith("advisory/details_file:")


def test_details_file_uri_rejects_a_trailing_newline_and_other_extensions() -> None:
    for uri in ("record.json", "record.txt", "dir/record.json"):
        document = _recorded()
        document["advisory"]["details_file"]["uri"] = uri
        assert _errors(document) == [], uri
    for uri in ("a.json\n", "a.JSON", "a.yaml", "a.json.exe"):
        document = _recorded()
        document["advisory"]["details_file"]["uri"] = uri
        assert _errors(document)[0].startswith("advisory/details_file/uri:"), repr(uri)


def test_trial_items_reject_an_extra_key_and_require_an_integer_index() -> None:
    valid = _recorded()
    assert _errors(valid) == []
    extra = _recorded()
    extra["advisory"]["trials"][0]["note"] = "x"
    assert _errors(extra)[0].startswith("advisory/trials/0:")
    missing = _recorded()
    del missing["advisory"]["trials"][0]["index"]
    assert _errors(missing)
    fractional = _recorded()
    fractional["advisory"]["trials"][0]["index"] = 1.5
    assert _errors(fractional)[0].startswith("advisory/trials/0/index:")
    text = _recorded()
    text["advisory"]["trials"][0]["index"] = "1"
    assert _errors(text)[0].startswith("advisory/trials/0/index:")


def test_advisory_summary_and_details_are_each_required() -> None:
    assert _errors(_recorded()) == []
    missing_summary = _recorded()
    del missing_summary["advisory"]["summary"]
    assert any("summary" in error for error in _errors(missing_summary))
    missing_details = _recorded()
    del missing_details["advisory"]["details"]
    assert any("details" in error for error in _errors(missing_details))


def test_advisory_result_format_accepts_later_minors_and_refuses_a_trailing_newline() -> None:
    for version in ("2.0.0", "2.1.0", "2.10.0"):
        document = _recorded()
        document["format"] = f"livingproof-evaluator-result/{version}"
        assert _errors(document) == [], version
    newline = _recorded()
    newline["format"] = "livingproof-evaluator-result/2.0.0\n"
    assert _errors(newline)[0].startswith("format:")


def test_trials_when_present_have_at_least_one_entry() -> None:
    omitted = _recorded()
    del omitted["advisory"]["trials"]
    assert _errors(omitted) == []
    empty = _recorded()
    empty["advisory"]["trials"] = []
    assert _errors(empty)[0].startswith("advisory/trials:")


def test_trials_reject_a_duplicate_entry() -> None:
    document = _recorded()
    document["advisory"]["trials"] = [
        document["advisory"]["trials"][0],
        dict(document["advisory"]["trials"][0]),
    ]
    assert _errors(document)[0].startswith("advisory/trials:")
    distinct = _recorded()
    second = dict(distinct["advisory"]["trials"][0])
    second["index"] = 2
    second["observation_sha256"] = _SHA
    distinct["advisory"]["trials"].append(second)
    assert _errors(distinct) == []


def _with_indexes(*indexes: object) -> dict:
    document = _recorded()
    document["advisory"]["trials"] = [
        {"index": index, "observation_sha256": f"{position:064x}"}
        for position, index in enumerate(indexes)
    ]
    return document


def test_trials_reject_a_duplicate_index() -> None:
    document = _recorded()
    second = dict(document["advisory"]["trials"][0])
    second["observation_sha256"] = _SHA
    document["advisory"]["trials"].append(second)
    assert _errors(document) == []
    errors = validate_document(document)
    assert errors == ["advisory/trials/1/index: repeats advisory/trials/0/index"]
    repeated = _with_indexes(1, 2, 1)
    assert validate_document(repeated) == [
        "advisory/trials/2/index: repeats advisory/trials/0/index"
    ]
    whole_float = _with_indexes(1, 1.0)
    assert validate_document(whole_float) == [
        "advisory/trials/1/index: repeats advisory/trials/0/index"
    ]


def test_advisory_guide_refuses_duplicate_json_keys() -> None:
    text = (ROOT / "docs" / "advisory.md").read_text(encoding="utf-8")
    assert "A consumer MUST refuse a document with duplicate JSON object keys." in text


def test_the_repeated_index_limit_is_stated_for_schema_only_consumers() -> None:
    guide = (ROOT / "docs" / "advisory.md").read_text(encoding="utf-8")
    schema = (SCHEMA_ROOT / "evaluator-result.schema.json").read_text(encoding="utf-8")
    assert _REPEATED_INDEX_GUIDE in guide
    assert _REPEATED_INDEX_SCHEMA in schema


def _advisory_fixtures() -> list:
    found = []
    for path in sorted((EXAMPLES / "advisory").rglob("*.json")):
        document = load_json(path)
        if isinstance(document, dict) and str(document.get("format", "")).startswith(
            "livingproof-evaluator-"
        ):
            found.append(path)
    found.extend(
        [
            EXAMPLES / "implementation" / "advisory.json",
            EXAMPLES / "implementation" / "battery-thermal.json",
            EXAMPLES / "implementation" / "invalid" / "result-file-thresholds.json",
            EXAMPLES / "implementation" / "invalid" / "result-major-1.json",
        ]
    )
    return found


def _ajv_accepts(path) -> bool:
    completed = subprocess.run(
        ["node", str(ROOT / "tools" / "ajv" / "validate.mjs"), str(path)],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    if completed.returncode not in (0, 1):
        raise AssertionError(completed.stderr or completed.stdout)
    return completed.returncode == 0


def _with_raw_trials(raw_trials: str) -> str:
    """A recorded result whose trials array is the given JSON, not a Python number."""
    document = _recorded()
    del document["advisory"]["trials"]
    document["advisory"]["TRIALS_PLACEHOLDER"] = 0
    text = json.dumps(document)
    return text.replace('"TRIALS_PLACEHOLDER": 0', f'"trials": {raw_trials}', 1)


def _one_raw_index(raw_index: str) -> str:
    return _with_raw_trials('[{"index": ' + raw_index + ', "observation_sha256": "' + _SHA + '"}]')


def _python_accepts_raw(raw: str) -> bool:
    document = json.loads(raw)
    return schema_errors(_schema_for(document), document) == []


def _ajv_accepts_raw(raw: str) -> bool:
    path = ROOT / "artifacts" / "ajv-parity.json"
    path.parent.mkdir(exist_ok=True)
    path.write_text(raw, encoding="utf-8")
    return _ajv_accepts(path)


def _python_and_ajv_agree_raw(raw: str, label: str) -> None:
    assert _python_accepts_raw(raw) == _ajv_accepts_raw(raw), label


def test_trial_index_is_at_most_2_to_the_53_minus_1() -> None:
    for raw in ("1", "9007199254740991"):
        text = _one_raw_index(raw)
        assert _python_accepts_raw(text) and _ajv_accepts_raw(text), raw
    for raw in ("9007199254740992", "1e300", "1e400"):
        text = _one_raw_index(raw)
        assert not _python_accepts_raw(text) and not _ajv_accepts_raw(text), raw
    pair = _with_raw_trials(
        '[{"index": 9007199254740992, "observation_sha256": "'
        + _SHA
        + '"}, {"index": 9007199254740993, "observation_sha256": "'
        + _SHA
        + '"}]'
    )
    assert not _python_accepts_raw(pair) and not _ajv_accepts_raw(pair)


def _python_and_ajv_agree(document: dict, label: str) -> None:
    python_accepts = schema_errors(_schema_for(document), document) == []
    path = ROOT / "artifacts" / "ajv-parity.json"
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(document), encoding="utf-8")
    assert python_accepts == _ajv_accepts(path), label


def test_python_and_ajv_agree_on_advisory_fixtures() -> None:
    for path in _advisory_fixtures():
        _python_and_ajv_agree(load_json(path), str(path))
    _python_and_ajv_agree(_summary("\u180e"), "U+180E")
    _python_and_ajv_agree(_summary("ab\ud800c"), "lone high surrogate")
    _python_and_ajv_agree(_summary("ab\udc00c"), "lone low surrogate")
    _python_and_ajv_agree(_summary("😀" * 400), "400 astral emoji")
    _python_and_ajv_agree(_summary("\ufeff"), "U+FEFF only")
    for label, text in (
        ("woman technologist", "👩‍💻"),
        ("rainbow flag", "🏳️‍🌈"),
        ("Persian", "می‌خواهم"),
        ("CJK", "漢字のテスト"),
        ("Arabic", "مرحبا"),
        ("Hebrew", "שלום"),
        ("combining mark", "e\u0301"),
        ("ZWJ only", "\u200d"),
        ("ZWNJ only", "\u200c"),
        ("ZWJ and spaces", " \u200d "),
    ):
        _python_and_ajv_agree(_summary(text), label)
    line_break = _recorded()
    line_break["advisory"]["details"] = "line\nbreak"
    assert _errors(line_break)
    _python_and_ajv_agree(line_break, "line break in details")
    single_line = _recorded()
    single_line["advisory"]["details"] = "The observation is on one line."
    assert _errors(single_line) == []
    _python_and_ajv_agree(single_line, "single-line details")
    for label, raw in (
        ("index 1", _one_raw_index("1")),
        ("index 2^53-1", _one_raw_index("9007199254740991")),
        ("index 2^53", _one_raw_index("9007199254740992")),
        ("index 1e300", _one_raw_index("1e300")),
        ("index 1e400", _one_raw_index("1e400")),
        (
            "index pair above 2^53",
            _with_raw_trials(
                '[{"index": 9007199254740992, "observation_sha256": "'
                + _SHA
                + '"}, {"index": 9007199254740993, "observation_sha256": "'
                + _SHA
                + '"}]'
            ),
        ),
    ):
        _python_and_ajv_agree_raw(raw, label)


_REPORTER_MARKUP = re.compile(r"[<>\x00-\x1f\x7f-\x9f\u2028\u2029]")


def _reporter_accepts(text: str) -> bool:
    """The Reporter's presentation check: no markup or controls, and not blank."""
    return _REPORTER_MARKUP.search(text) is None and bool(text.strip())


def _advisory_strings_under_test() -> list[str]:
    """Strings from the accept tests, the fixtures, and the newline probe."""
    texts = [
        "👩‍💻",
        "🏳️‍🌈",
        "می‌خواهم",
        "漢字のテスト",
        "مرحبا",
        "שלום",
        "e\u0301",
        "a\u200db",
        "a\u200cb",
        "The observation is on one line.",
        "abc",
        "a" * 400,
        "b" * 2000,
        "😀" * 400,
        "line\nbreak",
    ]
    for path in _advisory_fixtures():
        advisory = load_json(path).get("advisory")
        if not isinstance(advisory, dict):
            continue
        for field in ("summary", "details"):
            value = advisory.get(field)
            if isinstance(value, str):
                texts.append(value)
    return texts


def test_text_the_schema_accepts_also_passes_the_reporter() -> None:
    for text in _advisory_strings_under_test():
        summary = _summary(text)
        details = _recorded()
        details["advisory"]["details"] = text
        if _errors(summary) == [] or _errors(details) == []:
            assert _reporter_accepts(text), repr(text)


def _schema_for(document: dict) -> dict:
    if str(document.get("format", "")).startswith("livingproof-evaluator-implementation/"):
        return load_json(SCHEMA_ROOT / "implementation.schema.json")
    return result_schema()
