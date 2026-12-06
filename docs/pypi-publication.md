# Evaluator PyPI publication

The GitHub package release remains independent of PyPI, demos and Pages.
After a protected-main Verify run that succeeded or failed (never cancelled or
skipped), a separate relay confirms that the release and publication jobs
(`release / release / release` and `release / publish`) succeeded, and the
original GitHub publication job's public-download step, in that exact run
attempt. A failure elsewhere in the run, such as the docs deploy guard refusing
because main has moved, therefore does not keep a published release off PyPI. It dispatches the same repository's PyPI workflow. The receiver
repeats those checks, verifies the immutable tag and GitHub asset checksums,
and compares the original wheel and sdist with the tagged modules, schemas
and packaging metadata. It does not rebuild the files to be uploaded.

This requires owner-approved registry publication and the PyPI Trusted
Publisher tuple: `livingproof-evaluator` in Living Proof Labs, repository
`Living-Proof-Labs/livingproof-evaluator`, workflow `publish-pypi.yml`, and
GitHub environment `pypi` restricted to protected `main`. Confirm the target
project and this registration before merging activation. The receiver uses
no API token and accepts no human dispatch. It only accepts releases which
already contain both workflows. Nothing here backfills previous versions.

After the first ordinary protected-main release, compare the public PyPI
wheel and sdist checksums and attestations against the immutable GitHub files
and verify clean installs. A failed receiver does not undo the release. If an
upload may have partially succeeded, inspect the exact version's public files
before recovery; never upload an existing file again or rebuild release bytes.
See [publication recovery and rollout](https://github.com/Living-Proof-Labs/collaboration-guidelines/issues/27).
