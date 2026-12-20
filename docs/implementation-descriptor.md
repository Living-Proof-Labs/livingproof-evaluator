# Implementation descriptor

An evaluator implementation ships an implementation descriptor so a loader can install and run it with no code that knows that implementation by name. The format is `livingproof-evaluator-implementation/2`. It has no evaluator kind. The schema is [`schema/implementation.schema.json`](../schema/implementation.schema.json). The worked examples are the Run Integrity descriptor in [`examples/implementation/run-integrity.json`](../examples/implementation/run-integrity.json), the document [livingproof-evaluator-run#67](https://github.com/Living-Proof-Labs/livingproof-evaluator-run/issues/67) ships, and the Scenario descriptor in [`examples/implementation/scenario.json`](../examples/implementation/scenario.json).

## How this differs from the result descriptor

The [result descriptor](evaluator-descriptor.md) is display copy on a `livingproof-evaluator-result/2.0.0` result. A report renders its title, mark, tier, and findings. On that object, `kind` is a display label. It selects nothing.

The implementation descriptor is a file in the implementation repository. It tells a loader the distribution name, the Python module, the arguments, and the exit codes. A report does not render it, and it is not a field of the result. It has no `kind` field. The placeholders it names decide which rules apply, and `grading` says whether it grades the robot.

## Format

The format is /2. Format /1 required a `kind` field. Removing that field is a breaking change, so the format identifier moved to a new major, and a /1 descriptor does not validate as /2. A descriptor with a `kind` field is rejected.

## Fields

Every field below is required. An object rejects a key the schema does not name. A consumer MUST refuse a document with duplicate JSON object keys.

| Field | Meaning |
| --- | --- |
| `format` | The constant `livingproof-evaluator-implementation/2`. The format is /2. |
| `id` | The `evaluator.id` this implementation writes on its results. A slug, such as `livingproof-run-integrity`. |
| `grading` | `none` or `robot`. `robot` means this evaluator grades the robot. Either value goes with either result placeholder. See One grading evaluator. |
| `package` | The distribution `name` only. See Install. |
| `runtime` | `python`, fixed at 3.12 for now. See Runtime. |
| `entrypoint` | `module`, the Python module a loader runs with `python -m`. |
| `arguments` | Ordered arguments. See Placeholders. |
| `exit_codes` | Each listed code means `result` or `refused`. See Exit codes. |
| `result` | `result` is `livingproof-evaluator-result/2.<minor>.<patch>`. Another major is refused. |

## Install

`package.name` is the distribution name. It installs from the descriptor's own repository at the same commit as the descriptor. The descriptor never names another source: there is no path, URL, `git+` locator, or commit beside that name, and `package` has no key besides `name`.

The name matches a PEP 508 distribution name, so a path, a URL, `git+`, `@`, and `/` are rejected. A 40-character hexadecimal commit is rejected as well. A commit is a source pin, and the install commit is the descriptor's own commit, not a package name.

## Runtime

`runtime.python` is the interpreter a loader uses. Fixed at 3.12 for now and will widen later. The object has no key besides `python`.

## Placeholders

Each argument is a string, or an object with `if` and `then` that a loader includes only when that input is present. `if` is `evidence_manifest`, `media_dir`, `result`, `specs_root`, or `worlds_root`, written without braces. `then` is a non-empty array of argument strings. Both keys are required. A conditional has no other keys and does not nest, so `then` cannot contain another `if`.

A string may contain only these placeholders, each written with braces:

| Placeholder | Role |
| --- | --- |
| `{evidence_manifest}` | Path of the evidence manifest. It appears in a top-level argument string, and in `media.arguments` when that object is present. |
| `{media_dir}` | Path of the media directory when the loader has one. On the trial run it is optional. |
| `{result}` | Path of one result file. {result} is the path of one result file. It is not a directory. It appears in a top-level argument string. An implementation that writes `{result_dir}` rejects it. |
| `{result_dir}` | A directory a run writes into. The per-trial result files in that directory are the results, and each one carries the declared result format. `thresholds.json` and any other file in the directory are not results. |
| `{thresholds}` | Path of the thresholds file a trial reads. Only an implementation that writes `{result_dir}` may use it, in a top-level trial argument or inside `then`. One that writes `{result}` rejects it. |
| `{world}` | Path of the world file the media run reads. It may appear only in `media.arguments`. |
| `{specs_root}` | Path of a robot-capability-specs checkout, the directory that holds `specs/`. Optional, so it appears only inside a conditional whose `if` is `specs_root`. Only an implementation that writes `{result_dir}` may use it, in the trial run or in `media.arguments`. The scenario package reads `specs/scenarios/<id>/parameters.json` from it, for the scenario the manifest's lock names. |
| `{worlds_root}` | Path of a livingproof-worlds checkout, the directory that holds `worlds/`. Optional, so it appears only inside a conditional whose `if` is `worlds_root`. Only an implementation that writes `{result_dir}` may use it, in the trial run or in `media.arguments`. The scenario package reads `worlds/<id>/<version>/world.json` from it and checks that file's sha256 against the lock's. |
| `{identity}` | The `--identity` string the media CLI records. The package stores that string as the evaluator input URI. Today's value is `git+https://github.com/<owner>/<repo>@<commit>`. The flag also accepts a commit or an image digest. It may appear only in `media.arguments`. |

Any other `{...}` token, such as `{trial_dir}`, is rejected. A placeholder that appears only inside `then` does not meet the top-level rule for `{evidence_manifest}` or `{result}`. `{evidence_manifest}` must appear in a top-level string. The arguments must also name exactly one of `{result}` and `{result_dir}` in a top-level string, because the run needs a manifest and a path for the result file or the result directory. An implementation that writes `{result_dir}` rejects `{result}`, and one that writes `{result}` rejects `{result_dir}`. When the arguments name `{result_dir}`, `result` is never present, so `if: "result"` never fires there.

A placeholder for an optional input may appear only inside a conditional whose `if` names that input. A top-level argument string may not contain `{media_dir}`, `{world}`, `{identity}`, `{specs_root}`, or `{worlds_root}`. `{media_dir}` may appear in `then` only when `if` is `media_dir`, and it may appear in `media.arguments`. `{thresholds}` may appear in a trial argument that writes `{result_dir}`, including inside `then`. An implementation that writes `{result}` rejects it in either place. It may not appear in `media.arguments`.

`{specs_root}` may appear in `then` only when `if` is `specs_root`, and `{worlds_root}` only when `if` is `worlds_root`. The two conditionals go only with `{result_dir}`: an implementation that writes `{result}` rejects them, even when `then` names neither. `media.arguments` takes the same two conditionals and no other. In both runs, any other `if`, or a catalog placeholder under another `if`, is rejected.

## Exit codes

`exit_codes` maps a process exit code to `result` or `refused`. The key is the code in decimal, from 0 through 255, with no leading zero, written as a string. `"0"` is required and is `result`: the process wrote a result. `refused` means the implementation refused the inputs and did not write a result.

Any exit code not listed in exit_codes is a failure with no result. A loader does not read a result file for an unlisted code.

The Run Integrity example maps `2` to `refused`. That mapping belongs to that implementation. The schema requires the `"0"` entry and leaves every other code to the descriptor that needs it.

## Result

`result` is `livingproof-evaluator-result/2.<minor>.<patch>`. Another major is refused. Minor and patch are ASCII digits with no leading zero. The Run Integrity example declares `livingproof-evaluator-result/2.0.0`. The descriptor names the one version it writes. Consumers must check that the produced result's format equals the declared value and that its major is one they support.

## Result file writers

An implementation whose arguments name `{result}` writes one result file. Its `grading` is usually `none`, as in the Run Integrity and advisory examples. `{media_dir}` may appear only in a conditional whose `if` is `media_dir`. It has no `media` run, and it rejects `{thresholds}`, `{result_dir}`, and the `{specs_root}` and `{worlds_root}` conditionals.

Only an implementation whose arguments name `{result_dir}` may declare a `media` run, whatever its `grading`. This is the same rule as for `{thresholds}`, `{specs_root}` and `{worlds_root}`, and it names no evaluator. It was accepted for 2.0.0 in [Rivet's ruling on PR 150](https://github.com/Living-Proof-Labs/livingproof-evaluator/pull/150#issuecomment-7456590622). The refusal is the `result-file-media-run.json` invalid example.

The result contract for the advisory payload is in [advisory](advisory.md).

## Scenario

The Scenario example names `{result_dir}`, so it may use the media run, `{thresholds}`, and the catalog roots. Its `grading` is `robot`: this is the implementation that grades the robot. `result` uses the same `livingproof-evaluator-result/2.<minor>.<patch>` rule as any other descriptor. The first-party scenario evaluator is shown writing `livingproof-evaluator-result/2.0.0`.

This descriptor declares every scenario, hallway and world-graded alike. It adds the two optional catalog inputs `{specs_root}` and `{worlds_root}` as conditionals, in the trial run and in the media run. The scenario package reads the scenario id and revision and the world's id, version and sha256 from the manifest's run lock, loads `parameters.json` from the specs root and `world.json` from the worlds root, and checks the world's sha256 against the lock's. The lock names the files and the roots hold them. The package is [livingproof-evaluator-scenario#75](https://github.com/Living-Proof-Labs/livingproof-evaluator-scenario/issues/75), released as v1.8.0.

A consumer that has the catalog checkouts supplies `{specs_root}` and `{worlds_root}`. A consumer without them leaves them out, and the conditionals that name them drop. Walk-hallway has no world and is graded on the thresholds in `{thresholds}`, so it needs neither: the consumer writes the hallway thresholds into `{thresholds}`, the run has no world document, and the media run does not run. World-graded scenarios such as walk-corner need both roots, because the route and places come from the world file. A descriptor written before these two placeholders existed validates unchanged.

The trial run is `entrypoint` and `arguments`, as for every implementation. The media run is the optional `media` object: `module` and a flat `arguments` list. An implementation that writes `{result}` rejects that key. A consumer runs the media run only when it has both a media directory and a world document; otherwise it runs no media process and writes no media result. A world document is the `{world}` file or, when `media.arguments` names `{worlds_root}`, the world the manifest's lock names inside that worlds root. The consumer substitutes `{result_dir}` separately so the two runs write different directories.

`{result_dir}` is a directory a run writes into. The per-trial result files in that directory are the results, and each one carries the declared result format. `thresholds.json` and any other file in the directory are not results.

The worked example is [`examples/implementation/scenario.json`](../examples/implementation/scenario.json). It declares the two commands the scenario package accepts. Square brackets mark a conditional that drops when the consumer has no such input:

```text
python -m livingproof_evaluator_scenario {evidence_manifest} --thresholds {thresholds} --out {result_dir} [--specs-root {specs_root}] [--worlds-root {worlds_root}]
python -m livingproof_evaluator_scenario.media {evidence_manifest} {media_dir} {result_dir} [--specs-root {specs_root}] [--worlds-root {worlds_root}] --identity {identity}
```

Those are `python -m livingproof_evaluator_scenario` and `python -m livingproof_evaluator_scenario.media`. The trial CLI defaults `--started-at` to the current minute and `--completed-at` to that same started-at. The media CLI has `--started-at` only, defaulting to the current minute, and writes that value as both timestamps. It has no `--completed-at`. The descriptor omits them. The media module is not the trial module: the recordings run is `livingproof_evaluator_scenario.media`.

Exit `0` writes results. The example maps exit `1` to `refused`. At scenario package v1.5.21, exit 1 is also an uncaught crash: a missing or non-JSON thresholds file, a missing manifest, or a missing media.json. A distinct refusal exit code is follow-up work for [livingproof-evaluator-scenario#60](https://github.com/Living-Proof-Labs/livingproof-evaluator-scenario/issues/60). From v1.8.0, a world-graded run that is missing a root or a file, names another scenario's parameter file, or finds a world whose sha256 differs from the lock's, also exits 1, with a message naming the cause. Exit 2 is an argparse usage error, including a missing `--thresholds`. The example does not list exit 2, so it is a failure, not a refusal. Any exit code not listed in exit_codes is a failure with no result.

## One grading evaluator

At most one evaluator in a run may grade the robot. A descriptor is one evaluator, so the descriptor cannot state that rule. A consumer that loads a list of descriptors MUST refuse a list with two `grading` values of `robot`.

The schema validates one descriptor and does not see the run's list, so the rule is left to consumers. [`examples/implementation/consumer/two-robot-graders.json`](../examples/implementation/consumer/two-robot-graders.json) is two scenario descriptors that each validate. A consumer test refuses that list before it installs either one.

## Live mode

An implementation descriptor may declare an optional `live` object to support asynchronous streaming evaluation during a closed-loop trial (see `schema/live-protocol.schema.json`):

```json
"live": {
  "protocol": "livingproof-evaluator-live/1",
  "arguments": ["--live", "--out", "{result}"],
  "can_end_trial": true
}
```

Without `live`, an evaluator is recorded-only and runs after the trial on `{evidence_manifest}` as before.

- `protocol`: fixed at `livingproof-evaluator-live/1`.
- `arguments`: ordered arguments for the live process run. Must name exactly one of `{result}` and `{result_dir}` and does not require `{evidence_manifest}`.
- `can_end_trial`: optional boolean (default `false`). When `true`, a settled `FAIL` verdict from this evaluator may end the closed-loop trial early with stop reason `verdict-settled`. Only evaluators with `grading: "robot"` may set `can_end_trial: true`; setting it with `grading: "none"` is a schema error.

The wire protocol exchanges JSON Lines (NDJSON) over stdin/stdout (`begin`, `step`, `end` from verifier to evaluator; `status` and `settled` from evaluator to verifier). Once an evaluator emits `settled`, it never un-settles and continues receiving steps until `end`, then writes the same `livingproof-evaluator-result/2.x.y` document and exits with a declared exit code.

The reference Python API in `livingproof_evaluator_schema.live` provides `LiveEvaluator`, `TrialContext`, `StepSample`, `Open`, `Settled`, `TrialEnd`, `run_live`, and `run_replay` so one evaluator implementation can run both live and in offline replay.
