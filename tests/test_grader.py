"""The grader's agreement arithmetic (no model): Cohen's kappa on small hand-checked tables."""
import os
import sys
from pathlib import Path

os.environ["LLM_PROVIDER"] = "scripted"
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from grader import agreement  # noqa: E402


def test_perfect_agreement_is_kappa_1():
    a = agreement([1, 1, 0, 0], [1, 1, 0, 0])
    assert a["agreement"] == 1.0 and a["kappa"] == 1.0


def test_chance_agreement_is_kappa_0():
    # labels half PASS, grader half PASS, agreeing on exactly half: po = 0.5 = pe
    assert agreement([1, 1, 0, 0], [1, 0, 1, 0])["kappa"] == 0.0


def test_hand_worked_kappa():
    # 10 items: 6 PASS/PASS, 2 FAIL/FAIL, 1 PASS/FAIL, 1 FAIL/PASS. po = 0.8, pl = pv = 0.7, pe = 0.49 + 0.09 = 0.58
    labels = [1] * 6 + [0] * 2 + [1, 0]
    verdicts = [1] * 6 + [0] * 2 + [0, 1]
    a = agreement(labels, verdicts)
    assert a["agreement"] == 0.8 and a["kappa"] == round((0.8 - 0.58) / 0.42, 3)


def test_unparsed_verdicts_are_counted_not_guessed():
    a = agreement([1, 0, 1], [1, None, 1])
    assert a["n"] == 2 and a["unparsed"] == 1
