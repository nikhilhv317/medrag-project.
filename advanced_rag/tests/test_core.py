"""Offline tests: no GPU, no Qdrant, no LLM."""
import pandas as pd
import pytest

from arag import chunking, metrics
from arag import answer
from arag.answer import verify
from arag.data import _find_span, clean_text
from arag.retrieve import rrf


def test_clean_text_removes_invisible_and_keeps_paragraphs():
    s = "Fever\u200b was   common.\u00a0Cough too.\r\n\r\n\r\n\r\nNext para."
    assert clean_text(s) == "Fever was common. Cough too.\n\nNext para."


def test_find_span_picks_occurrence_nearest_hint():
    text = "x 5.1 days y " * 3
    s, e = _find_span(text, "5.1 days", 0.9)
    assert text[s:e] == "5.1 days" and s > len(text) / 2


def test_chunks_trace_back_to_exact_source_text():
    docs = pd.DataFrame([dict(doc_id="d1", dataset="covidqa", title="T", license="", url="",
                              text=("Sentence number %d is here. " * 40 % tuple(range(40))) + "\n\n" +
                                   ("Second part %d. " * 300 % tuple(range(300))))])
    for strategy in ("recursive", "parent"):
        c, p = chunking.build(docs, strategy)
        t = docs.text[0]
        assert all(t[r.start:r.end] == r.text for r in c.itertuples())
        assert set(c.parent_id) <= set(p.parent_id)
        assert all(r.search_text.startswith("T\n") for r in c.itertuples())
    c, p = chunking.build(docs, "parent")
    assert len(p) < len(c)  # several children per parent


def test_rrf_rewards_agreement():
    fused = [i for i, _ in rrf([(1.0, [1, 2, 3]), (1.0, [2, 9, 1])], k=60)]
    assert fused[0] == 2


def test_verify_accepts_exact_quotes_and_spacing_only():
    p = [{"n": 1, "text": "The median incubation period was 5.1 days [12] ."}]
    ok = {"found": True, "quotes": [{"source": 1, "text": "median incubation period was 5.1 days [12]."}],
          "answer": "5.1 days"}
    assert verify(ok, p) == []


def test_verify_rejects_changed_words_unquoted_numbers_and_refusals():
    p = [{"n": 1, "text": "The median incubation period was 5.1 days."}]
    assert verify({"found": True, "quotes": [{"source": 1, "text": "incubation lasted 5.1 days"}],
                   "answer": "5.1 days"}, p)
    assert verify({"found": True, "quotes": [{"source": 1, "text": "median incubation period"}],
                   "answer": "6.4 days"}, p)
    assert verify({"found": False, "quotes": [], "answer": ""}, p) == ["model said not found"]


def test_verify_fixes_a_wrong_source_number_only_when_unambiguous():
    p = [{"n": 1, "text": "Alpha text."}, {"n": 2, "text": "Fever was common."}]
    d = {"found": True, "quotes": [{"source": 1, "text": "Fever was common."}], "answer": "fever"}
    assert verify(d, p) == [] and d["quotes"][0]["source"] == 2


def test_verify_fixes_a_nonexistent_source_number_and_allows_question_numbers():
    p = [{"n": 1, "text": "The E and RdRp genes were targeted."}]
    d = {"found": True, "quotes": [{"source": 2, "text": "E and RdRp genes were targeted"}],
         "answer": "E and RdRp genes"}
    assert verify(d, p) == [] and d["quotes"][0]["source"] == 1
    d = {"found": True, "quotes": [{"source": 1, "text": "E and RdRp genes"}], "answer": "E and RdRp in 2019-nCoV"}
    assert verify(d, p, "Which genes are targeted in 2019-nCoV?") == []
    assert verify(d, p, "Which genes are targeted in 201-nCoV?")  # whole numbers only


def test_verify_ignores_wrapping_quote_marks_and_empty_extra_quotes():
    p = [{"n": 1, "text": "The HA protein binds sialic acid."}]
    d = {"found": True, "answer": "sialic acid",
         "quotes": [{"source": 1, "text": '"The HA protein binds sialic acid."'}, {"source": 1, "text": ""}]}
    assert verify(d, p) == [] and len(d["quotes"]) == 1
    assert verify({"found": True, "answer": "x", "quotes": [{"source": 1, "text": " "}]}, p) == ["no quotes"]

def test_repair_round_sends_problems_back_and_rechecks(monkeypatch):
    p = [{"n": 1, "text": "Fever was common."}]
    replies = [{"found": True, "quotes": [], "answer": "fever"},
               {"found": True, "quotes": [{"source": 1, "text": "Fever was common."}], "answer": "fever"}]
    seen = []
    monkeypatch.setattr(answer, "chat", lambda system, user, schema, **k: (seen.append(user), replies[len(seen) - 1])[1])
    d, probs, calls = answer.generate_checked("What was common?", p, repair=True)
    assert probs == [] and calls == 2 and "no quotes" in seen[1]
    seen.clear()
    monkeypatch.setattr(answer, "chat", lambda *a, **k: {"found": False, "quotes": [], "answer": ""})
    assert answer.generate_checked("q", p, repair=True)[2] == 1  # "not found" is not repaired


def test_metrics():
    assert metrics.ndcg(["a", "b"], {"b": 1.0}) < 1.0
    assert metrics.ndcg(["b", "a"], {"b": 1.0}) == 1.0
    assert metrics.recall(["a", "b", "c"], {"a", "z"}, k=2) == 0.5
    assert metrics.mrr(["x", "a"], {"a"}) == 0.5
    assert metrics.f1("5.1 days", "about 5.1 days") == 0.8
    assert metrics.exact_match("The 5.1 days.", "5.1 days") == 1.0


def test_relevance_check_refuses_off_topic_quotes_and_unclear_replies(monkeypatch):
    p = [{"n": 1, "text": "DNA fragmentation was seen."}]
    good = {"found": True, "quotes": [{"source": 1, "text": "DNA fragmentation"}], "answer": "DNA fragmentation"}
    for reply, expected in (({"answers_it": True}, []), ({"answers_it": False}, [answer.OFF_TOPIC]), ({}, [answer.OFF_TOPIC])):
        monkeypatch.setattr(answer, "chat", lambda system, *a, **k: reply if system == answer.RELEVANCE else dict(good))
        assert answer.generate_checked("Which morphological changes?", p, relevance=True)[1:] == (expected, 2)


def test_rewrite_keeps_best_first_passages():
    assert answer.merge_passages(list("abcde"), list("xaydz")) == list("abcxy")
    assert answer.merge_passages(list("abcde"), list("edcba")) == list("abcde")  # nothing new: keep all


def test_llm_cache_reuses_identical_calls_only(monkeypatch, tmp_path):
    calls = []
    monkeypatch.setattr(answer, "_chat", lambda *a: calls.append(a) or {"n": len(calls)})
    monkeypatch.setenv("ARAG_LLM_CACHE", str(tmp_path))
    assert answer.chat("s", "u", {}) == answer.chat("s", "u", {}) == {"n": 1}
    assert answer.chat("s", "other", {}) == {"n": 2}


def test_context_changes_search_text_only_and_needs_every_chunk():
    from arag import context
    c = pd.DataFrame([dict(chunk_id="a", dataset="covidqa", text="It spreads.", search_text="Title\nIt spreads."),
                      dict(chunk_id="b", dataset="bioasq", text="x", search_text="x")])
    out = context.apply(c, {"a": "About MERS."})
    assert out.search_text.tolist() == ["Title\nAbout MERS.\nIt spreads."] and out.text.tolist() == ["It spreads."]
    with pytest.raises(ValueError):
        context.apply(c, {})


def test_web_answer_shape_and_input_limits(monkeypatch):
    from fastapi.testclient import TestClient

    from arag import web
    monkeypatch.setattr(web, "graph", lambda: None)
    monkeypatch.setattr(web, "warm_up", lambda: None)
    monkeypatch.setattr(web, "library", lambda: ({"d#p0": "Some text."}, {"d": {"title": "T", "url": ""}}))
    monkeypatch.setattr(web.answer, "ask", lambda q, ds, graph=None: {
        "found": True, "answer": "A", "quotes": [{"parent_id": "d#p0", "text": "Some"}], "passages": ["d#p0"]})
    c = TestClient(web.app)
    r = c.post("/api/ask", json={"question": "What is it?"}).json()
    assert r["passages"][0]["cited"] and r["passages"][0]["title"] == "T"
    assert c.post("/api/ask", json={"question": "x" * 501}).status_code == 422
    assert c.post("/api/ask", json={"question": "What?", "dataset": "other"}).status_code == 422
    assert c.get("/", headers={"host": "evil.example"}).status_code == 400

    def boom(*a, **k):
        raise RuntimeError("secret detail")
    monkeypatch.setattr(web.answer, "ask", boom)
    r = c.post("/api/ask", json={"question": "What is it?"})
    assert r.status_code == 503 and "secret" not in r.text and not web.gpu.locked()
