"""FastAPI endpoints for Legal Lens topic search and curated guidance."""

from __future__ import annotations

import json
import os
import random
import re
import time
from collections import defaultdict, deque
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from threading import Lock
from typing import Any, Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, field_validator

from app.llm.service import answer_question
from app.nlp.ranker import TopicRanker, get_default_ranker

DISCLAIMER = "General information, not legal advice. Consult a qualified advocate for your case."
QUERY_LOG_PATH = Path(__file__).resolve().parents[1] / "queries.log"
RATE_LIMIT_REQUESTS = 30
RATE_LIMIT_WINDOW_SECONDS = 60
_rate_limit_lock = Lock()
_request_times: dict[str, deque[float]] = {}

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
    source: Literal["curated", "ai", "fallback"]
    ai_disclaimer: str | None = None
    message: str | None = None


class TopicSummary(BaseModel):
    """Compact topic metadata for future clients."""

    id: str
    title: str
    category: str


class FeedbackRequest(BaseModel):
    """A simple, anonymous vote about an answer."""

    query: str = Field(min_length=3, max_length=300)
    source: Literal["curated", "ai"]
    vote: Literal["up", "down"]

    @field_validator("query", mode="before")
    @classmethod
    def strip_query(cls, value: Any) -> Any:
        """Trim whitespace before validating feedback query length."""
        return value.strip() if isinstance(value, str) else value


class FeedbackResponse(BaseModel):
    """Confirmation that feedback was saved locally."""

    status: str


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


def _log_feedback(query: str, source: str, vote: str) -> bool:
    """Append anonymous feedback with common direct identifiers redacted."""
    feedback_path = Path(__file__).resolve().parents[1] / "feedback.log"
    record = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "query": _redact_personal_data(query),
        "source": source,
        "vote": vote,
    }
    try:
        with feedback_path.open("a", encoding="utf-8") as log_file:
            log_file.write(json.dumps(record, ensure_ascii=False) + "\n")
        return True
    except OSError:
        return False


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

frontend_origin = os.getenv("FRONTEND_ORIGIN", "http://localhost:5173").strip().rstrip("/")


def _check_rate_limit(client_ip: str, now: float | None = None) -> tuple[bool, int]:
    """Allow 30 API requests per IP in a rolling 60-second window."""
    current_time = time.monotonic() if now is None else now
    cutoff = current_time - RATE_LIMIT_WINDOW_SECONDS
    with _rate_limit_lock:
        # Prune stale clients as well as the current client's queue to bound memory use.
        for ip, timestamps in list(_request_times.items()):
            while timestamps and timestamps[0] <= cutoff:
                timestamps.popleft()
            if not timestamps:
                del _request_times[ip]

        timestamps = _request_times.setdefault(client_ip, deque())
        if len(timestamps) >= RATE_LIMIT_REQUESTS:
            retry_after = max(1, int(timestamps[0] + RATE_LIMIT_WINDOW_SECONDS - current_time + 0.999))
            return False, retry_after
        timestamps.append(current_time)
        return True, 0


@app.middleware("http")
async def rate_limit_api_requests(request: Request, call_next):
    """Limit API traffic by the client IP resolved by the ASGI server."""
    if request.url.path.startswith("/api/"):
        client_ip = request.client.host if request.client else "unknown"
        allowed, retry_after = _check_rate_limit(client_ip)
        if not allowed:
            return JSONResponse(
                status_code=429,
                content={"detail": "Rate limit exceeded. Try again shortly."},
                headers={"Retry-After": str(retry_after)},
            )
    return await call_next(request)


# Keep CORS outermost so browser clients also receive CORS headers on 429 responses.
app.add_middleware(
    CORSMiddleware,
    allow_origins=[frontend_origin] if frontend_origin else [],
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
    """Return curated guidance or a safe AI answer for an out-of-scope topic."""
    _log_query(payload.query)
    result = answer_question(
        payload.query,
        ip_address=request.client.host if request.client else "unknown",
        ranker=_get_ranker(request),
    )
    return AskResponse(**result)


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


@app.post("/api/feedback", response_model=FeedbackResponse)
def feedback(payload: FeedbackRequest) -> FeedbackResponse:
    """Save an anonymous up/down vote for future quality improvements."""
    if not _log_feedback(payload.query, payload.source, payload.vote):
        raise HTTPException(status_code=503, detail="Feedback could not be saved right now.")
    return FeedbackResponse(status="saved")
