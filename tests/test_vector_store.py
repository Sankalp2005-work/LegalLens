"""Use a real embedded Chroma database and a tiny deterministic offline encoder."""

from dataclasses import replace

import pytest

from core.knowledge_base.corpus import Passage
from core.rag.vector_store import IndexStats, open_store


class FakeEncoder:
    model_id = "test"

    def embed(self, texts):
        self.inputs.extend(texts)
        return [[1.0, 0.0] if "redistribute" in t else [0.0, 1.0] for t in texts]

    def __init__(self):
        self.inputs = []


@pytest.fixture
def license_text():
    return Passage("license", "A", "Example", "1", "https://example.org/a", "1", "redistribute")


def test_persistence_deduplication_and_filtering(tmp_path, license_text):
    encoder = FakeEncoder()
    other = replace(license_text, authority="B", url="https://example.org/b")
    with open_store(tmp_path, encoder) as store:
        assert store.nearest([1.0, 0.0]) == []
        assert store.sync([license_text, other]) == IndexStats(2, 0, 0)
        assert encoder.inputs == ["redistribute"]
    with open_store(tmp_path, encoder) as store:
        assert store.sync([other, license_text]) == IndexStats(0, 2, 0)
        assert encoder.inputs == ["redistribute"]
        matches = store.nearest([1.0, 0.0], authority="B")
        assert [match.passage for match in matches] == [other]
        assert matches[0].distance == pytest.approx(0.0)


def test_sync_updates_quotations_and_rejects_accidental_deletion(tmp_path, license_text):
    new = replace(license_text, version="2", quote="retain the notice")
    with open_store(tmp_path, FakeEncoder()) as store:
        store.sync([license_text])
        assert store.sync([new]) == IndexStats(1, 0, 1)
        for batch in ([], [new, new]):
            with pytest.raises(ValueError):
                store.sync(batch)
        assert [m.passage for m in store.nearest([0.0, 1.0])] == [new]


def test_embedding_failure_keeps_previous_index(tmp_path, license_text, monkeypatch):
    encoder = FakeEncoder()
    with open_store(tmp_path, encoder) as store:
        store.sync([license_text])
        monkeypatch.setattr(encoder, "embed", lambda texts: [])
        with pytest.raises(ValueError):
            store.sync([replace(license_text, version="2")])
        assert store.nearest([1.0, 0.0])[0].passage == license_text


def test_different_embedding_spaces_cannot_share_an_index(tmp_path, license_text):
    encoder = FakeEncoder()
    with open_store(tmp_path, encoder) as store:
        store.sync([license_text])
    encoder.model_id = "different"
    with pytest.raises(ValueError, match="model mismatch"), open_store(tmp_path, encoder):
        pytest.fail("Expected a model mismatch")
