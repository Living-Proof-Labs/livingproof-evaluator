# SPDX-License-Identifier: Apache-2.0
"""The evaluator contract schemas, installed with the wheel (#127).

The wheel carries the repository's `schema/` directory byte for byte under this
package. `SCHEMA_ROOT` is where they are once installed.
"""

from __future__ import annotations

from importlib.resources import files

SCHEMA_ROOT = files(__name__) / "schema"
