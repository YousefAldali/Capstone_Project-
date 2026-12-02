"""Part 1: extraction and routing measured on the 300 rider messages of data/messages.jsonl (gold labels).

    uv run python analysis/measure_extraction.py            # writes reports/extraction.json

For each message (masked first, as in the assistant) and each extractor:
  - valid output:   a RiderMessage came back (after repairs / fallback); None means the human queue
  - first try:      valid on the first call, no repair
  - field accuracy: route, date, complaint_type, refund_requested equal to gold; "all four" when every one is
Reported overall and per language (en, ar, arabizi, mixed). Extractors: "v0" is the course's wasil.extract (prompt
in code, optional fields), "v1" is ours (extraction.py, prompt file, every field required).

Routing is code, not a model: assistant.is_refund_complaint must send a message to the refund workflow exactly when
its gold complaint is a delay or a cancellation on a known route. We report its confusion counts on all 300.
"""
from __future__ import annotations

import json
import sys
import time
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import darb as D  # noqa: E402
import extraction  # noqa: E402
import llm  # noqa: E402
import wasil  # noqa: E402
from assistant import REFUND_TYPES, RefundAssistant  # noqa: E402

FIELDS = ("route", "date", "complaint_type", "refund_requested")
TARGET_VALID = 0.95


def v0(text, received):
    obj, attempts, err = wasil.extract(text, received)
    return obj, attempts + 1 if obj else attempts, err


EXTRACTORS = {"v0": v0, "v1": extraction.extract}


def measure(name: str, msgs: list[dict]) -> tuple[dict, list[dict]]:
    fn = EXTRACTORS[name]
    rows = []
    llm.LEDGER.reset()
    t0 = time.perf_counter()
    for m in msgs:
        masked, _ = D.mask_pii(m["text"])
        try:
            obj, calls, err = fn(masked, m["received"])
        except Exception as ex:  # noqa: BLE001 - a server error counts as no valid output
            obj, calls, err = None, 0, f"{type(ex).__name__}: {ex}"
        got = obj.model_dump(mode="json") if obj else {}
        right = {f: bool(obj) and got.get(f) == m["gold"][f] for f in FIELDS}
        rows.append({"id": m["id"], "lang": m["lang"], "valid": obj is not None, "first_try": obj is not None and
                     calls == 1, "calls": calls, **right, "all": all(right.values()), "got": got,
                     "error": err[:120]})
    seconds = time.perf_counter() - t0
    summary = {"overall": rates(rows)}
    for lang in ("en", "ar", "arabizi", "mixed"):
        summary[lang] = rates([r for r in rows if r["lang"] == lang])
    summary["tokens"] = {"calls": llm.LEDGER.calls, "input": llm.LEDGER.input_tokens,
                         "output": llm.LEDGER.output_tokens, "seconds": round(seconds, 1)}
    return summary, rows


def rates(rows: list[dict]) -> dict:
    n = len(rows)
    r = {"n": n}
    for k in ("valid", "first_try", *FIELDS, "all"):
        r[k] = round(sum(x[k] for x in rows) / n, 3)
    r["calls_per_message"] = round(sum(x["calls"] for x in rows) / n, 2)
    return r


def routing(msgs: list[dict]) -> dict:
    a = RefundAssistant()
    c = defaultdict(int)
    misses = []
    for m in msgs:
        masked, _ = D.mask_pii(m["text"])
        gold = m["gold"]["complaint_type"] in REFUND_TYPES and m["gold"]["route"] in a.status.routes
        got = a.is_refund_complaint(masked)
        c[("tp" if got else "fn") if gold else ("fp" if got else "tn")] += 1
        if got != gold:
            misses.append({"id": m["id"], "lang": m["lang"], "gold": gold, "routed": got, "text": masked})
    n = len(msgs)
    return {"n": n, **c, "accuracy": round((c["tp"] + c["tn"]) / n, 3),
            "recall": round(c["tp"] / max(1, c["tp"] + c["fn"]), 3),
            "precision": round(c["tp"] / max(1, c["tp"] + c["fp"]), 3), "misses": misses}


def main() -> None:
    msgs = D.messages()
    names = sys.argv[1:] or ["v0", "v1"]
    report = {"provider": llm.PROVIDER, "model": llm.MODEL, "reasoning_effort": llm.REASONING_EFFORT,
              "target_valid_rate": TARGET_VALID, "routing": routing(msgs), "extractors": {}, "rows": {}}
    print("routing", {k: v for k, v in report["routing"].items() if k != "misses"})
    for name in names:
        summary, rows = measure(name, msgs)
        report["extractors"][name], report["rows"][name] = summary, rows
        print(name, json.dumps(summary))
    (ROOT / "reports").mkdir(exist_ok=True)
    (ROOT / "reports" / "extraction.json").write_text(json.dumps(report, indent=1, ensure_ascii=False),
                                                      encoding="utf-8")


if __name__ == "__main__":
    main()
