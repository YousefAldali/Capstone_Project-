"""grader.py: a model grader for the faithfulness of a grounded answer, and its check against human labels (Lab 4.2).

    uv run python grader.py          # grades data/eval/grader_labels.jsonl, writes reports/grader.json

A grader is only worth using once it agrees with people. data/eval/grader_labels.jsonl holds 30 answers labelled by
hand: 18 faithful, 6 with a wrong number, 6 with an unsupported addition. We grade each one twice (passage first, then
answer first, to see whether the order sways the model), and report agreement and Cohen's kappa with the labels.
A reply that cannot be parsed is counted as unparsed, never guessed.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

import darb as D  # noqa: E402
import llm  # noqa: E402

GRADER = ("You are a strict grader of faithfulness. An answer is faithful when every claim and every number in it "
          "appears in the passage. Anything the passage does not state, even if true elsewhere, makes it unfaithful. "
          'Reply with one JSON object and nothing else: {"verdict": "PASS" or "FAIL", "reason": "one sentence"}.')


def grade(passage: str, answer: str, order: str = "passage first") -> int | None:
    """1 for PASS, 0 for FAIL, None when the reply cannot be parsed."""
    user = (f"PASSAGE: {passage}\nANSWER: {answer}" if order == "passage first"
            else f"ANSWER: {answer}\nPASSAGE: {passage}")
    reply = llm.text(llm.complete([{"role": "system", "content": GRADER}, {"role": "user", "content": user}]))
    s, e = reply.find("{"), reply.rfind("}")
    try:
        verdict = json.loads(reply[s:e + 1])["verdict"].strip().upper()
    except (ValueError, KeyError, AttributeError):
        return None
    return {"PASS": 1, "FAIL": 0}.get(verdict)


def agreement(labels: list[int], verdicts: list[int | None]) -> dict:
    """Observed agreement and Cohen's kappa (agreement beyond chance) on the parsed verdicts."""
    pairs = [(lab, v) for lab, v in zip(labels, verdicts) if v is not None]
    n = len(pairs)
    po = sum(lab == v for lab, v in pairs) / n
    pl, pv = sum(lab for lab, _ in pairs) / n, sum(v for _, v in pairs) / n
    pe = pl * pv + (1 - pl) * (1 - pv)
    return {"n": n, "unparsed": len(labels) - n, "agreement": round(po, 3),
            "kappa": round((po - pe) / (1 - pe), 3) if pe < 1 else 0.0,
            "pass_pass": sum(lab == 1 and v == 1 for lab, v in pairs),
            "fail_fail": sum(lab == 0 and v == 0 for lab, v in pairs),
            "label_pass_grader_fail": sum(lab == 1 and v == 0 for lab, v in pairs),
            "label_fail_grader_pass": sum(lab == 0 and v == 1 for lab, v in pairs)}


def main() -> None:
    items = D.load_jsonl("eval/grader_labels.jsonl")
    labels = [x["label"] for x in items]
    llm.LEDGER.reset()
    report = {"provider": llm.PROVIDER, "model": llm.MODEL, "grader_prompt": GRADER}
    for order in ("passage first", "answer first"):
        verdicts = [grade(x["passage"], x["answer"], order) for x in items]
        a = agreement(labels, verdicts)
        a["per_kind"] = {k: f"{sum(v == lab for x, v, lab in zip(items, verdicts, labels) if x['kind'] == k)} of "
                            f"{sum(x['kind'] == k for x in items)}"
                         for k in ("faithful", "wrong_number", "unsupported_addition")}
        a["disagreements"] = [x["id"] for x, v, lab in zip(items, verdicts, labels) if v != lab]
        report[order] = a
        print(order, a)
    report["tokens"] = {"calls": llm.LEDGER.calls, "input": llm.LEDGER.input_tokens, "output": llm.LEDGER.output_tokens}
    (ROOT / "reports").mkdir(exist_ok=True)
    (ROOT / "reports" / "grader.json").write_text(json.dumps(report, indent=1, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()
