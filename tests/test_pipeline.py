"""Offline integration checks using the real analyzers, corpus, critic and CLI."""

import json
from contextlib import contextmanager
from datetime import date
from pathlib import Path

import pytest
from click.testing import CliRunner

from cli import main as cli
from core.knowledge_base.corpus import load_corpus
from core.rag.retriever import Retriever
from core.rag.vector_store import Match
from tests.evaluate import metrics


class OfflineIndex:
    def __init__(self):
        self.corpus = load_corpus()
        self.encoder = self
        self.queries = []

    def embed(self, texts):
        self.queries.extend(texts)
        return [[1.0]]

    def nearest(self, vector, *, authority, limit):
        return [Match(p, 0.1) for p in self.corpus if p.authority == authority][:limit]


@pytest.fixture
def offline(monkeypatch):
    index = OfflineIndex()

    @contextmanager
    def reference_store(cache, today):
        yield Retriever(index, index.corpus, date(2026, 12, 17))

    monkeypatch.setattr(cli, "references", reference_store)
    return index


@pytest.mark.parametrize(
    ("case", "code"),
    [
        ("demo", 1),
        ("clean", 0),
        ("aggregate", 0),
        ("across", 1),
        ("terms", 1),
    ],
)
def test_cli_reports(offline, tmp_path, case, code):
    repo = Path(__file__).parent / "fixtures" / case
    result = CliRunner().invoke(cli.main, ["scan", str(repo), "--local", "-o", str(tmp_path)])
    assert result.exit_code == code, result.output
    report = (tmp_path / "RELEASE_GATE.md").read_text(encoding="utf-8")
    notices = (tmp_path / "NOTICES.txt").read_text(encoding="utf-8")
    assert ("REVIEW" if code else "PASS") in report
    if case == "demo":
        assert "3 verified review items" in report
        assert "service.py:6" in report and "package-lock.json:18" in report
        assert "pkg:npm/network-helper@2.0.1" in notices and "AGPL-3.0-only" in notices


def test_future_law_and_parse_errors_are_incomplete(offline, tmp_path):
    (tmp_path / "src.py").write_text("def f(email):\n    print(email)\n")
    args = ["scan", str(tmp_path), "--local", "--framework", "DPDP"]
    assert CliRunner().invoke(cli.main, args).exit_code == 2
    report = (tmp_path / "RELEASE_GATE.md").read_text(encoding="utf-8")
    assert "INCOMPLETE" in report and "No applicable" in report
    (tmp_path / "src.py").write_text("def bad(")
    assert CliRunner().invoke(cli.main, args).exit_code == 2


def test_raw_values_and_untrusted_config_stay_local(offline, tmp_path):
    (tmp_path / ".env").write_text("MOCK_LLM=false\n")
    (tmp_path / "src.py").write_text(
        "def f(email):\n    print(len(email), email, 'no-export-demo')\n"
    )
    runner = CliRunner()
    result = runner.invoke(cli.main, ["scan", str(tmp_path), "--local"])
    assert result.exit_code == 1
    report = (tmp_path / "RELEASE_GATE.md").read_text(encoding="utf-8")
    assert "no-export-demo" not in report + result.output + repr(offline.queries)


def test_explicit_live_mode_requires_configuration(monkeypatch, tmp_path):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    result = CliRunner().invoke(cli.main, ["scan", str(tmp_path), "--live"])
    assert result.exit_code == 2 and "ANTHROPIC_API_KEY" in result.output


def test_evaluation_formulas_include_false_positives_and_misses():
    actual = metrics(6, 2, 4, 5)
    assert actual["precision"] == 0.75
    assert actual["recall"] == 0.6
    assert actual["f1"] == round(12 / 18, 6)
    assert actual["citation_accuracy"] == 0.625


def test_json_data_is_not_an_instruction(offline, tmp_path):
    (tmp_path / "package.json").write_text(json.dumps({"scripts": {"install": "exit 1"}}))
    assert CliRunner().invoke(cli.main, ["scan", str(tmp_path), "--local"]).exit_code == 0
