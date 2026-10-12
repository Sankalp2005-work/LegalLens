"""Rank curated topics with character n-grams and a fuzzy question score."""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

from rapidfuzz import fuzz
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from app.nlp.normalizer import normalize_text
from app.nlp.spellfix import SpellFixer, build_vocabulary

KNOWLEDGE_BASE_PATH = Path(__file__).resolve().parents[1] / "data" / "knowledge_base.json"
COSINE_WEIGHT = 0.7
FUZZY_WEIGHT = 0.3


def load_knowledge_base(path: Path = KNOWLEDGE_BASE_PATH) -> list[dict[str, Any]]:
    """Read and validate the top-level list in the curated JSON file."""
    with path.open("r", encoding="utf-8") as knowledge_file:
        topics = json.load(knowledge_file)
    if not isinstance(topics, list) or not all(isinstance(topic, dict) for topic in topics):
        raise ValueError(f"Knowledge base must contain a JSON list of topic objects: {path}")
    return topics


def _topic_search_text(topic: dict[str, Any]) -> str:
    """Combine each topic's titles, keywords and sample questions."""
    parts: list[str] = []
    for field in ("category", "title_en", "title_hi", "keywords_en", "keywords_hinglish", "sample_questions"):
        value = topic.get(field, [])
        values = [value] if isinstance(value, str) else value if isinstance(value, list) else []
        for part in values:
            if isinstance(part, str) and part.strip():
                parts.extend((part, normalize_text(part, remove_stop_words=False)))
    return " ".join(parts)


class TopicRanker:
    """Build once, then rank query text against the curated topic collection."""

    def __init__(self, knowledge_base: list[dict[str, Any]]) -> None:
        if not knowledge_base:
            raise ValueError("The knowledge base must contain at least one topic")
        self.knowledge_base = knowledge_base
        self.documents = [_topic_search_text(topic) for topic in knowledge_base]
        self.vectorizer = TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 4))
        self.topic_vectors = self.vectorizer.fit_transform(self.documents)
        self.spell_fixer = SpellFixer(build_vocabulary(knowledge_base))

    @classmethod
    def from_file(cls, path: Path = KNOWLEDGE_BASE_PATH) -> "TopicRanker":
        """Create a ranker from the supplied file or the bundled knowledge base."""
        return cls(load_knowledge_base(path))

    def rank(self, query: str, limit: int = 3) -> list[dict[str, Any]]:
        """Return up to ``limit`` topics ordered by blended similarity score."""
        normalized_query = normalize_text(query)
        if not normalized_query:
            return []

        tokens = normalized_query.split()
        corrected_tokens, was_corrected = self.spell_fixer.correct_tokens(tokens)
        corrected_query = normalize_text(" ".join(corrected_tokens))
        query_vector = self.vectorizer.transform([corrected_query])
        cosine_scores = cosine_similarity(query_vector, self.topic_vectors)[0]

        ranked: list[dict[str, Any]] = []
        for index, topic in enumerate(self.knowledge_base):
            sample_questions = topic.get("sample_questions", [])
            if not isinstance(sample_questions, list):
                sample_questions = []
            normalized_samples = [normalize_text(text) for text in sample_questions if isinstance(text, str)]
            fuzzy_score = max(
                (fuzz.token_set_ratio(corrected_query, sample, processor=None) / 100 for sample in normalized_samples),
                default=0.0,
            )
            cosine_score = float(cosine_scores[index])
            score = COSINE_WEIGHT * cosine_score + FUZZY_WEIGHT * fuzzy_score
            ranked.append(
                {
                    "topic_id": topic.get("id"),
                    "topic": topic,
                    "score": round(score, 6),
                    "cosine_similarity": round(cosine_score, 6),
                    "fuzzy_score": round(fuzzy_score, 6),
                    "corrected_query": corrected_query if was_corrected else None,
                    "corrected": was_corrected,
                }
            )

        ranked.sort(key=lambda result: result["score"], reverse=True)
        return ranked[: max(0, limit)]


@lru_cache(maxsize=1)
def get_default_ranker() -> TopicRanker:
    """Load and vectorize the bundled knowledge base only once per process."""
    return TopicRanker.from_file()
