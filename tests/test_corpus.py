from collections import defaultdict
from dataclasses import replace
from importlib.resources import files
from shutil import copytree

import pytest

from core.knowledge_base import corpus
from core.knowledge_base.corpus import load_corpus
from core.taxonomy import LICENSE_GROUPS, PRIVACY_FRAMEWORKS


def test_sources_and_ids_are_complete_and_stable():
    passages = load_corpus()
    assert len(passages) == len({p.id for p in passages})
    assert [p.id for p in load_corpus()] == [p.id for p in passages]
    assert {p.authority for p in passages if p.kind == "privacy"} == set(PRIVACY_FRAMEWORKS)
    assert {p.authority for p in passages if p.kind == "terms"} == {
        "GitHub",
        "Google Maps",
        "OpenAI",
        "Stripe",
    }
    for passage in passages:
        if passage.kind != "license":
            assert passage.context and passage.reviewed_on
            assert passage.context != passage.quote
        if passage.authority == "DPDP":
            assert passage.effective_from == "2027-05-13"
            assert passage.commencement_url.startswith("https://")


def test_license_spans_match_the_complete_upstream_text():
    sources = files("core.knowledge_base") / "spdx_license_texts"
    groups = defaultdict(list)
    for passage in load_corpus():
        if passage.kind == "license":
            groups[passage.authority].append(passage)
    assert set(groups) == {name for group in LICENSE_GROUPS.values() for name in group}
    for name, passages in groups.items():
        text = (sources / f"{name}.txt").read_bytes().decode("utf-8")
        covered = 0
        for passage in passages:
            start, end = map(int, passage.section.removeprefix("Characters ").split("-"))
            assert text[start - 1 : end] == passage.quote
            assert not text[covered : start - 1].strip()
            assert end > covered
            covered = end
        assert not text[covered:].strip()


def test_bad_metadata_fails_before_embedding():
    sample = load_corpus()[0]
    for field, value in [("quote", " "), ("url", "file:///secret"), ("reviewed_on", "2026-02-31")]:
        with pytest.raises(ValueError):
            replace(sample, **{field: value})


def test_modified_license_is_rejected_before_indexing(tmp_path, monkeypatch):
    folder = copytree(corpus._LICENSES, tmp_path / "licenses")
    (folder / "MIT.txt").write_text("corrupted", encoding="utf-8")
    monkeypatch.setattr(corpus, "_LICENSES", folder)
    with pytest.raises(ValueError, match="checksum mismatch for MIT"):
        load_corpus()
