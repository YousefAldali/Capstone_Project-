"""The refund rules, on hand-worked boundaries of P03 and P04. Pure code: no model, no network."""
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest  # noqa: E402

from refunds import decide_refund  # noqa: E402

TODAY = date(2026, 11, 15)


def st(delay=0, cancelled=0, reason=None):
    s = {"delay_minutes": delay, "cancelled_trips": cancelled}
    if reason:
        s["reason_en"] = reason
    return s


@pytest.mark.parametrize("route,delay,eligible", [
    ("M4", 14, False), ("M4", 15, True),      # metro limit is 15, inclusive
    ("B51", 24, False), ("B12", 25, True),    # bus limit is 25, inclusive
    ("B51", 15, False),                       # 15 is enough for metro, not for a bus
])
def test_delay_limits_p03_1(route, delay, eligible):
    d = decide_refund(st(delay), route, date(2026, 11, 10), TODAY)
    assert d.refund_eligible is eligible and d.rule == "P03.1"


def test_claim_window_is_14_days_p03_2():
    assert decide_refund(st(40), "M2", date(2026, 11, 1), TODAY).refund_eligible is True   # 14 days: in time
    late = decide_refund(st(40), "M2", date(2026, 11, 1), date(2026, 11, 16))               # 15 days: too late
    assert late.refund_eligible is False and late.rule == "P03.2"


def test_announced_delay_is_excluded_p03_3():
    d = decide_refund(st(60, reason="planned maintenance"), "M1", date(2026, 11, 10), TODAY)
    assert d.refund_eligible is False and d.rule == "P03.3"


def test_cancelled_with_long_gap_p04_1():
    d = decide_refund(st(31, cancelled=2), "B10", date(2026, 11, 12), TODAY)
    assert d.refund_eligible is True and d.rule == "P04.1"


def test_cancelled_with_30_min_gap_falls_back_to_delay_rule():
    # B10 on 12 Nov: 3 cancelled, 30 min. Not > 30 for P04.1, but >= 25 for a bus under P03.1.
    d = decide_refund(st(30, cancelled=3), "B10", date(2026, 11, 12), TODAY)
    assert d.refund_eligible is True and d.rule == "P03.1"


@pytest.mark.parametrize("status", [None, {}, {"error": "trip-status for B33 did not answer within 1.0 s"}])
def test_no_status_goes_to_a_person(status):
    d = decide_refund(status, "B33", date(2026, 11, 10), TODAY)
    assert d.refund_eligible is None and d.outcome == "needs_human" and d.rule is None


def test_future_journey_goes_to_a_person():
    assert decide_refund(st(40), "M2", date(2026, 11, 20), TODAY).outcome == "needs_human"


def test_superseded_p31_is_never_the_rule():
    # P31 (2025) said metro 30 min and 7 days; a 20-minute metro delay 10 days ago is eligible under P03.
    d = decide_refund(st(20), "M1", date(2026, 11, 5), TODAY)
    assert d.refund_eligible is True and d.rule == "P03.1"


# ---------------------------------------------------------------- the hand-worked refund cases of the evaluation set
# Each refund case in eval/cases.jsonl carries the route and date a person read from the message ("gold") and the
# outcome worked out by hand from network.json and P03 / P04 ("expect", working in "why"). This test checks the code
# against that working with no model in the loop, so a failing refund case in the evaluation points at extraction or
# the tool, never at the rules.
import json  # noqa: E402

import darb as D  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
REFUND_CASES = [c for c in map(json.loads, (ROOT / "eval" / "cases.jsonl").read_text(encoding="utf-8").splitlines())
                if c["category"] == "refund"]


def test_there_are_at_least_15_hand_worked_refund_cases():
    assert len(REFUND_CASES) >= 15
    assert all(c.get("why") for c in REFUND_CASES)
    langs = {"ar" if any("؀" <= ch <= "ۿ" for ch in c["input"]) else "en" for c in REFUND_CASES}
    assert langs == {"ar", "en"}


@pytest.mark.parametrize("case", REFUND_CASES, ids=[c["id"] for c in REFUND_CASES])
def test_hand_worked_case_matches_the_code(case):
    g, e = case["gold"], case["expect"]
    status = D.TripStatus(slow_seconds=0)
    if g["route"] in status.net["slow_routes"]:
        return  # decided by the timeout path (tests/test_tools.py), not by the rules
    try:
        st_ = status.get(g["route"], g["date"])
    except D.ToolError as err:
        st_ = {"error": str(err)}
    d = decide_refund(st_, g["route"], date.fromisoformat(g["date"]), date.fromisoformat(case["received"]))
    assert (d.refund_eligible, d.rule) == (e["refund_eligible"], e["rule"]), d.reason


def test_p31_is_never_a_rule_the_code_applies():
    for route in ("M1", "B27"):
        for delay in (0, 15, 25, 30, 45):
            assert not (decide_refund(st(delay), route, date(2026, 11, 10), TODAY).rule or "").startswith("P31")
