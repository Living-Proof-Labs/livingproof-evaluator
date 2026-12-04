# SPDX-License-Identifier: Apache-2.0
"""The evaluator contract, installed with the wheel (#127, #141).

The wheel carries three things from the repository byte for byte, and nothing else of the
contract tooling. The package has no runtime dependencies.

- ``SCHEMA_ROOT``: the repository's ``schema/`` directory.
- ``EXAMPLES_ROOT``: the repository's ``examples/`` directory, the example requests and
  results that consumers test against.
- ``integrity_rules``: the reference integrity rules (``tests/integrity_rules.py``), an
  importable module: ``from livingproof_evaluator_schema import integrity_rules``.

``SCHEMA_ROOT`` and ``EXAMPLES_ROOT`` are resource directories that exist once the wheel is
installed, and ``integrity_rules`` is importable only from an installed wheel.
"""

from __future__ import annotations

from importlib.resources import files

SCHEMA_ROOT = files(__name__) / "schema"
EXAMPLES_ROOT = files(__name__) / "examples"
