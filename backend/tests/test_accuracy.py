"""Measure and report ranker performance on the fixed evaluation set."""

from __future__ import annotations

import csv
from pathlib import Path

from app.nlp.ranker import get_default_ranker

EVAL_SET = Path(__file__).with_name("eval_set.csv")


def _load_rows() -> list[dict[str, str]]:
    with EVAL_SET.open(encoding="utf-8", newline="") as eval_file:
        rows = list(csv.DictReader(eval_file))
    assert len(rows) == 120, "The evaluation set must contain 120 fixed examples."
    return rows


def _improvement_hint(query: str, expected_id: str, rank: int, score: float) -> str:
    if rank > 3:
        return f"Add distinctive query terms to {expected_id}'s keywords_en/keywords_hinglish and sample questions."
    if score < 0.45:
        return "Review its topic keywords and Hinglish mappings before changing confidence thresholds."
    return "Add this natural wording as a topic sample question to strengthen its top-1 ranking."


def test_top_three_accuracy_and_report_worst_queries(capsys) -> None:
    ranker = get_default_ranker()
    rows = _load_rows()
    results = []
    top1 = top3 = 0

    for row in rows:
        ranked = ranker.rank(row["query"], limit=3)
        ids = [item["topic_id"] for item in ranked]
        expected = row["expected_topic_id"]
        rank = ids.index(expected) + 1 if expected in ids else 99
        if rank == 1:
            top1 += 1
        if rank <= 3:
            top3 += 1
        expected_score = next((item["score"] for item in ranked if item["topic_id"] == expected), 0.0)
        results.append((rank, expected_score, row["query"], expected))

    top1_accuracy = top1 / len(rows)
    top3_accuracy = top3 / len(rows)
    print(f"Top-1 accuracy: {top1}/{len(rows)} = {top1_accuracy:.1%}")
    print(f"Top-3 accuracy: {top3}/{len(rows)} = {top3_accuracy:.1%}")
    print("10 worst-performing queries (rank 99 means expected topic missed top 3):")
    for rank, score, query, expected in sorted(results, key=lambda item: (-item[0], item[1]))[:10]:
        # ascii() escapes Hindi text so pytest can report results on Windows consoles.
        print(f"  rank={rank}, score={score:.3f}, expected={expected}, query={ascii(query)}")
        print(f"    Suggested fix: {_improvement_hint(query, expected, rank, score)}")

    assert top3_accuracy >= 0.90, "Top-3 accuracy must be at least 90% on the unchanged evaluation set."
