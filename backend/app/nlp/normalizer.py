"""Normalize English, Hinglish and Hindi text for Legal Lens search."""

from __future__ import annotations

import json
import unicodedata
from functools import lru_cache
from pathlib import Path

MAP_PATH = Path(__file__).with_name("hinglish_map.json")

# Keep question and relationship words out of the search text. Negation words
# such as "not" are deliberately retained because they can change meaning.
STOP_WORDS = frozenset(
    "a an the this that these those am is are was were be been being do does did "
    "have has had can could should would will shall may might must i me my we our "
    "you your he she it they them their what which who whom whose where when why "
    "of at by for from with about into onto over under and or but then than as "
    "to in on up down out off after before again further once here there all any "
    "both each few more most other some such no nor only own same so too very "
    "s t d ll m re ve y don don’t doesn doesn’t didn didn’t isn isn’t aren aren’t "
    "wasn wasn’t weren weren’t hasn hasn’t haven haven’t wouldn wouldn’t shouldn "
    "shouldn’t couldn couldn’t won won’t wouldn wouldn’t ka ki ke ko se mein me "
    "par pe tak aur ya toh to bhi hi hain hai ho tha thi the hun hu houn hainy "
    "kaun sa si wale wali walo wala ne na".split()
)


@lru_cache(maxsize=1)
def load_hinglish_map() -> dict[str, str]:
    """Load the editable word-to-English-token map once from JSON."""
    with MAP_PATH.open("r", encoding="utf-8") as map_file:
        raw_map = json.load(map_file)
    return {str(word).casefold(): str(token).casefold() for word, token in raw_map.items()}


def clean_text(text: str) -> str:
    """Lowercase text and replace punctuation, symbols and emoji with spaces.

    Unicode letters and marks are retained, so Devanagari words remain intact.
    """
    normalized = unicodedata.normalize("NFKC", text).casefold()
    cleaned_chars = []
    for char in normalized:
        category = unicodedata.category(char)
        if char.isspace() or category[0] in {"L", "M", "N"}:
            cleaned_chars.append(char)
        else:
            cleaned_chars.append(" ")
    return " ".join("".join(cleaned_chars).split())


def normalize_tokens(text: str, *, remove_stop_words: bool = True) -> list[str]:
    """Return clean tokens, translating known Hinglish terms to English."""
    word_map = load_hinglish_map()
    tokens: list[str] = []
    for token in clean_text(text).split():
        mapped = word_map.get(token, token)
        # A map value may contain more than one token, for example "police station".
        for mapped_token in clean_text(mapped).split():
            if not remove_stop_words or mapped_token not in STOP_WORDS:
                tokens.append(mapped_token)
    return tokens


def normalize_text(text: str, *, remove_stop_words: bool = True) -> str:
    """Return normalized text as a space-separated string."""
    return " ".join(normalize_tokens(text, remove_stop_words=remove_stop_words))
