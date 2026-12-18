"""Run with python -m core.knowledge_base.ingest_to_vectorstore."""

from pathlib import Path

from core.rag.vector_store import DEFAULT_INDEX, IndexStats, open_store

from .corpus import load_corpus


def ingest(path: Path = DEFAULT_INDEX) -> IndexStats:
    passages = load_corpus()
    with open_store(path) as store:
        return store.sync(passages)


if __name__ == "__main__":
    stats = ingest()
    print(
        f"{DEFAULT_INDEX}: {stats.added} added, "
        f"{stats.unchanged} unchanged, {stats.removed} removed"
    )
