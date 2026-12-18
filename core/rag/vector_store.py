"""Persistent, local Chroma storage for one curated LegalLens corpus."""

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import cast

import chromadb
from chromadb.api.client import Client
from chromadb.api.types import Metadatas, PyEmbeddings
from chromadb.config import Settings

from core.knowledge_base.corpus import Passage

from .embeddings import Embedder, LocalEmbeddings

DEFAULT_INDEX = Path(".local/chroma")
_COLLECTION = "legallens-references-v1"


@dataclass(frozen=True)
class IndexStats:
    added: int
    unchanged: int
    removed: int


@dataclass(frozen=True)
class Match:
    passage: Passage
    distance: float


class VectorStore:
    def __init__(self, collection: chromadb.Collection, encoder: Embedder) -> None:
        self.collection = collection
        self.encoder = encoder

    def sync(self, passages: list[Passage]) -> IndexStats:
        """Index new citations first. Only prune outdated ones after successful writes."""
        desired = {p.id: p for p in passages}
        if not desired or len(desired) != len(passages):
            raise ValueError("Refusing an empty or duplicated corpus")
        existing = set(self.collection.get(include=[])["ids"])
        pending = [key for key in desired if key not in existing]
        stale = existing - desired.keys()

        # SPDX -only and -or-later often have identical text but distinct citations.
        texts = list(dict.fromkeys(desired[key].embedding_text for key in pending))
        vectors: dict[str, list[float]] = {}
        for start in range(0, len(texts), 32):
            batch = texts[start : start + 32]
            vectors.update(zip(batch, self.encoder.embed(batch), strict=True))

        for start in range(0, len(pending), 128):
            ids = pending[start : start + 128]
            rows = [desired[key] for key in ids]
            metadata: Metadatas = [
                {k: v for k, v in asdict(row).items() if k != "quote"} for row in rows
            ]
            embeddings: PyEmbeddings = [vectors[row.embedding_text] for row in rows]
            self.collection.upsert(
                ids=ids,
                documents=[row.quote for row in rows],
                metadatas=metadata,
                embeddings=embeddings,
            )
        if stale:
            self.collection.delete(ids=sorted(stale))
        return IndexStats(len(pending), len(existing) - len(stale), len(stale))

    def nearest(
        self, vector: list[float], *, limit: int = 3, authority: str | None = None
    ) -> list[Match]:
        """Inspect the closest stored passages for a supplied embedding."""
        if limit < 1:
            raise ValueError("limit must be positive")
        if not self.collection.count():
            return []
        result = self.collection.query(
            query_embeddings=vector,
            n_results=limit,
            where={"authority": authority} if authority else None,
            include=["documents", "metadatas", "distances"],
        )
        documents, metadata, distances = (
            result["documents"],
            result["metadatas"],
            result["distances"],
        )
        if documents is None or metadata is None or distances is None:
            raise RuntimeError("Incomplete Chroma query result")
        return [
            Match(Passage(quote=text, **cast(dict, fields)), distance)
            for text, fields, distance in zip(documents[0], metadata[0], distances[0], strict=True)
        ]


@contextmanager
def open_store(
    path: Path = DEFAULT_INDEX, encoder: Embedder | None = None
) -> Iterator[VectorStore]:
    """Use explicit embeddings and release the local database when the caller finishes."""
    encoder = encoder or LocalEmbeddings()
    settings = Settings(anonymized_telemetry=False)
    # Chroma's factory returns a concrete context manager typed as the narrower ClientAPI.
    with cast(
        Client, chromadb.PersistentClient(path=str(path.resolve()), settings=settings)
    ) as client:
        collection = client.get_or_create_collection(
            _COLLECTION,
            embedding_function=None,
            metadata={"model": encoder.model_id},
            configuration={"hnsw": {"space": "cosine"}},
        )
        if (collection.metadata or {}).get("model") != encoder.model_id:
            raise ValueError("Embedding model mismatch. Use a different index directory.")
        yield VectorStore(collection, encoder)
