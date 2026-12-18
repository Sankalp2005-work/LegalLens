"""Measure full local scans on a fixed, hand-labeled set. Run as python -m tests.evaluate."""

import json
from datetime import date
from pathlib import Path
from statistics import mean, median
from time import perf_counter

from core.reasoning.compliance_llm import ComplianceLLM
from core.reporting import notices_generator, release_gate_report
from core.scanner import references, scan

# Each tuple identifies the rule, file, sink/declaration line, authority and
# required legal section or phrase. Empty tuples of cases are negative controls.
CASES = {
    "across": [("personal-log", "helpers.py", 2, "GDPR", "Article 32(1)(a)")],
    "aggregate": [],
    "alias": [("personal-log", "log.ts", 3, "GDPR", "Article 32(1)(a)")],
    "clean": [],
    "demo": [
        ("credential-log", "service.py", 6, "GDPR", "Article 32(1)(a)"),
        ("maps-scrape", "maps.ts", 2, "Google Maps", "3.2.3(a)"),
        ("copyleft", "package-lock.json", 18, "AGPL-3.0-only", "interacting with it remotely"),
    ],
    "licenses": [("copyleft", "lib.py", 1, "MPL-2.0", "covered software in source code form")],
    "privacy": [
        ("personal-http", "app.py", 5, "GDPR", "Article 5(1)(c)"),
        ("personal-log", "app.py", 6, "GDPR", "Article 32(1)(a)"),
    ],
    "safe": [],
    "terms": [
        ("openai-key-transfer", "sdk.js", 2, "OpenAI", "3.3(g)"),
        ("stripe-key-log", "sdk.js", 3, "Stripe", "3, Stripe Account Security"),
        ("github-token-pool", "sdk.js", 4, "GitHub", "H, API token sharing"),
        ("maps-cache", "sdk.js", 5, "Google Maps", "3.2.3(b)"),
    ],
}


def metrics(tp: int, fp: int, fn: int, correct: int) -> dict:
    def ratio(n, d):
        return round(n / d, 6) if d else None

    return {
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "precision": ratio(tp, tp + fp),
        "recall": ratio(tp, tp + fn),
        "f1": ratio(2 * tp, 2 * tp + fp + fn),
        "correct_citations": correct,
        "citation_accuracy": ratio(correct, tp + fp),
    }


def evaluate(cache: Path) -> dict:
    fixtures = Path(__file__).parent / "fixtures"
    if {p.name for p in fixtures.iterdir() if p.is_dir()} != set(CASES):
        raise ValueError("Every fixture must be labeled")
    totals = [0, 0, 0, 0]
    measurements = {}
    model = ComplianceLLM()
    with references(cache, date.today()) as retriever:
        retriever.store.encoder.embed(["warmup"])
        for name, cases in CASES.items():
            root = fixtures / name
            expected = {
                (rule, path, line): (authority, section)
                for rule, path, line, authority, section in cases
            }
            start = perf_counter()
            result = scan(root, retriever, model)
            release_gate_report.render(result)
            notices_generator.render(result)
            duration = (perf_counter() - start) * 1000
            if result.errors:
                raise RuntimeError(f"Incomplete evaluation of {name}: {result.errors}")
            tp = correct = 0
            extra = []
            for finding in result.findings:
                item, citation = finding.candidate, finding.citation
                key = (item.rule, item.path, item.line)
                label = expected.pop(key, None)
                if not label:
                    extra.append(key)
                    continue
                tp += 1
                authority, reference = label
                matches = (
                    reference in citation.quote.lower()
                    if citation.kind == "license"
                    else reference == citation.section
                )
                correct += int(
                    citation.authority == authority
                    and matches
                    and retriever.corpus.get(citation.id) == citation
                )
            counts = [tp, len(extra), len(expected), correct]
            totals = [a + b for a, b in zip(totals, counts, strict=True)]
            measurements[name] = {
                "ms": round(duration, 2),
                "tp": tp,
                "extra": extra,
                "missed": list(expected),
                "dismissed": result.dismissed,
            }
    latencies = [row["ms"] for row in measurements.values()]
    return {
        "mode": "local",
        "repositories": len(CASES),
        **metrics(*totals),
        "mean_ms": round(mean(latencies), 2),
        "median_ms": round(median(latencies), 2),
        "cases": measurements,
    }


if __name__ == "__main__":
    print(json.dumps(evaluate(Path(".local")), indent=2))
