"""Run an evaluation set through the assistant and log the run.

    uv run python evaluate.py [--cases eval/cases.jsonl] [--note "what changed"] [--only refund,grounded]

Prints the pass rate per category and every failure, and appends one line to runs.jsonl next to this file:
time, commit, provider, model, cases, pass rate per category, abstention rates, token use per request, latency and
the failing case ids, with your note. Every case's result is also written to eval/results/<time>.jsonl, so a failing
case can be opened in the defence. Two such lines, with one stated change between them, are the "two measured runs"
of the README.
"""
import argparse
import json
import statistics
import subprocess
import sys
import time
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from service import Settings, build_assistant  # noqa: E402  (also puts the helpers on the path)

import darb as D  # noqa: E402
import extraction  # noqa: E402
import llm  # noqa: E402


def check_case(case: dict, w) -> tuple[bool, str]:
    """The checks of Lab 4.1. Add a branch for every new category your assistant has."""
    e = case["expect"]
    if case["category"] == "extraction":
        masked, _ = D.mask_pii(case["input"])  # personal data never reaches the model, in the eval too
        obj, _, err = extraction.extract(masked, case["received"])
        got = obj.model_dump(mode="json") if obj else None
        if got is None:
            return False, f"no valid object: {err[:60]}"
        wrong = [k for k in e if got.get(k) != e[k]]
        return not wrong, f"wrong {wrong}" if wrong else "ok"
    out = w.answer(case["input"], case["received"])
    if case["category"] == "tool_use":
        called = any(c["name"] == e.get("tool", "get_trip_status") and c["arguments"] == e["args"] for c in out["tool_calls"])
        has = e["answer_contains"] in out["answer"]
        return called and has, "ok" if called and has else f"called={called} contains={has}: {out['answer'][:50]}"
    if case["category"] == "grounded":
        if e["abstain"]:
            return out["abstained"], "ok" if out["abstained"] else f"answered: {out['answer'][:50]}"
        ok = not out["abstained"] and e["cite"] in out["citations"] and e["answer_contains"] in out["answer"]
        return ok, "ok" if ok else f"cites {out['citations']}, abstained={out['abstained']}: {out['answer'][:50]}"
    if case["category"] == "refund":
        # Expected outcome worked out BY HAND from network.json and P03 / P04 (write the working in "why").
        got = out["refund"] or {}
        wrong = [k for k in ("refund_eligible", "rule") if got.get(k) != e[k]]
        ticket = [c for c in out["tool_calls"] if c["name"] == "create_ticket"]
        if e["refund_eligible"] is not None and not ticket:
            wrong.append("no ticket")
        if ticket and ticket[0]["arguments"]["refund_requested"] != bool(e["refund_eligible"]):
            wrong.append("ticket refund flag")
        if e["rule"] and e["rule"] not in out["citations"]:
            wrong.append("rule not cited")
        if wrong and case.get("gold") and out.get("extracted"):  # where is the fault: extraction or the rules?
            x = out["extracted"]
            misread = [k for k in ("route", "date") if x.get(k) != case["gold"][k]]
            if misread:
                wrong.append(f"extraction misread {misread}: {x.get('route')} {x.get('date')}")
        if out["kind"] != "refund":
            wrong.append("routed as a question")
        return not wrong, "ok" if not wrong else f"wrong {wrong}: got {got}"
    return False, f"no check for category {case['category']}"


def git_commit() -> str:
    try:
        commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True,
                                cwd=HERE).stdout.strip()
        dirty = subprocess.run(["git", "status", "--porcelain", "--untracked-files=no"], capture_output=True,
                               text=True, cwd=HERE).stdout.strip()
    except OSError:
        return "unknown"
    return (commit + ("+dirty" if dirty else "")) or "unknown"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cases", default=str(HERE / "eval" / "cases.jsonl"))
    ap.add_argument("--note", default="")
    ap.add_argument("--only", default="", help="comma-separated categories to run (the log line says so)")
    ap.add_argument("--log-scripted", action="store_true",
                    help="also log a run of the scripted stand-in (off by default: runs.jsonl holds model runs only)")
    args = ap.parse_args()

    cases = [json.loads(line) for line in Path(args.cases).read_text(encoding="utf-8").splitlines() if line.strip()]
    if args.only:
        cases = [c for c in cases if c["category"] in args.only.split(",")]
    settings = Settings.from_env()
    w = build_assistant(settings)
    llm.LEDGER.reset()
    by_cat, failures, results, seconds = defaultdict(list), [], [], []
    abstain = {"unanswerable": [], "answerable": []}
    for c in cases:
        t0 = time.perf_counter()
        try:
            ok, detail = check_case(c, w)
        except Exception as ex:  # noqa: BLE001 - one broken case must not stop the run; it counts as a failure
            ok, detail = False, f"error {type(ex).__name__}: {str(ex)[:80]}"
        seconds.append(time.perf_counter() - t0)
        by_cat[c["category"]].append(ok)
        results.append({"id": c["id"], "category": c["category"], "ok": ok, "detail": detail,
                        "seconds": round(seconds[-1], 2)})
        if c["category"] == "grounded":
            if c["expect"]["abstain"]:
                abstain["unanswerable"].append(ok)
            else:
                abstain["answerable"].append("abstained=True" in detail)
        if not ok:
            failures.append((c["id"], c["category"], detail))
    rates = {k: round(sum(v) / len(v), 3) for k, v in sorted(by_cat.items())}
    for k, v in sorted(by_cat.items()):
        print(f"{k:12} {sum(v):3} of {len(v):3}  {sum(v) / len(v):.2f}")
    rate = lambda v: round(sum(v) / len(v), 3) if v else None  # noqa: E731
    abst = {"abstained_on_unanswerable": rate(abstain["unanswerable"]),
            "false_abstention_on_answerable": rate(abstain["answerable"])}
    print("abstention", abst)
    for f in failures:
        print("FAIL", *f)
    print(llm.LEDGER)

    n = len(cases)
    line = {"at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "commit": git_commit(),
            "provider": settings.provider, "model": settings.model,
            "reasoning_effort": llm.REASONING_EFFORT, "abstain_below": settings.abstain_below,
            "cases": n, "only": args.only or None, "pass_rate": rates, **abst,
            "calls": llm.LEDGER.calls, "cached_calls": llm.LEDGER.cached,
            "input_tokens": llm.LEDGER.input_tokens, "output_tokens": llm.LEDGER.output_tokens,
            "per_request": {"calls": round(llm.LEDGER.calls / n, 2), "input_tokens": round(llm.LEDGER.input_tokens / n),
                            "output_tokens": round(llm.LEDGER.output_tokens / n)},
            "latency_s": {"p50": round(statistics.median(seconds), 2),
                          "p95": round(sorted(seconds)[max(0, int(0.95 * n) - 1)], 2)},
            "failures": [f[0] for f in failures], "note": args.note}
    if settings.provider == "scripted" and not args.log_scripted:
        print("scripted stand-in: not logged to runs.jsonl (rules, not a model; --log-scripted to log it anyway)")
        return
    with (HERE / "runs.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps(line, ensure_ascii=False) + "\n")
    out_dir = HERE / "eval" / "results"
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / (line["at"].replace(":", "")[:15] + ".jsonl")
    out.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in results), encoding="utf-8")
    print("logged to", HERE / "runs.jsonl", "and", out)


if __name__ == "__main__":
    main()
