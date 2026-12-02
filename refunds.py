"""refunds.py: refund eligibility, decided by CODE from the trip status and policies P03 / P04. Never by the model.

    from refunds import decide_refund
    decide_refund({"delay_minutes": 30, "cancelled_trips": 0}, "B27", date(2026, 11, 12), date(2026, 11, 15))
    -> RefundDecision(refund_eligible=True, outcome="eligible", rule="P03.1", ...)

Every number below is copied from a policy section, and every decision names the section it applied, so the answer
can cite it. Change a number only together with the policy page it comes from.
"""
from __future__ import annotations

import datetime as dt
from dataclasses import asdict, dataclass
from typing import Literal

METRO_DELAY_MIN = 15      # P03.1: metro journey delayed by 15 minutes or more
BUS_DELAY_MIN = 25        # P03.1: bus journey delayed by 25 minutes or more
CLAIM_WINDOW_DAYS = 14    # P03.2: claims within 14 days of the journey
CANCEL_GAP_MIN = 30       # P04.1: next trip leaves MORE THAN 30 minutes later
ANNOUNCED_REASONS = {"planned maintenance", "planned closure"}  # P03.3 (none appear in network.json, 1-15 Nov)

# OUR READING (see PLAN.md, "Decisions we made"): network.json has no "next trip" time. We read `delay_minutes` on a
# day with cancelled trips as the rider's wait for the next trip. Under that reading P04.1 never fires on the
# supplied data (no cancelled day has more than 30 minutes), and P03.1 then decides on the same minutes.
CANCELLED_DAY_FALLS_BACK_TO_P03 = True

Outcome = Literal["eligible", "not_eligible", "needs_human"]


@dataclass(frozen=True)
class RefundDecision:
    refund_eligible: bool | None   # None: code cannot decide, a person must
    outcome: Outcome
    rule: str | None               # the policy section applied, e.g. "P03.1"; None when no section applies
    reason: str                    # one line in English, for the ticket and the log

    def to_dict(self) -> dict:
        return asdict(self)


def route_kind(route: str) -> str:
    return "metro" if route.startswith("M") else "bus"


def _human(reason: str) -> RefundDecision:
    return RefundDecision(None, "needs_human", None, reason)


def decide_refund(status: dict | None, route: str, journey: dt.date, received: dt.date) -> RefundDecision:
    """Apply P03 and P04 to one route-day status, as returned by the trip-status tool."""
    if not status or "error" in status:
        return _human(f"no trip status: {(status or {}).get('error', 'missing')}")
    if journey > received:
        return _human("journey date is after the message date")

    if (received - journey).days > CLAIM_WINDOW_DAYS:
        return RefundDecision(False, "not_eligible", "P03.2",
                              f"claim made {(received - journey).days} days after the journey (limit {CLAIM_WINDOW_DAYS})")

    reason = (status.get("reason_en") or "").lower()
    if reason in ANNOUNCED_REASONS:
        return RefundDecision(False, "not_eligible", "P03.3", f"delay announced in advance ({reason})")

    delay = int(status.get("delay_minutes", 0))
    cancelled = int(status.get("cancelled_trips", 0))

    if cancelled > 0:
        if delay > CANCEL_GAP_MIN:
            return RefundDecision(True, "eligible", "P04.1",
                                  f"{cancelled} trip(s) cancelled, next trip {delay} min later (> {CANCEL_GAP_MIN})")
        if not CANCELLED_DAY_FALLS_BACK_TO_P03:
            return RefundDecision(False, "not_eligible", "P04.1",
                                  f"{cancelled} trip(s) cancelled, next trip {delay} min later (not > {CANCEL_GAP_MIN})")

    kind = route_kind(route)
    limit = METRO_DELAY_MIN if kind == "metro" else BUS_DELAY_MIN
    if delay >= limit:
        return RefundDecision(True, "eligible", "P03.1", f"{kind} delayed {delay} min (limit {limit})")
    return RefundDecision(False, "not_eligible", "P03.1", f"{kind} delayed {delay} min (limit {limit})")
