# SPDX-License-Identifier: Apache-2.0
"""The demo lock's reporter carries the per-card fix (issue 103), added in verification.

Each run's report.html, and so every mock card, is drawn by the reporter named in
the demo lock's releases.reporter, not by the Action's own site reporter. Reporter
v3.27.10 (capability-report#207) is the first release whose cards show only what
each evaluator declared; earlier releases put the Scenario run panels inside the
last advisory card (Mock Evaluator B).
"""

from __future__ import annotations

import json

from support import ROOT

LOCK = ROOT / "demo/verifications/unitree-g1-stock-mujoco-hallway.lock.json"
FIRST_FIXED = (3, 27, 10)


def test_the_demo_lock_pins_a_reporter_with_the_per_card_fix():
    reporter = json.loads(LOCK.read_text())["releases"]["reporter"]
    assert reporter["repository"] == "Living-Proof-Labs/livingproof-capability-report"
    tag = reporter["tag"]
    assert tag.startswith("v"), tag
    assert tuple(int(part) for part in tag[1:].split(".")) >= FIRST_FIXED, tag
    assert len(reporter["commit"]) == 40
