"""Measure retrieval, answer quality, access control and latency.

Run after `python -m app.cli seed-demo`:   python -m eval.evaluate
"""
import json
import math
import statistics
from pathlib import Path

from pydantic import BaseModel, Field

from app.config import get_settings
from app.db import make_pool
from app.providers import format_sources, make_provider
from app.service import KnowledgeService
from app.users import get_user


class Judgement(BaseModel):
    faithfulness: int = Field(ge=1, le=5, description="Is every claim supported by the sources?")
    relevance: int = Field(ge=1, le=5, description="Does the answer address the question?")


JUDGE_PROMPT = ("You grade a RAG answer. Score faithfulness and relevance from 1 (bad) "
                "to 5 (excellent). Judge only against the given sources.")


def mean(values):
    return round(statistics.mean(values), 3) if values else None


def percentile(values, pct):
    ordered = sorted(values)
    return ordered[max(0, math.ceil(pct / 100 * len(ordered)) - 1)]


def main():
    settings = get_settings()
    provider = make_provider(settings)
    pool = make_pool(settings.database_url)
    service = KnowledgeService(pool, provider, settings)
    hits, ranks, correct, cites, refusals, faith, rel, latency = ([] for _ in range(8))
    leaks, rows = 0, []
    cases = Path(__file__).with_name("questions.jsonl").read_text().splitlines()
    try:
        for case in map(json.loads, filter(None, cases)):
            user = get_user(pool, case["user"])
            if not user:
                raise SystemExit("Demo users missing: run `python -m app.cli seed-demo`")
            passages = service.retrieve(case["question"], user)
            result = service.ask(case["question"], user)
            latency.append(result["latency_ms"])
            found = [p["filename"] for p in passages]
            cited = [s["filename"] for s in result["sources"]]
            if case.get("forbidden_doc") in found + cited:
                leaks += 1
            expected = case["expected_doc"]
            if expected is None:
                refusals.append(not result["answered"])
            else:
                hits.append(expected in found)
                ranks.append(1 / (found.index(expected) + 1) if expected in found else 0)
                cites.append(expected in cited)
                correct.append(case["expected_text"].lower() in result["answer"].lower())
                if settings.provider == "openai" and result["answered"]:
                    grade = provider.structured(
                        Judgement, JUDGE_PROMPT,
                        f"{format_sources(passages)}\n\nQuestion: {case['question']}"
                        f"\nAnswer: {result['answer']}")
                    faith.append(grade.faithfulness)
                    rel.append(grade.relevance)
            rows.append({**case, "answer": result["answer"], "cited": cited,
                         "latency_ms": result["latency_ms"]})
    finally:
        pool.close()

    summary = {
        "provider": settings.provider,
        "retrieval_hit_rate": mean(hits),
        "retrieval_mrr": mean(ranks),
        "citation_accuracy": mean(cites),
        "answer_contains_expected": mean(correct),
        "correct_refusal_rate": mean(refusals),
        "access_leaks": leaks,
        "faithfulness_1_to_5": mean(faith),
        "relevance_1_to_5": mean(rel),
        "latency_p50_ms": percentile(latency, 50),
        "latency_p95_ms": percentile(latency, 95),
    }
    print(json.dumps(summary, indent=2))
    Path("eval_report.json").write_text(
        json.dumps({"summary": summary, "cases": rows}, indent=2))


if __name__ == "__main__":
    main()
