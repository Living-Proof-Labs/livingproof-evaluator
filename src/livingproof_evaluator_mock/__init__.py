# SPDX-License-Identifier: Apache-2.0
"""Test-fixture mock evaluators (pass, fail, advisory).

They check nothing. Once this package is installed, ``DESCRIPTORS_ROOT`` is the
copy of ``mock/`` shipped in the wheel.
"""

from __future__ import annotations

from importlib.resources import files

DESCRIPTORS_ROOT = files(__name__) / "descriptors"
