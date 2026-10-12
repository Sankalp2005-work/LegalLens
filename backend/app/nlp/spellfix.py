"""Small, vocabulary-based typo correction for knowledge-base searches."""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from typing import Any

from rapidfuzz import fuzz, process

from app.nlp.normalizer import clean_text, normalize_tokens

DEFAULT_SCORE_CUTOFF = 80
MIN_TOKEN_LENGTH = 3


def _texts_from_topic(topic: dict[str, Any]) -> Iterable[str]:
    """Yield only the question and topic text used to build the vocabulary."""
    for field in ("title_en", "title_hi", "keywords_en", "keywords_hinglish", "sample_questions"):
        value = topic.get(field, [])
        if isinstance(value, str):
            yield value
        elif isinstance(value, list):
            yield from (item for item in value if isinstance(item, str))


def build_vocabulary(knowledge_base: Sequence[dict[str, Any]]) -> set[str]:
    """Build a deterministic searchable vocabulary from all KB topic text."""
    vocabulary: set[str] = set()
    for topic in knowledge_base:
        for text in _texts_from_topic(topic):
            # Keep original spelling variants as well as their normalized forms.
            vocabulary.update(token for token in clean_text(text).split() if len(token) >= MIN_TOKEN_LENGTH)
            vocabulary.update(token for token in normalize_tokens(text, remove_stop_words=False) if len(token) >= MIN_TOKEN_LENGTH)
    return vocabulary


class SpellFixer:
    """Correct a token only when a KB term is a sufficiently close match."""

    def __init__(self, vocabulary: Iterable[str], score_cutoff: int = DEFAULT_SCORE_CUTOFF) -> None:
        self.vocabulary = tuple(sorted({word.casefold() for word in vocabulary if word}))
        self.score_cutoff = score_cutoff

    def correct_tokens(self, tokens: Sequence[str]) -> tuple[list[str], bool]:
        """Return corrected tokens and whether any token was changed."""
        corrected: list[str] = []
        changed = False
        for token in tokens:
            word = token.casefold()
            if len(word) < MIN_TOKEN_LENGTH or word in self.vocabulary or not self.vocabulary:
                corrected.append(word)
                continue

            match = process.extractOne(
                word,
                self.vocabulary,
                scorer=fuzz.WRatio,
                score_cutoff=self.score_cutoff,
            )
            replacement = match[0] if match else word
            corrected.append(replacement)
            changed = changed or replacement != word
        return corrected, changed


def correct_tokens(
    tokens: Sequence[str],
    vocabulary: Iterable[str],
    *,
    score_cutoff: int = DEFAULT_SCORE_CUTOFF,
) -> tuple[list[str], bool]:
    """Convenience function for callers that do not need a reusable fixer."""
    return SpellFixer(vocabulary, score_cutoff).correct_tokens(tokens)
