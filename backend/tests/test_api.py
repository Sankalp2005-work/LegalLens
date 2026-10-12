"""HTTP contract tests for the FastAPI endpoints."""

from contextlib import asynccontextmanager

from fastapi.testclient import TestClient
import pytest

from app import main
from app.main import DISCLAIMER, app


@pytest.fixture(autouse=True)
def use_preloaded_ranker(monkeypatch):
    """Keep sklearn's one-time vectorization on pytest's main thread on Windows."""
    from app.nlp.ranker import get_default_ranker

    app.state.topic_ranker = get_default_ranker()

    @asynccontextmanager
    async def no_startup(application):
        yield

    monkeypatch.setattr(app.router, "lifespan_context", no_startup)


def test_api_health_topics_and_suggestions() -> None:
    with TestClient(app) as client:
        assert client.get("/api/health").json() == {"status": "ok"}
        assert len(client.get("/api/suggestions").json()) == 6
        assert len(client.get("/api/topics").json()) == 12


def test_valid_question_returns_disclaimer(monkeypatch) -> None:
    monkeypatch.setattr(main, "_log_query", lambda query: None)
    with TestClient(app) as client:
        response = client.post("/api/ask", json={"query": "How do I file an RTI?"})
    assert response.status_code == 200
    assert response.json()["topic_id"] == "file_rti"
    assert response.json()["disclaimer"] == DISCLAIMER


def test_too_short_and_too_long_queries_return_422_with_disclaimer() -> None:
    with TestClient(app) as client:
        short = client.post("/api/ask", json={"query": "hi"})
        long = client.post("/api/ask", json={"query": "x" * 301})
    assert short.status_code == long.status_code == 422
    assert short.json()["disclaimer"] == long.json()["disclaimer"] == DISCLAIMER


def test_gibberish_uses_safe_fallback(monkeypatch) -> None:
    monkeypatch.setattr(main, "_log_query", lambda query: None)
    with TestClient(app) as client:
        response = client.post("/api/ask", json={"query": "qzxv jklm zzzz"})
    assert response.status_code == 200
    assert response.json()["source"] == "fallback"
    assert response.json()["answer"] is None
    assert response.json()["disclaimer"] == DISCLAIMER
