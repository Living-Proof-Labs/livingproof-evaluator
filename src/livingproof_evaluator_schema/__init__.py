# SPDX-License-Identifier: Apache-2.0
"""The evaluator contract, installed with the wheel (#127, #141).

The wheel carries two things from the repository byte for byte, and nothing else of the
contract tooling. The package has no runtime dependencies.

- ``SCHEMA_ROOT``: the repository's ``schema/`` directory.
- ``EXAMPLES_ROOT``: the repository's ``examples/`` directory, the example requests and
  results that consumers test against.

``SCHEMA_ROOT`` and ``EXAMPLES_ROOT`` are resource directories that exist once the wheel is
installed. The integrity rules and schemas live in livingproof-evaluator-run, and the
scenario schemas in livingproof-evaluator-scenario (#185).
"""

from __future__ import annotations

from importlib.resources import files

SCHEMA_ROOT = files(__name__) / "schema"
EXAMPLES_ROOT = files(__name__) / "examples"
