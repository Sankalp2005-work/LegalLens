"""Structured evidence shared across analysis, retrieval, verification and reporting."""

from dataclasses import dataclass, field
from hashlib import sha256
from pathlib import Path
from typing import Literal

from core.knowledge_base.corpus import Passage

Vector = Literal["license", "privacy", "terms"]


@dataclass(frozen=True)
class Candidate:
    rule: str
    kind: Vector
    path: str
    line: int
    digest: str
    authority: str
    # Exact section for privacy or terms, required phrase for SPDX text.
    reference: str
    observation: str
    action: str
    source_line: int | None = None
    component: str = ""

    @property
    def key(self) -> str:
        return sha256(repr(self).encode()).hexdigest()


@dataclass(frozen=True)
class EvidenceFile:
    path: str
    digest: str

    @classmethod
    def snapshot(cls, root: Path, path: Path, raw: bytes) -> "EvidenceFile":
        return cls(path.relative_to(root).as_posix(), sha256(raw).hexdigest())


@dataclass(frozen=True)
class Finding:
    candidate: Candidate
    citation: Passage


@dataclass
class ScanResult:
    mode: str
    sources: int = 0
    manifests: int = 0
    candidates: int = 0
    dismissed: int = 0
    findings: list[Finding] = field(default_factory=list)
    notices: set[tuple[str, str]] = field(default_factory=set)
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    @property
    def exit_code(self) -> int:
        if self.errors:
            return 2
        return 1 if self.findings else 0

    @property
    def status(self) -> str:
        return ("PASS", "REVIEW", "INCOMPLETE")[self.exit_code]
