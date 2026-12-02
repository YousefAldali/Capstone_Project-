"""The two tools and the refund workflow around them, on every error the plan lists. Offline: scripted stand-in.

    uv run pytest tests/test_tools.py -q

A tool never raises into the assistant: every bad call comes back as {"error": "..."} that says what was wrong, and the
refund workflow turns a tool error into "a person decides", never into a guessed refund.
"""
import json
import os
import sys
import time
from pathlib import Path

os.environ["LLM_PROVIDER"] = "scripted"  # before the helpers are imported
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest  # noqa: E402

from assistant import RefundAssistant  # noqa: E402


@pytest.fixture()
def a():
    w = RefundAssistant(slow_seconds=0.6)
    w.STATUS_TIMEOUT = 0.2
    return w


def call(a, name, args):
    raw = args if isinstance(args, str) else json.dumps(args)
    return json.loads(a.call_tool(name, raw))


# ---------------------------------------------------------------- get_trip_status
def test_good_status_call(a):
    r = call(a, "get_trip_status", {"route": "M4", "date": "2026-11-08"})
    assert r == {"route": "M4", "date": "2026-11-08", "delay_minutes": 15, "cancelled_trips": 0,
                 "reason_en": "weather", "reason_ar": r["reason_ar"]}


def test_malformed_json_arguments(a):
    r = call(a, "get_trip_status", '{"route": "M4", "date": ')
    assert r["error"].startswith("arguments are not valid JSON")


@pytest.mark.parametrize("route", ["M9", "B5", "bus 27", "", "m1"])
def test_route_id_that_breaks_the_schema(a, route):
    r = call(a, "get_trip_status", {"route": route, "date": "2026-11-08"})
    assert r["error"].startswith("invalid arguments") and "route" in r["error"]


def test_route_id_in_the_schema_but_not_in_the_network(a):
    r = call(a, "get_trip_status", {"route": "B99", "date": "2026-11-08"})
    assert "unknown route 'B99'" in r["error"] and "M1" in r["error"]  # the error lists what to send instead


@pytest.mark.parametrize("date", ["2026-10-31", "2026-11-16", "2025-11-08"])
def test_date_outside_the_service_window(a, date):
    r = call(a, "get_trip_status", {"route": "M1", "date": date})
    assert "no status for" in r["error"] and "2026-11-01 to 2026-11-15" in r["error"]


@pytest.mark.parametrize("date", ["8 November", "2026-11-31", "", None])
def test_date_that_is_not_a_date(a, date):
    r = call(a, "get_trip_status", {"route": "M1", "date": date})
    assert r["error"].startswith("invalid arguments") and "date" in r["error"]


def test_missing_argument(a):
    r = call(a, "get_trip_status", {"route": "M1"})
    assert "date" in r["error"] and "Field required" in r["error"]


def test_unknown_tool(a):
    assert call(a, "refund_rider", {"amount": 6})["error"] == "unknown tool 'refund_rider'"


def test_b33_times_out_and_returns_quickly(a):
    t0 = time.perf_counter()
    r = call(a, "get_trip_status", {"route": "B33", "date": "2026-11-11"})
    assert "did not answer within 0.2 s" in r["error"]
    assert time.perf_counter() - t0 < 0.5  # the caller does not wait for the slow feed to finish


# ---------------------------------------------------------------- create_ticket
def test_good_ticket(a):
    r = call(a, "create_ticket", {"category": "delay", "route": "M4", "date": "2026-11-08",
                                  "summary": "delay on M4", "refund_requested": True})
    assert r == {"ticket_id": "DT-1001", "state": "open"}
    assert a.tickets.tickets[0]["refund_requested"] is True


@pytest.mark.parametrize("args,field", [
    ({"category": "refund", "summary": "x"}, "category"),              # not one of the categories
    ({"category": "delay", "summary": ""}, "summary"),                 # empty
    ({"category": "delay", "summary": "x" * 501}, "summary"),          # too long
    ({"category": "delay", "summary": "x", "route": "Red Line"}, "route"),
    ({"category": "delay", "summary": "x", "refund_requested": "maybe"}, "refund_requested"),
])
def test_ticket_argument_errors(a, args, field):
    r = call(a, "create_ticket", args)
    assert r["error"].startswith("invalid arguments") and field in r["error"]
    assert not a.tickets.tickets  # nothing was opened


# ---------------------------------------------------------------- the refund workflow around the tools
def test_refund_workflow_calls_both_tools_in_order(a):
    out = a.answer("Metro M4 was 15 minutes late on 8 November, I want my money back.", "2026-11-15")
    assert [c["name"] for c in out["tool_calls"]] == ["get_trip_status", "create_ticket"]
    assert out["tool_calls"][0]["arguments"] == {"route": "M4", "date": "2026-11-08"}
    assert out["tool_calls"][1]["arguments"]["refund_requested"] is True
    assert out["refund"]["rule"] == "P03.1" and "P03.1" in out["citations"]


def test_timeout_means_a_person_decides(a):
    out = a.answer("Bus 33 was late on 11 November, I want a refund.", "2026-11-15")
    assert out["refund"]["outcome"] == "needs_human" and out["refund"]["refund_eligible"] is None
    ticket = out["tool_calls"][-1]
    assert ticket["name"] == "create_ticket" and ticket["arguments"]["refund_requested"] is False
    assert "could not get the trip status" in out["answer"] and out["ticket_id"]


def test_date_outside_the_window_means_a_person_decides(a):
    out = a.answer("Metro M1 was 20 minutes late on 16 November, refund please.", "2026-11-20")  # window ends 15 Nov
    assert "error" in out["tool_calls"][0]["result"]
    assert out["refund"]["outcome"] == "needs_human"


def test_no_date_asks_the_rider_and_calls_no_tool(a):
    out = a.answer("Metro M1 was late, I want a refund.", "2026-11-15")
    assert out["tool_calls"] == [] and "day of the journey" in out["answer"]


def test_ticket_summary_never_holds_the_riders_words(a):
    out = a.answer("Bus 40 was late yesterday, refund please. My name is Rana Al-Saleh, call me on 0588513729.",
                   "2026-11-15")
    summary = out["tool_calls"][-1]["arguments"]["summary"]
    assert "Rana" not in summary and "0588513729" not in summary and "[NAME]" not in summary
