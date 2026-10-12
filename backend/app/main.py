"""FastAPI entry point; initialize the reusable topic ranker on startup."""

from contextlib import asynccontextmanager
from collections.abc import AsyncIterator

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.nlp.ranker import get_default_ranker


@asynccontextmanager
async def lifespan(application: FastAPI) -> AsyncIterator[None]:
    """Load the knowledge base and TF-IDF model once when the API starts."""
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


@app.get("/api/health")
def health() -> dict[str, str]:
    """Return a simple status response for the frontend and deployment checks."""
    return {"status": "ok"}
