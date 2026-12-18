"""Load versioned passages with exact quotations and separately authored notes."""

import hashlib
import json
import re
from collections.abc import Iterator
from dataclasses import asdict, dataclass
from datetime import date
from importlib.resources import files
from typing import Literal
from urllib.parse import urlsplit

from core.taxonomy import LICENSE_GROUPS, PRIVACY_FRAMEWORKS

_ROOT = files("core.knowledge_base")
_LICENSES = _ROOT / "spdx_license_texts"
_TERMS = {"GitHub", "OpenAI", "Google Maps", "Stripe"}


@dataclass(frozen=True)
class Passage:
    kind: Literal["license", "privacy", "terms"]
    authority: str
    title: str
    version: str
    url: str
    section: str
    quote: str
    context: str = ""
    reviewed_on: str = ""
    effective_from: str = ""
    commencement_url: str = ""

    def __post_init__(self) -> None:
        for key, value in asdict(self).items():
            if not isinstance(value, str):
                raise ValueError(f"Expected text in {key}")
        if not all(
            v.strip()
            for v in (self.authority, self.title, self.version, self.section, self.quote, self.url)
        ):
            raise ValueError("Missing citation or quotation")
        for link in (self.url, self.commencement_url):
            if link and (urlsplit(link).scheme != "https" or not urlsplit(link).hostname):
                raise ValueError("Source references must use HTTPS")
        for stamp in (self.reviewed_on, self.effective_from):
            if stamp:
                date.fromisoformat(stamp)

    @property
    def embedding_text(self) -> str:
        if self.kind == "license":
            return self.quote
        return f"{self.authority} {self.section}. {self.context} {self.quote}"

    @property
    def id(self) -> str:
        # Metadata corrections must invalidate stale citations as well as changed text.
        content = json.dumps(asdict(self), sort_keys=True).encode()
        return hashlib.sha256(content).hexdigest()


def _chunks(text: str) -> Iterator[tuple[int, int]]:
    """Yield exact character spans. Overlap adjacent windows to retain boundary context."""
    tokens = list(re.finditer(r"\w+|[^\w\s]", text))
    for first in range(0, len(tokens), 112):
        last = min(first + 136, len(tokens))
        yield tokens[first].start(), tokens[last - 1].end()
        if last == len(tokens):
            break


def _licenses() -> Iterator[Passage]:
    index = json.loads((_LICENSES / "index.json").read_text(encoding="utf-8"))
    expected = {name for group in LICENSE_GROUPS.values() for name in group}
    if set(index["sha256"]) != expected:
        raise ValueError("SPDX index does not match the license taxonomy")
    for name, checksum in index["sha256"].items():
        raw = (_LICENSES / f"{name}.txt").read_bytes()
        if hashlib.sha256(raw).hexdigest() != checksum:
            raise ValueError(f"SPDX checksum mismatch for {name}")
        text = raw.decode("utf-8")
        version = index["release"]
        url = f"https://github.com/spdx/license-list-data/blob/{version}/text/{name}.txt"
        for start, end in _chunks(text):
            yield Passage(
                kind="license",
                authority=name,
                title=f"SPDX {name}",
                version=version,
                url=url,
                section=f"Characters {start + 1}-{end}",
                quote=text[start:end],
            )


def _clauses(kind: Literal["privacy", "terms"], path: str, expected: set[str]) -> Iterator[Passage]:
    data = json.loads(_ROOT.joinpath(*path.split("/")).read_text(encoding="utf-8"))
    documents = data["documents"]
    if {doc["authority"] for doc in documents} != expected or len(documents) != len(expected):
        raise ValueError(f"Unexpected authorities in {path}")
    date.fromisoformat(data["reviewed_on"])
    for document in documents:
        clauses = document.pop("clauses")
        if not clauses:
            raise ValueError(f"No excerpts for {document['authority']}")
        for clause in clauses:
            yield Passage(kind=kind, reviewed_on=data["reviewed_on"], **document, **clause)


def load_corpus() -> list[Passage]:
    """Validate all sources before any changes to the persistent index."""
    passages = [
        *_licenses(),
        *_clauses("privacy", "gdpr_ccpa_dpdp_clauses/privacy.json", set(PRIVACY_FRAMEWORKS)),
        *_clauses("terms", "api_tos_corpus/terms.json", _TERMS),
    ]
    keys = {(p.kind, p.authority, p.section) for p in passages}
    if len(keys) != len(passages):
        raise ValueError("Duplicate citation in corpus")
    return passages
