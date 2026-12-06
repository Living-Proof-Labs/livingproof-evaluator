# Advisory

An advisory result reports an observation. It never grades the robot. It never changes Scenario, Run Integrity, or the evidence.

The `advisory` object is one of the three result payloads. A result carries at most one payload, and the one that is present decides what the result contains. The `advisory` object cannot appear beside `scenario` or `integrity`, and those payloads cannot appear beside it. The result's `evaluator` object has no kind field.

Title, purpose, and version come from the existing [descriptor](evaluator-descriptor.md). A result with an `advisory` payload requires the descriptor. Its `tier` is whatever the evaluator declares, for any evaluator. A finding counts toward the run verdict only when its tier is `verdict`, so an advisory result can declare a problem in the same way as any other result. The descriptor's own `kind` is a display label. It does not select the payload.

## What the payload may contain

| Field | Required | Meaning |
| --- | --- | --- |
| `summary` | yes | Plain text, 1 to 400 characters. |
| `details` | yes | Plain text, 1 to 2000 characters. |
| `details_file` | no | A relative `.json` or `.txt` path and the sha256 of that file. The path is at most 256 characters. It has no scheme, no `..` traversal, and no query or fragment. |
| `trials` | no | The observations this result read. When present, at least one entry. Each entry has `index` and `observation_sha256`. The entries are unique, and each `index` appears once. An index is at most 9007199254740991 (2^53-1). |

JSON Schema cannot require unique `index` values when the hashes differ, so the schema alone accepts a repeated index. `tools/validate_contract.py` refuses it, and a consumer MUST also refuse it: a loader that validates only against the schema has to add this check.

Plain text rejects `<`, `>`, and control characters, including newlines, DEL and the C1 controls. It also rejects U+180E, U+FEFF, lone surrogates U+D800 through U+DFFF, U+2028 and U+2029, U+200B, U+200E and U+200F, the bidi controls U+202A through U+202E, and U+2060 through U+2064 and U+2066 through U+2069. ZWJ (U+200D) and ZWNJ (U+200C) are allowed inside text. An ampersand is allowed. A value that is only whitespace, or only those joiners, is rejected. Anything valid here also passes the Reporter's presentation check. This contract is stricter than that check.

The object rejects any other key. It has no grade, no robot verdict, and no test-system status. A consumer MUST refuse a document with duplicate JSON object keys.

## Format

The result format that carries this payload is `livingproof-evaluator-result/2.0.0` or any later 2.x minor. A 1.x result carries `evaluator.kind`, which this schema rejects, so a 1.x document does not validate as a 2.x result.

## Implementation descriptor

An implementation descriptor for an advisory evaluator has `grading` set to `none`, the one result version it writes in `result`, and one trial argument list that names `{result}`. It has `{media_dir}` only under its existing conditional, and no media run, because the placeholders it names decide those rules. It has no kind field. The implementation format is `livingproof-evaluator-implementation/2`. See [implementation descriptor](implementation-descriptor.md).
