"""LLM judge (NVIDIA Nemotron 120B through the OpenAI-compatible API). Evaluation only: it sees public
test data, never patient data. Thinking is switched off (one-word verdicts need no reasoning trace)."""
import json
import os
import time

from openai import OpenAI, RateLimitError, APIError

from arag.config import JUDGE_MODEL, JUDGE_URL

CORRECTNESS = """You grade a system's answer against an expert's answer to a biomedical question.
correct = it states the expert's key facts and nothing that contradicts them (extra correct detail is fine)
partial = it states some of the key facts, misses others, and contradicts nothing
wrong   = it contradicts the expert answer, or answers a different question
Reply only JSON: {"verdict": "correct|partial|wrong", "reason": "<10 words>"}"""

SUPPORT = """Decide whether the quoted evidence actually answers this specific question (not a related one),
and whether the system's answer says only what the quotes say.
Reply only JSON: {"verdict": "supported|unsupported", "reason": "<10 words>"}"""


class Judge:
    def __init__(self, model: str = JUDGE_MODEL):
        self.client = OpenAI(base_url=JUDGE_URL, api_key=os.environ["NVIDIA_API_KEY"], timeout=120)
        self.model = model

    def _ask(self, system: str, user: str) -> dict:
        for attempt in range(6):
            try:
                r = self.client.chat.completions.create(
                    model=self.model, temperature=0, max_tokens=120,
                    messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
                    extra_body={"chat_template_kwargs": {"enable_thinking": False}})
                text = (r.choices[0].message.content or "").strip()
                start, end = text.find("{"), text.rfind("}")
                return json.loads(text[start:end + 1])
            except (RateLimitError, APIError, json.JSONDecodeError, ValueError):
                time.sleep(5 * 2 ** attempt)
        return {"verdict": "error", "reason": "judge failed"}

    def correctness(self, question: str, gold: str, answer: str) -> dict:
        return self._ask(CORRECTNESS, f"Question: {question}\nExpert answer: {gold}\nSystem answer: {answer}")

    def support(self, question: str, quotes: list[str], answer: str) -> dict:
        q = "\n".join(f"- {x}" for x in quotes)
        return self._ask(SUPPORT, f"Question: {question}\nQuotes:\n{q}\nSystem answer: {answer}")
