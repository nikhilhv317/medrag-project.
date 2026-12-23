"""DSPy (GEPA) tuning of the answer instructions. TRAINING articles only; validation decides afterwards.

The program is the real answer call: a small DSPy adapter sends exactly the pipeline's messages, so the tuned
text can replace `answer.SYSTEM` unchanged. A larger remote model (the evaluation judge's) proposes new wordings;
it sees public COVID-QA text only. Scoring is plain code, so the judge never shapes the prompt.
"""
import json
import os
import random
import sys

import dspy

from arag import answer, data, metrics
from arag.config import JUDGE_MODEL, JUDGE_URL, REPORTS, SEED
from arag.retrieve import to_parents

OUT = REPORTS / "dspy"
N_TRAIN, N_DEV, BUDGET = 40, 50, int(sys.argv[1]) if len(sys.argv) > 1 else 600


class PipelineAdapter(dspy.Adapter):
    def __call__(self, lm, lm_kwargs, signature, demos, inputs):
        d = answer.chat(signature.instructions, inputs["prompt"], answer.SCHEMA)
        return [{"found": bool(d.get("found")), "quotes": d.get("quotes") or [], "answer": d.get("answer") or ""}]


class Answer(dspy.Signature):
    prompt: str = dspy.InputField()
    found: bool = dspy.OutputField()
    quotes: list = dspy.OutputField()
    answer: str = dspy.OutputField()


def examples():
    _, qs = data.load()
    q = qs[(qs.dataset == "covidqa") & (qs.split == "train")].reset_index(drop=True)
    idx = random.Random(SEED).sample(range(len(q)), N_TRAIN + N_DEV)
    q = q.iloc[idx].reset_index(drop=True)
    hide = [i % 10 < 3 for i in range(len(q))]  # 3 in 10: source article hidden, so the right reply is a refusal
    retr, chunks, ptext = answer.resources()
    rows, _ = retr.search_batch(q.question.tolist(), "covidqa",
                                exclude=[set(g) if h else set() for g, h in zip(q.gold_doc_ids, hide)])
    out = []
    for r, x in zip(rows, q.itertuples()):
        ps = [{"n": i + 1, "parent_id": p, "text": ptext[p]} for i, p in enumerate(to_parents(r, chunks, answer.MAX_PASSAGES))]
        has = answer._norm(x.answer) in " ".join(answer._norm(p["text"]) for p in ps)
        out.append(dspy.Example(prompt=answer.prompt(x.question, ps), question=x.question, passages=ps,
                                gold=x.answer, has=has).with_inputs("prompt"))
    return out[:N_TRAIN], out[N_TRAIN:]


def metric(gold, pred, trace=None, pred_name=None, pred_trace=None):
    d = {"found": pred.found, "quotes": [dict(q) for q in pred.quotes if isinstance(q, dict)], "answer": pred.answer}
    probs = answer.verify(d, gold.passages, gold.question)
    right = metrics.answer_recall(pred.answer, gold.gold) >= 0.5 or metrics.f1(pred.answer, gold.gold) >= 0.4
    if gold.has:
        if not probs:
            s, f = (1.0, "Correct and properly quoted.") if right else (
                0.0, f"Wrong or incomplete. Expert answer: {gold.gold}")
        elif not d["found"]:
            s, f = 0.0, f"Refused, but the sources contain the answer: {gold.gold}"
        else:
            s, f = 0.1, f"Rejected by the automatic check: {'; '.join(probs)}. Expert answer: {gold.gold}"
    elif probs:
        s, f = 1.0, "Correctly gave no usable answer: the sources do not contain it."
    else:
        s, f = (1.0, "Correct.") if right else (
            0.0, "The sources do not answer this exact question. It should have set found to false.")
    return dspy.Prediction(score=s, feedback=f)


if __name__ == "__main__":
    train, dev = examples()
    print("evidence present:", sum(e.has for e in train), "/", len(train), sum(e.has for e in dev), "/", len(dev), flush=True)
    dspy.configure(lm=dspy.LM("openai/unused", api_key="unused"), adapter=PipelineAdapter())
    writer = dspy.LM("openai/" + JUDGE_MODEL, api_base=JUDGE_URL, api_key=os.environ["NVIDIA_API_KEY"],
                     temperature=0.7, max_tokens=3000, num_retries=6)
    with dspy.context(adapter=dspy.ChatAdapter()):
        assert writer("Reply with the word ready.")
    prog = dspy.Predict(Answer.with_instructions(answer.SYSTEM))
    opt = dspy.GEPA(metric=metric, max_metric_calls=BUDGET, reflection_lm=writer, reflection_minibatch_size=4,
                    num_threads=1, track_stats=True, seed=SEED)
    best = opt.compile(prog, trainset=train, valset=dev)
    res = best.detailed_results
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "instruction.txt").write_text(best.signature.instructions, encoding="utf-8")
    (OUT / "scores.json").write_text(json.dumps({"dev_scores": res.val_aggregate_scores, "metric_calls": res.total_metric_calls}, indent=1))
    print("dev scores (first = original):", res.val_aggregate_scores, flush=True)
    print(best.signature.instructions)
