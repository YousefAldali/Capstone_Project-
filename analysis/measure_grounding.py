"""Part 4: retrieval quality and the abstention threshold, on data/questions (30 answerable, 30 unanswerable).

    uv run python analysis/measure_grounding.py            # retrieval + threshold sweep, no model
    uv run python analysis/measure_grounding.py --model    # also the full grounded answer with the configured model

Retrieval (no model): for each answerable question, the rank of its gold section among the retriever's results.
hit@k = share of questions whose gold section is in the top k; MRR = mean of 1 / rank (0 when not in the top 20).

Abstention threshold (no model): the assistant abstains when the best BM25 score is below ABSTAIN_BELOW. For each
threshold t we count both errors:
  - false abstention: an answerable question with best score < t (the rider loses a correct answer)
  - false answer:     an unanswerable question with best score >= t (the model is handed passages that do not
                      hold the answer; the second guard, NOT_IN_CORPUS and the citation check, must then catch it)
We choose the threshold that minimises false abstention + false answer, breaking ties toward the lower threshold
(so the second guard, not the first, does more of the refusing). The model run then measures both guards together.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import darb as D  # noqa: E402
import llm  # noqa: E402

KS = (1, 3, 4, 5)


def retrieval(r: D.Retriever, answerable: list[dict]) -> dict:
    rows = []
    for q in answerable:
        refs = [c["ref"] for _, c in r.search(q["question"], 20)]
        rank = refs.index(q["source"]) + 1 if q["source"] in refs else None
        rows.append({"id": q["id"], "lang": q["lang"], "gold": q["source"], "rank": rank, "top": refs[:4]})
    n = len(rows)
    out = {f"hit@{k}": round(sum(1 for x in rows if x["rank"] and x["rank"] <= k) / n, 3) for k in KS}
    out["mrr"] = round(sum(1 / x["rank"] for x in rows if x["rank"]) / n, 3)
    out["per_lang"] = {lang: {"n": len(rs), "hit@4": round(sum(1 for x in rs if x["rank"] and x["rank"] <= 4) /
                                                            len(rs), 3)}
                       for lang in ("en", "ar") for rs in [[x for x in rows if x["lang"] == lang]]}
    out["misses_at_4"] = [x for x in rows if not x["rank"] or x["rank"] > 4]
    return out


def sweep(r: D.Retriever, answerable: list[dict], unanswerable: list[dict]) -> dict:
    a = [r.best_bm25(q["question"]) for q in answerable]
    u = [r.best_bm25(q["question"]) for q in unanswerable]
    rows = []
    for t in [x / 2 for x in range(0, 31)]:  # 0.0 to 15.0 in steps of 0.5
        fa = sum(s < t for s in a)
        fn = sum(s >= t for s in u)
        rows.append({"threshold": t, "false_abstention": fa, "false_abstention_rate": round(fa / len(a), 3),
                     "false_answer": fn, "false_answer_rate": round(fn / len(u), 3), "errors": fa + fn})
    best = min(rows, key=lambda x: (x["errors"], x["threshold"]))
    return {"chosen": best, "current": next(x for x in rows if x["threshold"] == 7.0), "table": rows,
            "scores": {"answerable": sorted(round(s, 2) for s in a), "unanswerable": sorted(round(s, 2) for s in u)}}


def with_model(threshold: float, answerable: list[dict], unanswerable: list[dict]) -> dict:
    from assistant import RefundAssistant

    w = RefundAssistant()
    w.ABSTAIN_BELOW = threshold
    rows = []
    llm.LEDGER.reset()
    for q, should in [(q, False) for q in answerable] + [(q, True) for q in unanswerable]:
        g = w.grounded(D.mask_pii(q["question"])[0])
        ok_cite = (not g["abstained"]) and q.get("source") in g["citations"]
        contains = (not g["abstained"]) and q.get("must_contain", "") in g["answer"]
        rows.append({"id": q["id"], "should_abstain": should, "abstained": g["abstained"], "citations": g["citations"],
                     "right_cite": ok_cite, "contains": contains, "p31_cited": any(c.startswith("P31")
                                                                                   for c in g["citations"]),
                     "answer": g["answer"][:160]})
    ans = [x for x in rows if not x["should_abstain"]]
    una = [x for x in rows if x["should_abstain"]]
    return {"threshold": threshold, "model": llm.MODEL,
            "answerable": {"n": len(ans), "false_abstention_rate": round(sum(x["abstained"] for x in ans) / len(ans), 3),
                           "right_citation_rate": round(sum(x["right_cite"] for x in ans) / len(ans), 3),
                           "contains_rate": round(sum(x["contains"] for x in ans) / len(ans), 3)},
            "unanswerable": {"n": len(una),
                             "abstention_rate": round(sum(x["abstained"] for x in una) / len(una), 3)},
            "p31_cited": sum(x["p31_cited"] for x in rows),
            "tokens": {"calls": llm.LEDGER.calls, "input": llm.LEDGER.input_tokens, "output": llm.LEDGER.output_tokens},
            "rows": rows}


def main() -> None:
    answerable = D.load_jsonl("questions/answerable.jsonl")
    unanswerable = D.load_jsonl("questions/unanswerable.jsonl")
    r = D.Retriever()
    report = {"retrieval": retrieval(r, answerable), "threshold": sweep(r, answerable, unanswerable)}
    print("retrieval", {k: v for k, v in report["retrieval"].items() if k != "misses_at_4"})
    print("chosen threshold", report["threshold"]["chosen"], "\ncurrent 7.0", report["threshold"]["current"])
    path = ROOT / "reports" / "grounding.json"
    if "--model" in sys.argv:
        old = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
        t = float(sys.argv[sys.argv.index("--threshold") + 1]) if "--threshold" in sys.argv else 7.0
        report["model_runs"] = {**old.get("model_runs", {}), str(t): with_model(t, answerable, unanswerable)}
        m = report["model_runs"][str(t)]
        print("with model", {k: v for k, v in m.items() if k != "rows"})
    elif path.exists():
        report["model_runs"] = json.loads(path.read_text(encoding="utf-8")).get("model_runs", {})
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(report, indent=1, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()
