"""Dense retrieval constrained to the relevant authority and current, pinned corpus."""

from datetime import date

from core.findings import Candidate
from core.knowledge_base.corpus import Passage
from core.rag.vector_store import VectorStore


def supports(candidate: Candidate, passage: Passage, as_of: date) -> bool:
    if passage.kind != candidate.kind or passage.authority != candidate.authority:
        return False
    if passage.effective_from and date.fromisoformat(passage.effective_from) > as_of:
        return False
    if passage.kind == "license":
        return candidate.reference in passage.quote.lower()
    return passage.section == candidate.reference


class Retriever:
    def __init__(self, store: VectorStore, corpus: list[Passage], as_of: date):
        self.store = store
        self.as_of = as_of
        self.corpus = {p.id: p for p in corpus}
        self._cache: dict[tuple[str, str], list[Passage]] = {}

    def retrieve(self, candidate: Candidate, k: int = 3) -> list[Passage]:
        # The dense query uses only controlled vocabulary, never a file or literal.
        query = f"{candidate.observation} {candidate.action} {candidate.reference}"
        key = candidate.authority, query
        if key not in self._cache:
            vector = self.store.encoder.embed([query])[0]
            # Rerank inside one small authority so even a licence preamble with
            # high similarity cannot displace the operative clause.
            count = sum(p.authority == candidate.authority for p in self.corpus.values())
            hits = self.store.nearest(vector, limit=max(count, 1), authority=candidate.authority)
            self._cache[key] = [
                m.passage
                for m in hits
                if m.passage.id in self.corpus and supports(candidate, m.passage, self.as_of)
            ]
        return self._cache[key][:k]
