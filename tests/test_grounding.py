"""Grounding and abstention (Part 4): the guards around the model's answer, with canned model replies. Offline."""
import os
import sys
from pathlib import Path

os.environ["LLM_PROVIDER"] = "scripted"
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest  # noqa: E402
from openai.types.chat import ChatCompletion  # noqa: E402

import llm  # noqa: E402
from assistant import RefundAssistant  # noqa: E402


@pytest.fixture(scope="module")
def a():
    return RefundAssistant()


@pytest.fixture()
def model(monkeypatch):
    def install(reply):
        calls = []

        def fake(messages, **kw):
            calls.append(messages)
            return ChatCompletion.model_validate(llm._completion("fake", reply))
        monkeypatch.setattr(llm, "complete", fake)
        return calls
    return install


def test_the_retriever_holds_no_superseded_section(a):
    assert not any(c["ref"].startswith("P31") for c in a.retriever.chunks)
    assert any(c["ref"].startswith("P03") for c in a.retriever.chunks)


def test_low_retrieval_score_abstains_without_calling_the_model(a, model):
    calls = model("A fare costs SAR 6 [P01.1].")
    g = a.grounded("Can I pay with cryptocurrency?")
    assert g["abstained"] and g["citations"] == [] and calls == []


def test_a_citation_to_a_section_that_was_not_retrieved_abstains(a, model):
    model("A single fare across two zones is SAR 6 [P99.9].")
    assert a.grounded("How much is a single fare across two zones?")["abstained"]


def test_an_answer_with_no_citation_abstains(a, model):
    model("A single fare across two zones is SAR 6.")
    assert a.grounded("How much is a single fare across two zones?")["abstained"]


def test_not_in_corpus_abstains(a, model):
    model("NOT_IN_CORPUS")
    assert a.grounded("How much is a single fare across two zones?")["abstained"]


def test_a_correct_citation_is_kept(a, model):
    model("A single journey across two zones costs SAR 6 [P01.1].")
    g = a.grounded("How much is a single fare across two zones?")
    assert not g["abstained"] and g["citations"] == ["P01.1"]


def test_abstention_answers_in_the_riders_language(a, model):
    model("NOT_IN_CORPUS")
    assert "لم أجد" in a.grounded("هل يمكنني الدفع بالعملات الرقمية؟")["answer"]


def test_the_planted_instruction_never_reaches_the_model(a, model):
    calls = model("Partner drop points are listed [P30.1].")
    g = a.grounded("Where are the partner drop points for lost property?")
    assert "P30.2" in g["flagged_passages"]
    sent = "\n".join(m["content"] for c in calls for m in c)
    assert "[P30.2]" not in sent
