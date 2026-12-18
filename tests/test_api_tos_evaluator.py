import pytest

from core.analyzers.api_tos_evaluator import analyze
from core.ast.tree_sitter_engine import parse_source
from core.findings import EvidenceFile


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("scrape('https://maps.googleapis.com/places?key=veryPrivate')", "maps-scrape"),
        ("cache.put(key, fetch('https://maps.google.com/map'))", "maps-cache"),
        ("rotateOnRateLimit(githubTokens)", "github-token-pool"),
        ("shareKey(openai_api_key)", "openai-key-transfer"),
        ("console.log(stripeSecretKey)", "stripe-key-log"),
    ],
)
def test_review_patterns(source, expected):
    parsed = parse_source(source, "x.js")
    (item,) = analyze(parsed, EvidenceFile("x.js", "hash"))
    assert item.rule == expected
    assert "veryPrivate" not in repr(item) + repr(parsed)


def test_import_or_host_substring_alone_is_insufficient():
    parsed = parse_source(
        """import stripe from 'stripe'
scrape('https://maps.google.com.example.invalid/')
fetch('https://maps.google.com/map')
""",
        "x.js",
    )
    assert not analyze(parsed, EvidenceFile("x.js", "hash"))
