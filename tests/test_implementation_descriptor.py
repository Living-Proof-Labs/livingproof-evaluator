# SPDX-License-Identifier: Apache-2.0
"""Implementation descriptor: the file an evaluator implementation ships (issue 74).

The descriptor has no evaluator kind (#105): the placeholders it writes decide the rules.


The format name is defined once, as properties.format.const. These tests read that
const and do not spell it themselves.
"""

from __future__ import annotations

import copy
import re

import pytest

from support import EXAMPLES, ROOT, SCHEMA_ROOT, load_json, schema_errors

SCHEMA = SCHEMA_ROOT / "implementation.schema.json"
VALID = EXAMPLES / "implementation" / "run-integrity.json"
INVALID = EXAMPLES / "implementation" / "invalid"
GUIDE = ROOT / "docs" / "implementation-descriptor.md"

INVALID_PATHS = {
    "unknown-placeholder.json": "arguments/2",
    "result-dir-with-result.json": ["arguments", "arguments/1"],
    "result-dir-media-with-result.json": "media/arguments/2",
    "result-dir-with-result-in-then.json": "arguments/1",
    "kind-field.json": "<root>",
    "format-1.json": "format",
    "extra-field.json": "<root>",
    "missing-exit-0.json": "exit_codes",
    "absolute-package-source.json": "package/name",
    "url-package-source.json": "package/name",
    "nested-extra-field.json": "package",
    "result-major-1.json": "result",
    "result-file-media-run.json": "media",
    "result-file-thresholds.json": "arguments/1",
    "no-result-placeholder.json": "arguments",
    "both-result-placeholders.json": ["arguments", "arguments/2"],
}

MEDIA_RUN = (
    "A consumer runs the media run only when it has both a media directory and a world document; "
    "otherwise it runs no media process and writes no media result."
)

SCENARIO = EXAMPLES / "implementation" / "scenario.json"
ONE_GRADER = (
    "At most one evaluator in a run may grade the robot. "
    "A descriptor is one evaluator, so the descriptor cannot state that rule. "
    "A consumer that loads a list of descriptors MUST refuse a list with two "
    "`grading` values of `robot`."
)


def schema() -> dict:
    return load_json(SCHEMA)


def format_const() -> str:
    return schema()["properties"]["format"]["const"]


def paths(document: dict) -> list[str]:
    return [error.split(": ", 1)[0] for error in schema_errors(schema(), document)]


def test_the_run_integrity_descriptor_validates() -> None:
    document = load_json(VALID)
    assert schema_errors(schema(), document) == []
    assert document["id"] == "livingproof-run-integrity"
    assert "kind" not in document
    assert document["grading"] == "none"
    assert document["package"] == {"name": "livingproof-evaluator-run"}
    assert document["runtime"] == {"python": "3.12"}
    assert document["entrypoint"] == {"module": "livingproof_evaluator_run"}
    assert document["arguments"] == [
        "{evidence_manifest}",
        {"if": "media_dir", "then": ["--media", "{media_dir}"]},
        "--out",
        "{result}",
    ]
    assert document["exit_codes"] == {"0": "result", "2": "refused"}
    assert document["result"] == "livingproof-evaluator-result/2.0.0"


@pytest.mark.parametrize("name", sorted(INVALID_PATHS))
def test_each_invalid_example_fails_at_its_path(name: str) -> None:
    expected = INVALID_PATHS[name]
    assert paths(load_json(INVALID / name)) == (
        [expected] if isinstance(expected, str) else expected
    )


def test_examples_and_the_guide_use_the_format_const() -> None:
    name = format_const()
    assert isinstance(name, str) and name
    assert SCHEMA.read_text().count(name) == 1
    guide = GUIDE.read_text()
    assert name in guide
    readme = (ROOT / "README.md").read_text()
    assert name in readme
    found = sorted(VALID.parent.rglob("*.json"))
    assert [path.relative_to(VALID.parent).as_posix() for path in found] == [
        "advisory.json",
        "battery-thermal.json",
        "consumer/two-robot-graders.json",
        "invalid/absolute-package-source.json",
        "invalid/both-result-placeholders.json",
        "invalid/extra-field.json",
        "invalid/format-1.json",
        "invalid/kind-field.json",
        "invalid/missing-exit-0.json",
        "invalid/nested-extra-field.json",
        "invalid/no-result-placeholder.json",
        "invalid/result-dir-media-with-result.json",
        "invalid/result-dir-with-result-in-then.json",
        "invalid/result-dir-with-result.json",
        "invalid/result-file-media-run.json",
        "invalid/result-file-thresholds.json",
        "invalid/result-major-1.json",
        "invalid/unknown-placeholder.json",
        "invalid/url-package-source.json",
        "run-integrity.json",
        "scenario.json",
    ]
    for path in found:
        relative = path.relative_to(VALID.parent).as_posix()
        if relative == "consumer/two-robot-graders.json":
            pair = load_json(path)
            assert [item["format"] for item in pair] == [name, name]
            continue
        if relative == "invalid/format-1.json":
            assert load_json(path)["format"] == "livingproof-evaluator-implementation/1"
            continue
        assert load_json(path)["format"] == name
        assert path.name not in {"request.json", "result.json"}


def test_the_guide_and_schema_state_the_closed_rules() -> None:
    guide = GUIDE.read_text()
    raw = SCHEMA.read_text()
    for text in (guide, raw):
        assert "The format is /2." in text
        assert "Any exit code not listed in exit_codes is a failure with no result." in text
        assert "Fixed at 3.12 for now and will widen later." in text
        assert "at the same commit" in text
    assert "evaluator-descriptor.md" in guide
    assert (
        "Implementation descriptor: docs/implementation-descriptor.md"
        in (ROOT / "tools/manual/mkdocs.yml").read_text()
    )


def test_the_schema_identity_and_closed_objects() -> None:
    document = schema()
    assert document["$schema"] == "https://json-schema.org/draft/2020-12/schema"
    assert document["$id"] == (
        "https://github.com/Living-Proof-Labs/livingproof-evaluator/"
        "schema/implementation.schema.json"
    )
    assert document["title"] == "Evaluator implementation descriptor"
    assert document["required"] == [
        "format",
        "id",
        "grading",
        "package",
        "runtime",
        "entrypoint",
        "arguments",
        "exit_codes",
        "result",
    ]
    assert document["properties"]["id"]["$ref"] == "defs.schema.json#/$defs/slug"
    name = document["properties"]["package"]["properties"]["name"]
    assert name["pattern"] == r"^[A-Za-z0-9](?:[A-Za-z0-9._-]*[A-Za-z0-9])?(?!\n)$"
    arguments = document["properties"]["arguments"]
    assert arguments["minItems"] == 1
    assert [clause["contains"]["pattern"] for clause in arguments["allOf"]] == [
        r"\{evidence_manifest\}",
    ]
    assert document["$defs"]["argument"]["pattern"] == (
        r"^(?:[^{}\u0000]|\{(?:evidence_manifest|media_dir|result|result_dir|thresholds)\})*(?!\n)$"
    )
    assert document["$defs"]["argument_without_media_dir"]["pattern"] == (
        r"^(?:[^{}\u0000]|\{(?:evidence_manifest|result|result_dir|thresholds)\})*(?!\n)$"
    )
    assert document["$defs"]["media_argument"]["pattern"] == (
        r"^(?:[^{}\u0000]|\{(?:evidence_manifest|media_dir|result_dir|world|identity)\})*(?!\n)$"
    )
    exit_codes = document["properties"]["exit_codes"]
    assert exit_codes["required"] == ["0"]
    assert exit_codes["properties"]["0"]["const"] == "result"
    found: list[tuple[str, object]] = []

    def walk(value: object, where: str) -> None:
        if isinstance(value, dict):
            if value.get("type") == "object":
                found.append((where, value.get("additionalProperties")))
            for key, child in value.items():
                walk(child, f"{where}/{key}")
        elif isinstance(value, list):
            for index, child in enumerate(value):
                walk(child, f"{where}/{index}")

    walk(document, "<schema>")
    assert found
    assert all(flag is False for _, flag in found), found


def _drop_root_additional_properties(document: dict) -> dict:
    copied = copy.deepcopy(document)
    del copied["additionalProperties"]
    return copied


def _drop_package_additional_properties(document: dict) -> dict:
    copied = copy.deepcopy(document)
    del copied["properties"]["package"]["additionalProperties"]
    return copied


def _widen_argument_pattern(document: dict) -> dict:
    copied = copy.deepcopy(document)
    for name in ("argument", "argument_without_media_dir"):
        copied["$defs"][name]["pattern"] = ".*"
    return copied


def _drop_required_exit_zero(document: dict) -> dict:
    copied = copy.deepcopy(document)
    copied["properties"]["exit_codes"]["required"].remove("0")
    return copied


def _by_placeholder(document: dict) -> dict:
    """The rule that picks its checks by the placeholder the arguments name."""
    (clause,) = [clause for clause in document["allOf"] if "else" in clause]
    return clause


def _drop_exactly_one_result_rule(document: dict) -> dict:
    copied = copy.deepcopy(document)
    copied["allOf"] = [clause for clause in copied["allOf"] if "oneOf" not in str(clause)]
    return copied


def _drop_else_ref(ref: str):
    """The schema with one rule taken out of the branch for an implementation that writes {result}."""

    def loosen(document: dict) -> dict:
        copied = copy.deepcopy(document)
        arguments = _by_placeholder(copied)["else"]["properties"]["arguments"]["allOf"]
        arguments[:] = [item for item in arguments if item.get("$ref") != ref]
        return copied

    return loosen


def _drop_media_ban(document: dict) -> dict:
    copied = copy.deepcopy(document)
    del _by_placeholder(copied)["else"]["properties"]["media"]
    return copied


def _drop_no_result(document: dict) -> dict:
    copied = copy.deepcopy(document)
    del _by_placeholder(copied)["then"]
    return copied


def _drop_both(document: dict) -> dict:
    return _drop_no_result(_drop_exactly_one_result_rule(document))


def _drop_package_name_pattern(document: dict) -> dict:
    copied = copy.deepcopy(document)
    del copied["properties"]["package"]["properties"]["name"]["pattern"]
    return copied


_PROBES = [
    ("extra-field.json", _drop_root_additional_properties),
    ("kind-field.json", _drop_root_additional_properties),
    ("nested-extra-field.json", _drop_package_additional_properties),
    ("unknown-placeholder.json", _widen_argument_pattern),
    ("missing-exit-0.json", _drop_required_exit_zero),
    ("result-dir-with-result.json", _drop_both),
    ("result-dir-with-result-in-then.json", _drop_no_result),
    (
        "result-dir-media-with-result.json",
        lambda document: _allow_token(document, "media_argument", "result"),
    ),
    ("absolute-package-source.json", _drop_package_name_pattern),
    ("result-file-media-run.json", _drop_media_ban),
    ("result-file-thresholds.json", _drop_else_ref("#/$defs/no_thresholds")),
    ("no-result-placeholder.json", _drop_exactly_one_result_rule),
    ("both-result-placeholders.json", _drop_both),
]


@pytest.mark.parametrize(("name", "loosen"), _PROBES, ids=[name for name, _ in _PROBES])
def test_loosening_the_schema_accepts_the_matching_invalid_example(name: str, loosen) -> None:
    instance = load_json(INVALID / name)
    assert schema_errors(schema(), instance)
    assert schema_errors(loosen(schema()), instance) == []


def test_a_forty_hex_commit_or_a_url_is_rejected_as_the_package_name() -> None:
    commit = "e8d825fcd5ea61d8a49cefcf4c41a321519e1893"
    assert len(commit) == 40
    url = "https://github.com/Living-Proof-Labs/livingproof-evaluator"
    for name in (commit, url):
        document = load_json(VALID)
        document["package"]["name"] = name
        assert paths(document) == ["package/name"]


def test_a_conditional_without_then_is_rejected() -> None:
    document = load_json(VALID)
    document["arguments"][1] = {"if": "media_dir"}
    assert paths(document) == ["arguments/1"]


def test_arguments_without_a_top_level_result_placeholder_are_rejected() -> None:
    missing = load_json(VALID)
    missing["arguments"] = [item for item in missing["arguments"] if item != "{result}"]
    nested = load_json(VALID)
    nested["arguments"] = [
        "{evidence_manifest}",
        {"if": "result", "then": ["{result}"]},
    ]
    for document in (missing, nested):
        assert "arguments" in paths(document)


def test_id_must_be_the_shared_slug() -> None:
    document = load_json(VALID)
    document["id"] = "Not a slug"
    assert paths(document) == ["id"]


def test_a_nested_conditional_is_rejected() -> None:
    document = load_json(VALID)
    document["arguments"][1]["then"].append({"if": "media_dir", "then": ["--more"]})
    assert paths(document) == ["arguments/1"]


def test_a_trailing_newline_is_rejected_in_names_and_exit_codes() -> None:
    named = load_json(VALID)
    named["package"]["name"] += "\n"
    assert paths(named) == ["package/name"]

    module = load_json(VALID)
    module["entrypoint"]["module"] += "\n"
    assert paths(module) == ["entrypoint/module"]

    codes = load_json(VALID)
    codes["exit_codes"]["2\n"] = codes["exit_codes"].pop("2")
    assert paths(codes) == ["exit_codes", "exit_codes"]


def _widen_exit_code_key_pattern(document: dict) -> dict:
    copied = copy.deepcopy(document)
    exit_codes = copied["properties"]["exit_codes"]
    pattern = exit_codes["propertyNames"]["pattern"]
    exit_codes["propertyNames"]["pattern"] = "^.*$"
    exit_codes["patternProperties"]["^.*$"] = exit_codes["patternProperties"].pop(pattern)
    return copied


def test_exit_code_keys_are_0_through_255() -> None:
    for code in ("1", "99", "199", "255"):
        document = load_json(VALID)
        document["exit_codes"][code] = "result"
        assert schema_errors(schema(), document) == [], code
    for code in ("256", "999", "1000", "02", "-1"):
        document = load_json(VALID)
        document["exit_codes"][code] = "refused"
        assert paths(document) == ["exit_codes", "exit_codes"], code
    # Replacing the key pattern with ^.*$ accepts a code the strict pattern refuses.
    out_of_range = load_json(VALID)
    out_of_range["exit_codes"]["256"] = "result"
    assert schema_errors(_widen_exit_code_key_pattern(schema()), out_of_range) == []


def _with_result(version: str) -> dict:
    document = load_json(VALID)
    document["result"] = f"livingproof-evaluator-result/{version}"
    return document


def _widen_result_pattern_to_unicode_digits(document: dict) -> dict:
    copied = copy.deepcopy(document)
    copied["properties"]["result"]["pattern"] = r"^livingproof-evaluator-result/2\.\d+\.\d+(?!\n)$"
    return copied


def _drop_result_newline_guard(document: dict) -> dict:
    copied = copy.deepcopy(document)
    pattern = copied["properties"]["result"]["pattern"]
    copied["properties"]["result"]["pattern"] = pattern.replace(r"(?!\n)", "")
    return copied


def test_result_accepts_2_minor_versions_and_refuses_another_major() -> None:
    for version in ("2.0.0", "2.2.0", "2.12.3"):
        assert schema_errors(schema(), _with_result(version)) == [], version
    for version in ("2.\u0662.0", "2.02.0", "2.2.0\n"):
        assert paths(_with_result(version)) == ["result"], version
    for version in ("1.4.0", "3.0.0"):
        assert paths(_with_result(version)) == ["result"], version
    assert paths(load_json(INVALID / "result-major-1.json")) == ["result"]
    widened = _widen_result_pattern_to_unicode_digits(schema())
    assert schema_errors(widened, _with_result("2.\u0662.0")) == []
    assert schema_errors(widened, _with_result("2.02.0")) == []
    assert schema_errors(_drop_result_newline_guard(schema()), _with_result("2.2.0\n")) == []


def _allow_nul_in_arguments(document: dict) -> dict:
    copied = copy.deepcopy(document)
    for definition in copied["$defs"].values():
        pattern = definition.get("pattern")
        if isinstance(pattern, str) and r"\u0000" in pattern:
            definition["pattern"] = pattern.replace(r"\u0000", "")
    return copied


def test_an_argument_with_nul_is_refused() -> None:
    document = load_json(VALID)
    document["arguments"][1]["then"][0] = "--media\u0000"
    assert paths(document) == ["arguments/1"]
    assert schema_errors(_allow_nul_in_arguments(schema()), document) == []


def test_a_newline_in_an_argument_is_allowed() -> None:
    embedded = load_json(VALID)
    embedded["arguments"][1]["then"][0] = "--media\ndir"
    trailing = load_json(VALID)
    trailing["arguments"][2] = "--out\n"
    assert schema_errors(schema(), embedded) == []
    assert schema_errors(schema(), trailing) == []


def _allow_media_dir_anywhere(document: dict) -> dict:
    copied = copy.deepcopy(document)
    media = {"$ref": "#/$defs/argument"}
    copied["properties"]["arguments"]["items"]["oneOf"][0] = media
    for branch in copied["$defs"]["conditional"]["allOf"]:
        branch["then"]["properties"]["then"]["items"] = dict(media)
    return copied


def test_media_dir_appears_only_in_its_conditional() -> None:
    assert schema_errors(schema(), load_json(VALID)) == []
    top_level = load_json(VALID)
    top_level["arguments"][2] = "{media_dir}"
    assert paths(top_level) == ["arguments/2"]
    wrong_if = load_json(VALID)
    wrong_if["arguments"][1] = {"if": "result", "then": ["{media_dir}"]}
    assert paths(wrong_if) == ["arguments/1"]
    loosened = _allow_media_dir_anywhere(schema())
    assert schema_errors(loosened, top_level) == []
    assert schema_errors(loosened, wrong_if) == []


def test_grading_is_none_or_robot_whichever_placeholder_the_arguments_name() -> None:
    by_file = load_json(VALID)
    by_directory = load_json(SCENARIO)
    for base in (by_file, by_directory):
        for grading in ("none", "robot"):
            document = copy.deepcopy(base)
            document["grading"] = grading
            assert schema_errors(schema(), document) == [], grading
        other = copy.deepcopy(base)
        other["grading"] = "other"
        assert paths(other) == ["grading"]
    widened = schema()
    del widened["properties"]["grading"]["enum"]
    other = copy.deepcopy(by_file)
    other["grading"] = "other"
    assert schema_errors(widened, other) == []


def test_a_descriptor_with_a_kind_field_is_refused() -> None:
    for base in (load_json(VALID), load_json(SCENARIO), load_json(VALID.parent / "advisory.json")):
        for kind in ("scenario", "integrity", "advisory"):
            document = copy.deepcopy(base)
            document["kind"] = kind
            assert paths(document) == ["<root>"], kind
    assert "kind" not in schema()["properties"]
    assert "kind" not in schema()["required"]


def test_the_format_is_the_new_major() -> None:
    document = load_json(VALID)
    assert document["format"] == format_const() == "livingproof-evaluator-implementation/2"
    old = copy.deepcopy(document)
    old["format"] = "livingproof-evaluator-implementation/1"
    assert paths(old) == ["format"]


def test_the_guide_says_to_refuse_duplicate_object_keys() -> None:
    fields = GUIDE.read_text().split("## Fields", 1)[1].split("\n## ", 1)[0]
    assert "A consumer MUST refuse a document with duplicate JSON object keys." in fields


def test_the_scenario_descriptor_matches_the_two_package_commands() -> None:
    document = load_json(SCENARIO)
    assert schema_errors(schema(), document) == []
    assert "kind" not in document
    assert document["id"] == "livingproof-scenario"
    assert document["grading"] == "robot"
    assert document["package"] == {"name": "livingproof-evaluator-scenario"}
    assert document["entrypoint"] == {"module": "livingproof_evaluator_scenario"}
    assert document["arguments"] == [
        "{evidence_manifest}",
        "--thresholds",
        "{thresholds}",
        "--out",
        "{result_dir}",
        {"if": "specs_root", "then": ["--specs-root", "{specs_root}"]},
        {"if": "worlds_root", "then": ["--worlds-root", "{worlds_root}"]},
    ]
    assert document["media"] == {
        "module": "livingproof_evaluator_scenario.media",
        "arguments": [
            "{evidence_manifest}",
            "{media_dir}",
            "{result_dir}",
            {"if": "specs_root", "then": ["--specs-root", "{specs_root}"]},
            {"if": "worlds_root", "then": ["--worlds-root", "{worlds_root}"]},
            "--identity",
            "{identity}",
        ],
    }
    assert document["exit_codes"] == {"0": "result", "1": "refused"}
    assert "2" not in document["exit_codes"]
    assert document["result"] == "livingproof-evaluator-result/2.0.0"


def test_the_second_result_file_descriptors_keep_the_media_dir_conditional() -> None:
    for name in ("advisory.json", "battery-thermal.json"):
        document = load_json(VALID.parent / name)
        assert schema_errors(schema(), document) == []
        assert "kind" not in document
        assert document["grading"] == "none"
        assert document["result"] == "livingproof-evaluator-result/2.0.0"
        assert document["arguments"][1] == {"if": "media_dir", "then": ["--media", "{media_dir}"]}
    moved = load_json(VALID.parent / "advisory.json")
    moved["arguments"][2] = "{media_dir}"
    assert paths(moved) == ["arguments/2"]


def test_the_result_placeholder_decides_the_rules_and_the_name_of_the_evaluator_does_not() -> None:
    by_file = load_json(VALID)
    by_directory = load_json(SCENARIO)
    # A result-file writer takes none of the directory-only inputs, and no media run.
    for extra in (
        "{thresholds}",
        {"if": "specs_root", "then": ["--specs-root", "{specs_root}"]},
        {"if": "worlds_root", "then": ["--worlds-root", "{worlds_root}"]},
    ):
        document = copy.deepcopy(by_file)
        document["arguments"].append(extra)
        assert paths(document), extra
    document = copy.deepcopy(by_file)
    document["media"] = copy.deepcopy(by_directory["media"])
    assert "media" in paths(document)
    # A result-directory writer takes them all, whatever it grades.
    for grading in ("none", "robot"):
        document = copy.deepcopy(by_directory)
        document["grading"] = grading
        assert schema_errors(schema(), document) == [], grading
    # Exactly one of the two result placeholders.
    both = copy.deepcopy(by_file)
    both["arguments"].append("{result_dir}")
    neither = copy.deepcopy(by_file)
    neither["arguments"] = [item for item in neither["arguments"] if item != "{result}"]
    for document in (both, neither):
        assert "arguments" in paths(document)


def _drop_media_contains(document: dict, token: str) -> dict:
    copied = copy.deepcopy(document)
    arguments = copied["properties"]["media"]["properties"]["arguments"]
    arguments["allOf"] = [
        clause for clause in arguments["allOf"] if token not in clause["contains"]["pattern"]
    ]
    return copied


def _allow_token(document: dict, definition: str, token: str) -> dict:
    copied = copy.deepcopy(document)
    pattern = copied["$defs"][definition]["pattern"]
    copied["$defs"][definition]["pattern"] = pattern.replace("\\{(?:", "\\{(?:" + token + "|", 1)
    return copied


def test_world_and_identity_stay_on_the_media_run() -> None:
    for token in ("world", "identity"):
        document = load_json(SCENARIO)
        index = len(document["arguments"])
        document["arguments"].append("{" + token + "}")
        assert paths(document) == [f"arguments/{index}"], token
        loosened = _allow_token(schema(), "argument_without_media_dir", token)
        assert schema_errors(loosened, document) == [], token


RESULT_FILE = "{result} is the path of one result file. It is not a directory."
RESULT_DIR = (
    "`{result_dir}` is a directory a run writes into. "
    "The per-trial result files in that directory are the results, "
    "and each one carries the declared result format. "
    "`thresholds.json` and any other file in the directory are not results."
)
THRESHOLDS_ROW = (
    "| `{thresholds}` | Path of the thresholds file a trial reads. "
    "Only an implementation that writes `{result_dir}` may use it, "
    "in a top-level trial argument or inside `then`. "
    "One that writes `{result}` rejects it. |"
)
WORLD_ROW = (
    "| `{world}` | Path of the world file the media run reads. "
    "It may appear only in `media.arguments`. |"
)
EXIT_1 = (
    "At scenario package v1.5.21, exit 1 is also an uncaught crash: "
    "a missing or non-JSON thresholds file, a missing manifest, or a missing media.json."
)
EXIT_1_FOLLOWUP = (
    "A distinct refusal exit code is follow-up work for "
    "[livingproof-evaluator-scenario#60]"
    "(https://github.com/Living-Proof-Labs/livingproof-evaluator-scenario/issues/60)."
)
EXIT_2 = (
    "Exit 2 is an argparse usage error, including a missing `--thresholds`. "
    "The example does not list exit 2, so it is a failure, not a refusal."
)


def _drop_ref_clause(ref: str):
    if ref == "#/$defs/no_result":
        return _drop_no_result
    return _drop_else_ref(ref)


def _drop_contains_clause(token: str):
    del token
    return _drop_exactly_one_result_rule


def test_the_media_run_needs_a_directory_and_a_world() -> None:
    scenario = GUIDE.read_text().split("## Scenario", 1)[1].split("\n## ", 1)[0]
    assert MEDIA_RUN in scenario
    assert MEDIA_RUN in schema()["properties"]["media"]["description"]


def test_thresholds_inside_then_are_rejected_for_a_result_file_writer() -> None:
    for name in ("run-integrity.json", "advisory.json"):
        document = load_json(VALID.parent / name)
        document["arguments"][1]["then"].append("{thresholds}")
        assert paths(document) == ["arguments/1"], name
        assert schema_errors(_drop_else_ref("#/$defs/no_thresholds")(schema()), document) == []
    scenario = load_json(SCENARIO)
    scenario["arguments"].append({"if": "result", "then": ["{thresholds}"]})
    assert schema_errors(schema(), scenario) == []


def test_result_stays_a_file_for_a_result_file_writer() -> None:
    guide = GUIDE.read_text()
    assert RESULT_FILE in guide
    assert RESULT_FILE in SCHEMA.read_text()
    assert "a path for the result file" in guide
    for name in ("run-integrity.json", "advisory.json", "battery-thermal.json"):
        document = load_json(VALID.parent / name)
        assert schema_errors(schema(), document) == [], name
        assert "{result}" in document["arguments"]
        assert "{result_dir}" not in str(document["arguments"])
    missing = load_json(VALID)
    missing["arguments"] = [item for item in missing["arguments"] if item != "{result}"]
    assert "arguments" in paths(missing)
    assert schema_errors(_drop_contains_clause("result")(schema()), missing) == []


def test_result_dir_goes_with_a_directory_writer_only() -> None:
    scenario = load_json(SCENARIO)
    assert schema_errors(schema(), scenario) == []
    assert "{result_dir}" in scenario["arguments"]
    assert "{result_dir}" in scenario["media"]["arguments"]
    assert RESULT_DIR in GUIDE.read_text().split("## Scenario", 1)[1]
    assert RESULT_DIR in schema()["properties"]["media"]["description"]
    for name in ("run-integrity.json", "advisory.json"):
        document = load_json(VALID.parent / name)
        document["arguments"].append("{result_dir}")
        assert "arguments" in paths(document), name
    omitted = load_json(SCENARIO)
    omitted["arguments"] = [item for item in omitted["arguments"] if item != "{result_dir}"]
    assert "arguments" in paths(omitted)
    loosened = [
        error.split(": ", 1)[0]
        for error in schema_errors(_drop_contains_clause("result_dir")(schema()), omitted)
    ]
    assert "arguments" not in loosened


def test_a_result_file_writer_needs_a_top_level_result_file() -> None:
    missing = load_json(VALID.parent / "advisory.json")
    missing["arguments"] = [item for item in missing["arguments"] if item != "{result}"]
    nested = load_json(VALID.parent / "advisory.json")
    nested["arguments"] = [item for item in nested["arguments"] if item != "{result}"]
    nested["arguments"].append({"if": "result", "then": ["{result}"]})
    for document in (missing, nested):
        assert paths(document) == ["arguments"]
    loosened = _drop_contains_clause("result")(schema())
    assert schema_errors(loosened, missing) == []
    assert schema_errors(loosened, nested) == []


@pytest.mark.parametrize("name", ["run-integrity.json", "advisory.json"])
@pytest.mark.parametrize("guard", ["evidence_manifest", "media_dir", "result"])
def test_result_dir_inside_then_is_rejected(name: str, guard: str) -> None:
    document = load_json(VALID.parent / name)
    document["arguments"].append({"if": guard, "then": ["{result_dir}"]})
    assert paths(document) == ["arguments/4"]
    loosened = schema()
    branches = loosened["$defs"]["no_result_dir"]["items"]["not"]["anyOf"]
    loosened["$defs"]["no_result_dir"]["items"]["not"]["anyOf"] = [
        item for item in branches if item.get("type") != "object"
    ]
    assert schema_errors(loosened, document) == []


def test_result_dir_counts_only_as_a_top_level_string() -> None:
    only_inside_then = load_json(SCENARIO)
    only_inside_then["arguments"] = [
        "{evidence_manifest}",
        {"if": "result", "then": ["{result_dir}"]},
    ]
    missing = load_json(SCENARIO)
    missing["arguments"] = [
        "{evidence_manifest}",
        {"if": "media_dir", "then": ["--kept"]},
    ]
    loosened = _drop_contains_clause("result_dir")(schema())
    for document in (only_inside_then, missing):
        assert "arguments" in paths(document)
        assert "arguments" not in [
            error.split(": ", 1)[0] for error in schema_errors(loosened, document)
        ]


def test_a_directory_writer_refuses_result() -> None:
    for name in (
        "result-dir-with-result.json",
        "result-dir-with-result-in-then.json",
        "result-dir-media-with-result.json",
    ):
        assert schema_errors(schema(), load_json(INVALID / name))


def test_both_not_results_sentences_stay() -> None:
    not_results = "`thresholds.json` and any other file in the directory are not results."
    assert GUIDE.read_text().count(not_results) == 2
    assert not_results in schema()["properties"]["media"]["description"]


def test_scenario_exit_2_is_a_failure() -> None:
    document = load_json(SCENARIO)
    assert document["exit_codes"] == {"0": "result", "1": "refused"}
    assert "2" not in document["exit_codes"]
    assert EXIT_2 in GUIDE.read_text()


def test_scenario_exit_1_covers_refusals_and_crashes() -> None:
    document = load_json(SCENARIO)
    assert document["exit_codes"]["1"] == "refused"
    guide = GUIDE.read_text()
    assert EXIT_1 in guide
    assert EXIT_1_FOLLOWUP in guide


def test_media_module_rejects_a_trailing_newline() -> None:
    document = load_json(SCENARIO)
    document["media"]["module"] += "\n"
    assert paths(document) == ["media/module"]
    loosened = schema()
    module = loosened["properties"]["media"]["properties"]["module"]
    module["pattern"] = module["pattern"].replace("(?!\\n)", "")
    assert schema_errors(loosened, document) == []


@pytest.mark.parametrize("module", ["../x", "-c"])
def test_media_module_pattern_is_enforced(module: str) -> None:
    document = load_json(SCENARIO)
    document["media"]["module"] = module
    assert paths(document) == ["media/module"]
    loosened = schema()
    del loosened["properties"]["media"]["properties"]["module"]["pattern"]
    assert schema_errors(loosened, document) == []


def test_media_arguments_are_required() -> None:
    document = load_json(SCENARIO)
    del document["media"]["arguments"]
    assert paths(document) == ["media"]
    loosened = schema()
    loosened["properties"]["media"]["required"].remove("arguments")
    assert schema_errors(loosened, document) == []


@pytest.mark.parametrize("media", ["python -m x", [1]])
def test_media_must_be_an_object(media: object) -> None:
    document = load_json(SCENARIO)
    document["media"] = media
    assert paths(document) == ["media"]
    loosened = schema()
    del loosened["properties"]["media"]["type"]
    assert schema_errors(loosened, document) == []


def _placeholder_names(pattern: str) -> list[str]:
    found = re.search(r"\\{\(\?:([^)]+)\)\\}", pattern)
    assert found is not None, pattern
    return found.group(1).split("|")


def _described_names(description: str) -> list[str]:
    sentence = description.split("The brace tokens it may contain are ", 1)[1].split(".", 1)[0]
    return re.findall(r"\{([A-Za-z0-9_]+)\}", sentence)


def test_argument_descriptions_name_their_tokens() -> None:
    for name in (
        "argument",
        "argument_without_media_dir",
        "media_argument",
        "specs_argument",
        "worlds_argument",
        "media_specs_argument",
        "media_worlds_argument",
    ):
        definition = schema()["$defs"][name]
        assert _described_names(definition["description"]) == _placeholder_names(
            definition["pattern"]
        ), name


def test_the_result_placeholder_row() -> None:
    guide = GUIDE.read_text()
    assert "An implementation that writes `{result_dir}` rejects it." in guide
    assert "name exactly one of `{result}` and `{result_dir}`" in guide
    assert (
        'When the arguments name `{result_dir}`, `result` is never present, so `if: "result"` never fires there.'
        in guide
    )


def test_the_thresholds_placeholder_row() -> None:
    assert THRESHOLDS_ROW in GUIDE.read_text()


def test_world_appears_only_in_media_arguments() -> None:
    assert WORLD_ROW in GUIDE.read_text()


def test_thresholds_stay_off_the_media_run() -> None:
    document = load_json(SCENARIO)
    index = len(document["media"]["arguments"])
    document["media"]["arguments"].append("{thresholds}")
    assert paths(document) == [f"media/arguments/{index}"]
    loosened = _allow_token(schema(), "media_argument", "thresholds")
    assert schema_errors(loosened, document) == []


def test_the_media_run_requires_its_three_placeholders() -> None:
    for token in ("evidence_manifest", "media_dir", "result_dir"):
        document = load_json(SCENARIO)
        document["media"]["arguments"] = [
            item for item in document["media"]["arguments"] if "{" + token + "}" not in item
        ]
        assert "media/arguments" in paths(document), token
        assert schema_errors(_drop_media_contains(schema(), token), document) == [], token


def test_a_media_run_names_its_module() -> None:
    document = load_json(SCENARIO)
    del document["media"]["module"]
    assert paths(document) == ["media"]
    loosened = schema()
    loosened["properties"]["media"]["required"].remove("module")
    assert schema_errors(loosened, document) == []


def test_media_arguments_are_strings_or_catalog_conditionals() -> None:
    document = load_json(SCENARIO)
    index = len(document["media"]["arguments"])
    document["media"]["arguments"].append({"if": "media_dir", "then": ["{media_dir}"]})
    assert paths(document) == [f"media/arguments/{index}"]
    loosened = schema()
    loosened["properties"]["media"]["properties"]["arguments"]["items"] = {}
    assert schema_errors(loosened, document) == []


def test_two_robot_graders_are_each_valid_and_left_to_the_consumer() -> None:
    pair = load_json(VALID.parent / "consumer" / "two-robot-graders.json")
    assert [item["grading"] for item in pair] == ["robot", "robot"]
    assert [item["id"] for item in pair] == ["livingproof-scenario", "other-scenario"]
    for item in pair:
        assert schema_errors(schema(), item) == []
    assert schema_errors(schema(), pair)
    guide = GUIDE.read_text()
    raw = SCHEMA.read_text()
    for text in (guide, raw):
        assert ONE_GRADER in text
    section = guide.split("## One grading evaluator", 1)[1]
    assert "The schema validates one descriptor and does not see the run's list" in section
    assert "examples/implementation/consumer/two-robot-graders.json" in section


# --- livingproof-evaluator#84: optional {specs_root} and {worlds_root} --------------------------

SPECS_ROW = (
    "| `{specs_root}` | Path of a robot-capability-specs checkout, the directory that holds `specs/`. "
    "Optional, so it appears only inside a conditional whose `if` is `specs_root`. "
    "Only an implementation that writes `{result_dir}` may use it, "
    "in the trial run or in `media.arguments`. "
    "The scenario package reads `specs/scenarios/<id>/parameters.json` from it, "
    "for the scenario the manifest's lock names. |"
)
WORLDS_ROW = (
    "| `{worlds_root}` | Path of a livingproof-worlds checkout, the directory that holds `worlds/`. "
    "Optional, so it appears only inside a conditional whose `if` is `worlds_root`. "
    "Only an implementation that writes `{result_dir}` may use it, "
    "in the trial run or in `media.arguments`. "
    "The scenario package reads `worlds/<id>/<version>/world.json` from it "
    "and checks that file's sha256 against the lock's. |"
)
CATALOG_NOTE = (
    "A consumer that has the catalog checkouts supplies `{specs_root}` and `{worlds_root}`. "
    "A consumer without them leaves them out, and the conditionals that name them drop."
)
WORLD_DOCUMENT = (
    "A world document is the `{world}` file or, when `media.arguments` names `{worlds_root}`, "
    "the world the manifest's lock names inside that worlds root."
)
# A scenario-style descriptor with the walk-hallway trial only and no catalog roots.
HALLWAY_DESCRIPTOR = {
    "format": "livingproof-evaluator-implementation/2",
    "id": "livingproof-scenario",
    "grading": "robot",
    "package": {"name": "livingproof-evaluator-scenario"},
    "runtime": {"python": "3.12"},
    "entrypoint": {"module": "livingproof_evaluator_scenario"},
    "arguments": [
        "{evidence_manifest}",
        "--thresholds",
        "{thresholds}",
        "--out",
        "{result_dir}",
    ],
    "media": {
        "module": "livingproof_evaluator_scenario.media",
        "arguments": [
            "{evidence_manifest}",
            "{media_dir}",
            "{result_dir}",
            "--world",
            "{world}",
            "--identity",
            "{identity}",
        ],
    },
    "exit_codes": {"0": "result", "1": "refused"},
    "result": "livingproof-evaluator-result/2.0.0",
}
SPECS_IF = {"if": "specs_root", "then": ["--specs-root", "{specs_root}"]}
WORLDS_IF = {"if": "worlds_root", "then": ["--worlds-root", "{worlds_root}"]}


def _is_root_conditional(item: object) -> bool:
    return isinstance(item, dict) and item.get("if") in ("specs_root", "worlds_root")


def test_a_descriptor_that_leaves_the_catalog_roots_out_validates_unchanged() -> None:
    assert schema_errors(schema(), HALLWAY_DESCRIPTOR) == []
    document = load_json(SCENARIO)
    document["arguments"] = [i for i in document["arguments"] if not _is_root_conditional(i)]
    document["media"]["arguments"] = [
        i for i in document["media"]["arguments"] if not _is_root_conditional(i)
    ]
    assert len(document["arguments"]) == 5
    assert schema_errors(schema(), document) == []
    for name in ("run-integrity.json", "advisory.json", "battery-thermal.json"):
        assert schema_errors(schema(), load_json(VALID.parent / name)) == [], name


def test_the_catalog_roots_are_optional_conditionals_in_both_runs() -> None:
    document = load_json(SCENARIO)
    assert schema_errors(schema(), document) == []
    assert SPECS_IF in document["arguments"] and WORLDS_IF in document["arguments"]
    assert SPECS_IF in document["media"]["arguments"]
    assert WORLDS_IF in document["media"]["arguments"]
    for text in ("{specs_root}", "{worlds_root}"):
        top_level = [i for i in document["arguments"] if isinstance(i, str) and text in i]
        assert top_level == [], text
    only_one = load_json(SCENARIO)
    only_one["arguments"].remove(WORLDS_IF)
    only_one["media"]["arguments"].remove(SPECS_IF)
    assert schema_errors(schema(), only_one) == []
    assert schema()["$defs"]["conditional"]["properties"]["if"]["enum"] == [
        "evidence_manifest",
        "media_dir",
        "result",
        "specs_root",
        "worlds_root",
    ]


@pytest.mark.parametrize("token", ["specs_root", "worlds_root"])
def test_a_catalog_root_is_never_a_top_level_argument(token: str) -> None:
    document = load_json(SCENARIO)
    index = len(document["arguments"])
    document["arguments"].append("{" + token + "}")
    assert paths(document) == [f"arguments/{index}"]
    loosened = _allow_token(schema(), "argument_without_media_dir", token)
    assert schema_errors(loosened, document) == []


@pytest.mark.parametrize(
    ("guard", "then", "loosen"),
    [
        ("worlds_root", ["{specs_root}"], ("worlds_argument", "specs_root")),
        ("specs_root", ["{worlds_root}"], ("specs_argument", "worlds_root")),
        ("specs_root", ["{specs_root}", "{worlds_root}"], ("specs_argument", "worlds_root")),
        ("media_dir", ["{specs_root}"], ("argument", "specs_root")),
        ("media_dir", ["{worlds_root}"], ("argument", "worlds_root")),
        ("result", ["{specs_root}"], ("argument_without_media_dir", "specs_root")),
        ("evidence_manifest", ["{worlds_root}"], ("argument_without_media_dir", "worlds_root")),
    ],
)
def test_a_catalog_root_appears_only_in_the_conditional_that_names_it(
    guard: str, then: list[str], loosen: tuple[str, str]
) -> None:
    document = load_json(SCENARIO)
    index = len(document["arguments"])
    document["arguments"].append({"if": guard, "then": then})
    assert paths(document) == [f"arguments/{index}"]
    assert schema_errors(_allow_token(schema(), *loosen), document) == []


def test_a_catalog_conditional_with_no_then_or_a_nested_conditional_is_rejected() -> None:
    for broken in (
        {"if": "specs_root"},
        {"if": "specs_root", "then": []},
        {"if": "worlds_root", "then": [SPECS_IF]},
    ):
        document = load_json(SCENARIO)
        index = len(document["arguments"])
        document["arguments"].append(broken)
        assert paths(document) == [f"arguments/{index}"], broken


@pytest.mark.parametrize("name", ["run-integrity.json", "advisory.json"])
@pytest.mark.parametrize("conditional", [SPECS_IF, WORLDS_IF])
def test_a_result_file_writer_rejects_the_catalog_roots(name: str, conditional: dict) -> None:
    document = load_json(VALID.parent / name)
    index = len(document["arguments"])
    document["arguments"].append(conditional)
    assert paths(document) == [f"arguments/{index}"]
    loosened = _drop_ref_clause("#/$defs/no_catalog_roots")(schema())
    assert schema_errors(loosened, document) == []
    bare = load_json(VALID.parent / name)
    bare["arguments"].append({"if": conditional["if"], "then": ["--kept"]})
    assert paths(bare) == [f"arguments/{index}"]
    assert schema_errors(loosened, bare) == []
    flat = load_json(VALID.parent / name)
    flat["arguments"].append("{" + conditional["if"] + "}")
    assert paths(flat) == [f"arguments/{index}"]


@pytest.mark.parametrize("token", ["specs_root", "worlds_root"])
def test_a_catalog_root_is_never_a_flat_media_argument(token: str) -> None:
    document = load_json(SCENARIO)
    index = len(document["media"]["arguments"])
    document["media"]["arguments"].append("{" + token + "}")
    assert paths(document) == [f"media/arguments/{index}"]
    assert schema_errors(_allow_token(schema(), "media_argument", token), document) == []


@pytest.mark.parametrize(
    ("guard", "then", "loosen"),
    [
        ("worlds_root", ["{specs_root}"], ("media_worlds_argument", "specs_root")),
        ("specs_root", ["{worlds_root}"], ("media_specs_argument", "worlds_root")),
        ("media_dir", ["{media_dir}"], None),
        ("result", ["{result_dir}"], None),
        ("evidence_manifest", ["{evidence_manifest}"], None),
    ],
)
def test_a_media_conditional_names_only_a_catalog_root(
    guard: str, then: list[str], loosen: tuple[str, str] | None
) -> None:
    document = load_json(SCENARIO)
    index = len(document["media"]["arguments"])
    document["media"]["arguments"].append({"if": guard, "then": then})
    assert paths(document) == [f"media/arguments/{index}"]
    if loosen is not None:
        assert schema_errors(_allow_token(schema(), *loosen), document) == []
    widened = schema()
    media_if = widened["$defs"]["media_conditional"]["properties"]["if"]
    media_if["enum"] = [*media_if["enum"], guard]
    del widened["$defs"]["media_conditional"]["allOf"]
    if loosen is None:
        assert schema_errors(widened, document) == []


def test_a_media_conditional_cannot_replace_the_required_media_placeholders() -> None:
    document = load_json(SCENARIO)
    document["media"]["arguments"] = [
        "{evidence_manifest}",
        "{media_dir}",
        {"if": "specs_root", "then": ["{result_dir}", "{specs_root}"]},
    ]
    assert "media/arguments" in paths(document)
    assert schema_errors(_drop_media_contains(schema(), "result_dir"), document) == []


def test_the_guide_documents_the_catalog_roots() -> None:
    guide = GUIDE.read_text()
    assert SPECS_ROW in guide
    assert WORLDS_ROW in guide
    scenario = guide.split("## Scenario", 1)[1].split("\n## ", 1)[0]
    assert CATALOG_NOTE in scenario
    assert WORLD_DOCUMENT in scenario
    assert MEDIA_RUN in scenario
    assert "This descriptor covers the walk-hallway trial only." not in guide
    assert "stay on capability-verifier's wrappers" not in guide
    assert "are follow-up work" not in scenario
    assert "walk-corner" in scenario
    placeholders = guide.split("## Placeholders", 1)[1].split("\n## ", 1)[0]
    assert (
        "A top-level argument string may not contain `{media_dir}`, `{world}`, `{identity}`, "
        "`{specs_root}`, or `{worlds_root}`."
    ) in placeholders
    assert "livingproof-evaluator-scenario/issues/75" in scenario


def test_the_schema_descriptions_name_the_catalog_roots() -> None:
    arguments = schema()["properties"]["arguments"]["description"]
    media = schema()["properties"]["media"]["description"]
    conditional = schema()["$defs"]["conditional"]["description"]
    for text in (arguments, media, conditional):
        assert "{specs_root}" in text and "{worlds_root}" in text
    assert WORLD_DOCUMENT in media
    assert MEDIA_RUN in media


def test_the_scenario_example_command_lines_are_in_the_guide() -> None:
    guide = GUIDE.read_text()
    assert (
        "python -m livingproof_evaluator_scenario {evidence_manifest} --thresholds {thresholds} "
        "--out {result_dir} [--specs-root {specs_root}] [--worlds-root {worlds_root}]"
    ) in guide
    assert (
        "python -m livingproof_evaluator_scenario.media {evidence_manifest} {media_dir} "
        "{result_dir} [--specs-root {specs_root}] [--worlds-root {worlds_root}] "
        "--identity {identity}"
    ) in guide
