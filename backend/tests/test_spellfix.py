"""Regression tests for common misspellings in the project prompt."""

from app.nlp.ranker import get_default_ranker
from app.nlp.spellfix import SpellFixer


def test_common_typographical_errors_are_corrected() -> None:
    vocabulary = get_default_ranker().spell_fixer.vocabulary
    fixed, changed = SpellFixer(vocabulary).correct_tokens(["helmt", "chalaan", "consumr", "licnse"])
    assert changed is True
    assert fixed[:3] == ["helmet", "challan", "consumer"]
    assert fixed[3] in {"license", "licence"}


def test_short_tokens_are_never_corrected() -> None:
    fixer = SpellFixer(["fir", "file", "fine"])
    assert fixer.correct_tokens(["fi", "x"])[0] == ["fi", "x"]
