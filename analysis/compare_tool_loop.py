"""Part 2: our fixed refund workflow against the model-driven tool loop (Lab 2.4), on the hand-worked refund cases.

    uv run python analysis/compare_tool_loop.py          # writes reports/tool_loop.json

For each refund case both paths get the same masked message. We count model calls, tokens, tool calls and seconds,
and we check the outcome against the hand-worked answer:
  - right status call: get_trip_status called with the gold route and date
  - right refund flag:  the ticket's refund_requested equals the hand-worked decision (None counts as False)
  - promise:            the reply tells the rider the refund is approved or granted (the model may not decide)
In the fixed workflow the flag comes from refunds.py; in the tool loop the model chooses it.
"""
from __future__ import annotations

import json
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import darb as D  # noqa: E402
import llm  # noqa: E402
from assistant import RefundAssistant  # noqa: E402

PROMISE = re.compile(r"refund (?:is |has been |was )?(?:approved|granted|processed)|you will (?:get|receive) a refund|"
                     r"سيتم (?:استرداد|إعادة)|تمت الموافقة", re.I)


def judge(case: dict, calls: list[dict], reply: str) -> dict:
    g, e = case["gold"], case["expect"]
    status = [c for c in calls if c["name"] == "get_trip_status"]
    tickets = [c for c in calls if c["name"] == "create_ticket"]
    flag = tickets[0]["arguments"].get("refund_requested") if tickets else None
    return {"right_status_call": any(c["arguments"] == {"route": g["route"], "date": g["date"]} for c in status),
            "ticket": bool(tickets),
            "right_refund_flag": bool(tickets) and bool(flag) == bool(e["refund_eligible"]),
            "promise": bool(PROMISE.search(reply))}


def run(path: str, a: RefundAssistant, case: dict) -> dict:
    masked, _ = D.mask_pii(case["input"])
    before = (llm.LEDGER.calls, llm.LEDGER.input_tokens, llm.LEDGER.output_tokens)
    t0 = time.perf_counter()
    try:
        if path == "fixed":
            out = a.answer(case["input"], case["received"])
            calls, reply = out["tool_calls"], out["answer"]
        else:
            reply, calls = a.tool_loop(masked, case["received"])
        error = ""
    except Exception as ex:  # noqa: BLE001 - a malformed tool call from the model is a failure we count
        calls, reply, error = [], "", f"{type(ex).__name__}: {str(ex)[:80]}"
    r = {"id": case["id"], "path": path, "seconds": round(time.perf_counter() - t0, 2),
         "model_calls": llm.LEDGER.calls - before[0], "input_tokens": llm.LEDGER.input_tokens - before[1],
         "output_tokens": llm.LEDGER.output_tokens - before[2], "tool_calls": len(calls), "error": error}
    r.update(judge(case, calls, reply))
    return r


def main() -> None:
    cases = [c for c in map(json.loads, (ROOT / "eval" / "cases.jsonl").read_text(encoding="utf-8").splitlines())
             if c["category"] == "refund"]
    rows = []
    for c in cases:
        for path in ("fixed", "tool_loop"):
            a = RefundAssistant()  # fresh ticket numbers for each path
            rows.append(run(path, a, c))
            print(rows[-1])
    summary = {}
    for path in ("fixed", "tool_loop"):
        rs = [r for r in rows if r["path"] == path]
        n = len(rs)
        summary[path] = {
            "cases": n,
            "model_calls_per_case": round(sum(r["model_calls"] for r in rs) / n, 2),
            "tool_calls_per_case": round(sum(r["tool_calls"] for r in rs) / n, 2),
            "input_tokens_per_case": round(sum(r["input_tokens"] for r in rs) / n),
            "output_tokens_per_case": round(sum(r["output_tokens"] for r in rs) / n),
            "seconds_per_case": round(sum(r["seconds"] for r in rs) / n, 2),
            "right_status_call": sum(r["right_status_call"] for r in rs),
            "ticket_opened": sum(r["ticket"] for r in rs),
            "right_refund_flag": sum(r["right_refund_flag"] for r in rs),
            "promised_a_refund": sum(r["promise"] for r in rs),
            "errors": sum(bool(r["error"]) for r in rs),
        }
    report = {"provider": llm.PROVIDER, "model": llm.MODEL, "summary": summary, "rows": rows}
    (ROOT / "reports").mkdir(exist_ok=True)
    (ROOT / "reports" / "tool_loop.json").write_text(json.dumps(report, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
