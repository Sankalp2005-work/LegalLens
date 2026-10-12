"""FastAPI endpoints for Legal Lens topic search and curated guidance."""

from __future__ import annotations

import json
import random
import re
from collections import defaultdict
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, field_validator

from app.nlp.ranker import TopicRanker, get_default_ranker

HIGH_CONFIDENCE_THRESHOLD = 0.45
LOW_CONFIDENCE_THRESHOLD = 0.25
DISCLAIMER = "General information, not legal advice. Consult a qualified advocate for your case."
QUERY_LOG_PATH = Path(__file__).resolve().parents[1] / "queries.log"

EMAIL_PATTERN = re.compile(r"\b[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}\b")
PHONE_PATTERN = re.compile(r"(?<!\w)(?:\+?91[\s-]?)?[6-9](?:[\s-]?\d){9}(?!\w)")
AADHAAR_PATTERN = re.compile(r"(?<!\d)(?:\d[\s-]?){11}\d(?!\d)")


class AskRequest(BaseModel):
    """Validated question submitted by the user."""

    query: str = Field(min_length=3, max_length=300)

    @field_validator("query", mode="before")
    @classmethod
    def strip_query(cls, value: Any) -> Any:
        """Trim surrounding whitespace before applying length constraints."""
        return value.strip() if isinstance(value, str) else value


class CuratedAnswer(BaseModel):
    """Structured fields from a knowledge-base answer."""

    summary: str
    steps: list[str]
    documents: list[str]
    authority: str
    warnings: list[str]


class AskResponse(BaseModel):
    """Stable response shape for matched and unmatched questions."""

    matched: bool
    topic_id: str | None
    title: str | None
    confidence: float
    corrected_query: str | None
    answer: CuratedAnswer | None
    sources: list[str]
    related_questions: list[str]
    suggestions: list[str]
    disclaimer: str
    message: str | None = None


class TopicSummary(BaseModel):
    """Compact topic metadata for future clients."""

    id: str
    title: str
    category: str


def _redact_personal_data(query: str) -> str:
    """Remove common direct identifiers before writing a query log entry."""
    redacted = EMAIL_PATTERN.sub("[email]", query)
    redacted = PHONE_PATTERN.sub("[phone]", redacted)
    return AADHAAR_PATTERN.sub("[number]", redacted)


def _log_query(query: str) -> None:
    """Append a timestamped, identifier-redacted query for future tuning."""
    record = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "query": _redact_personal_data(query),
    }
    try:
        with QUERY_LOG_PATH.open("a", encoding="utf-8") as log_file:
            log_file.write(json.dumps(record, ensure_ascii=False) + "\n")
    except OSError:
        # Logging should never make the legal-guidance endpoint unavailable.
        pass


def _sample_questions(topics: list[dict[str, Any]], count: int = 6) -> list[str]:
    """Choose one English or Hinglish question from distinct categories."""
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for topic in topics:
        grouped[str(topic.get("category", "Other"))].append(topic)

    categories = list(grouped)
    random.shuffle(categories)
    selected_topics: list[dict[str, Any]] = []
    for category in categories:
        selected_topics.append(random.choice(grouped[category]))
        if len(selected_topics) == count:
            break

    if len(selected_topics) < count:
        remaining = [topic for topic in topics if topic not in selected_topics]
        random.shuffle(remaining)
        selected_topics.extend(remaining[: count - len(selected_topics)])

    questions: list[str] = []
    for index, topic in enumerate(selected_topics):
        samples = topic.get("sample_questions", [])
        language_index = index % 2  # Alternate English and Hinglish across the suggestions.
        if len(samples) > language_index and isinstance(samples[language_index], str):
            questions.append(samples[language_index])
        elif samples and isinstance(samples[0], str):
            questions.append(samples[0])
    return questions


@asynccontextmanager
async def lifespan(application: FastAPI) -> AsyncIterator[None]:
    """Load the knowledge base and ranker once when the API starts."""
    application.state.topic_ranker = get_default_ranker()
    yield


app = FastAPI(title="Legal Lens API", version="0.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(RequestValidationError)
async def validation_error_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    """Include the disclaimer even when an ask request fails validation."""
    body: dict[str, Any] = {"detail": jsonable_encoder(exc.errors())}
    if request.url.path == "/api/ask":
        body["disclaimer"] = DISCLAIMER
    return JSONResponse(status_code=422, content=body)


def _get_ranker(request: Request) -> TopicRanker:
    """Return the startup-loaded ranker, with a cached fallback for direct calls."""
    ranker = getattr(request.app.state, "topic_ranker", None)
    return ranker if ranker is not None else get_default_ranker()


@app.get("/api/health")
def health() -> dict[str, str]:
    """Return a simple status response for the frontend and deployment checks."""
    return {"status": "ok"}


@app.post("/api/ask", response_model=AskResponse)
def ask(payload: AskRequest, request: Request) -> AskResponse:
    """Rank a question and return a verified answer or safe suggestions."""
    _log_query(payload.query)
    ranked = _get_ranker(request).rank(payload.query, limit=3)
    if not ranked:
        best: dict[str, Any] = {}
        confidence = 0.0
    else:
        best = ranked[0]
        confidence = float(best.get("score", 0.0))

    corrected_query = best.get("corrected_query") if best.get("corrected") else None
    if confidence >= HIGH_CONFIDENCE_THRESHOLD:
        topic = best["topic"]
        answer_data = topic.get("answer", {})
        answer = CuratedAnswer(
            summary=str(answer_data.get("summary", "")),
            steps=list(answer_data.get("steps", [])),
            documents=list(answer_data.get("documents", [])),
            authority=str(answer_data.get("authority", "")),
            warnings=list(answer_data.get("warnings", [])),
        )
        return AskResponse(
            matched=True,
            topic_id=str(topic.get("id", "")),
            title=str(topic.get("title_en", "")),
            confidence=confidence,
            corrected_query=corrected_query,
            answer=answer,
            sources=list(topic.get("sources", [])),
            related_questions=list(topic.get("sample_questions", []))[:3],
            suggestions=[],
            disclaimer=DISCLAIMER,
        )

    if confidence >= LOW_CONFIDENCE_THRESHOLD:
        suggestions = [str(item["topic"].get("title_en", "")) for item in ranked]
        message = "I could not confirm a matching topic. Did you mean one of these?"
    else:
        suggestions = _sample_questions(_get_ranker(request).knowledge_base)
        message = "I could not understand that question. Try one of these common questions."

    return AskResponse(
        matched=False,
        topic_id=None,
        title=None,
        confidence=confidence,
        corrected_query=corrected_query,
        answer=None,
        sources=[],
        related_questions=[],
        suggestions=suggestions,
        disclaimer=DISCLAIMER,
        message=message,
    )


@app.get("/api/suggestions", response_model=list[str])
def suggestions(request: Request) -> list[str]:
    """Return six random English or Hinglish questions from distinct categories."""
    return _sample_questions(_get_ranker(request).knowledge_base)


@app.get("/api/topics", response_model=list[TopicSummary])
def topics(request: Request) -> list[TopicSummary]:
    """List topic IDs, English titles and categories for future clients."""
    summaries = []
    for topic in _get_ranker(request).knowledge_base:
        summaries.append(
            TopicSummary(
                id=str(topic.get("id", "")),
                title=str(topic.get("title_en", "")),
                category=str(topic.get("category", "")),
            )
        )
    return summaries
