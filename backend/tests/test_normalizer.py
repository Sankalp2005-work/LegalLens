"""Focused tests for English, Hinglish and Hindi query cleanup."""

from app.nlp.normalizer import clean_text, normalize_text, normalize_tokens


def test_punctuation_emoji_and_whitespace_are_normalized() -> None:
    assert clean_text("  HELLO,   world!!! 😊 ") == "hello world"


def test_hinglish_terms_map_to_english_and_stop_words_are_removed() -> None:
    assert normalize_text("gaadi ki chabi thana me shikayat") == "vehicle key police station complaint"


def test_devanagari_letters_are_preserved() -> None:
    normalized = normalize_text("हेलमेट नहीं पहना, पुलिस ने चालान किया")
    assert "हेलमेट" in normalized
    assert "पुलिस" in normalized
    assert "चालान" in normalized


def test_stop_word_removal_can_be_disabled_for_context() -> None:
    assert normalize_tokens("rti kaise file kare", remove_stop_words=False) == ["rti", "how", "file", "do"]
