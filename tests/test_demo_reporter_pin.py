# SPDX-License-Identifier: Apache-2.0
"""The demo lock's reporter carries the per-card fix (issue 103), added in verification.

Each run's report.html, and so every mock card, is drawn by the reporter named in
the demo lock's releases.reporter, not by the Action's own site reporter. Reporter
v3.27.10 (capability-report#207) is the first release whose cards show only what
each evaluator declared; earlier releases put the Scenario run panels inside the
last advisory card (Mock Evaluator B). Reporter v4.0.3 (capability-report#219) is the
first release that no longer draws its own run outcome card (the verdict section with
Expected and Actual) that no evaluator declares. Reporter v5.0.55 (capability-report#227)
is the first release whose page banner no longer shows the reporter's own outcome badge
("0 successes, 0%; overall FAIL"); the outcome stays in the Summary (issue 164).
"""

from __future__ import annotations

import json

from support import ROOT

LOCK = ROOT / "demo/verifications/unitree-g1-stock-mujoco-hallway.lock.json"
FIRST_FIXED = (3, 27, 10)
FIRST_WITHOUT_OUTCOME_CARD = (4, 0, 3)
FIRST_WITHOUT_OUTCOME_BADGE = (5, 0, 55)


def test_the_demo_lock_pins_a_reporter_with_the_per_card_fix():
    reporter = json.loads(LOCK.read_text())["releases"]["reporter"]
    assert reporter["repository"] == "Living-Proof-Labs/livingproof-capability-report"
    tag = reporter["tag"]
    assert tag.startswith("v"), tag
    assert tuple(int(part) for part in tag[1:].split(".")) >= FIRST_FIXED, tag
    assert len(reporter["commit"]) == 40


def _version(tag: str) -> tuple[int, ...]:
    assert tag.startswith("v"), tag
    return tuple(int(part) for part in tag[1:].split("."))


def test_the_demo_lock_pins_a_reporter_without_the_outcome_card():
    """Added in verification of PR 119: a pin below v4.0.3 brings the verdict card back."""
    reporter = json.loads(LOCK.read_text())["releases"]["reporter"]
    assert reporter["repository"] == "Living-Proof-Labs/livingproof-capability-report"
    assert _version(reporter["tag"]) >= FIRST_WITHOUT_OUTCOME_CARD, reporter["tag"]
    assert len(reporter["commit"]) == 40


def test_the_demo_lock_pins_a_reporter_without_the_outcome_badge():
    """Issue 164: a pin below v5.0.55 brings the banner's outcome badge back."""
    reporter = json.loads(LOCK.read_text())["releases"]["reporter"]
    assert reporter["repository"] == "Living-Proof-Labs/livingproof-capability-report"
    assert _version(reporter["tag"]) >= FIRST_WITHOUT_OUTCOME_BADGE, reporter["tag"]
    assert len(reporter["commit"]) == 40
