"""Fail closed on missing, changed, unrelated or invented evidence."""

import re
from datetime import date
from hashlib import sha256
from pathlib import Path

from core.analyzers import api_tos_evaluator, license_matcher, pii_flow_analyzer
from core.ast.tree_sitter_engine import parse_source
from core.findings import Candidate, EvidenceFile, Finding
from core.ingestion.repo_loader import read_file
from core.knowledge_base.corpus import Passage
from core.rag.retriever import supports

from .compliance_llm import ComplianceLLM, Proposal


class VerificationError(ValueError):
    pass


def _redacted_line(root: Path, candidate: Candidate) -> str | None:
    path = root / candidate.path
    if not path.resolve().is_relative_to(root.resolve()):
        raise VerificationError("Source outside checkout")
    raw = read_file(path)
    lines = raw.decode("utf-8-sig").split("\n")
    if sha256(raw).hexdigest() != candidate.digest:
        raise VerificationError("Source changed during review")
    for n in (candidate.line, candidate.source_line):
        if n is not None and (n < 1 or n > len(lines) or not lines[n - 1].strip()):
            raise VerificationError("Invalid evidence line")
    file = EvidenceFile.snapshot(root, path, raw)
    if path.name in {"package-lock.json", "npm-shrinkwrap.json"}:
        licenses = license_matcher.lock_declarations(raw.decode("utf-8-sig"))
        confirmed = [
            c
            for location, (expr, n) in licenses.items()
            if n == candidate.line and location == candidate.component
            for c in license_matcher.match(expr, file, n, location)
        ]
    else:
        parsed = parse_source(raw, path)
        if candidate.kind == "privacy":
            confirmed = pii_flow_analyzer.analyze(parsed, file, candidate.authority)
            calls = [
                call for call in parsed.calls if call.line == candidate.line and call.name != "len"
            ]
            if candidate.rule.endswith("-log") and calls and all(c.length_only for c in calls):
                return None
        elif candidate.kind == "terms":
            confirmed = api_tos_evaluator.analyze(parsed, file)
        else:
            confirmed = [
                c for n, expr in parsed.licenses for c in license_matcher.match(expr, file, n)
            ]
    if candidate not in confirmed:
        raise VerificationError("The cited line does not support the observation")
    # Only structural punctuation crosses the provider boundary. The analyzer
    # supplies the normalized operation and category separately.
    return re.sub(r"[^()[\]{},.=:\s]+", "_", lines[candidate.line - 1])[:240]


def verify(
    root: Path,
    candidate: Candidate,
    proposal: Proposal,
    retrieved: list[Passage],
    corpus: dict[str, Passage],
    as_of: date,
    model: ComplianceLLM,
) -> Finding | None:
    passage = corpus.get(proposal.passage_id)
    if proposal.evidence_id != candidate.key or not passage or passage not in retrieved:
        raise VerificationError("Proposal does not cite supplied evidence")
    if passage.id != proposal.passage_id or not supports(candidate, passage, as_of):
        raise VerificationError("Unverified or inapplicable authority")
    line = _redacted_line(root, candidate)
    if line is None or not proposal.review:
        return None
    verdict = model.challenge(candidate, passage, proposal, line)
    if verdict.evidence_id != candidate.key or verdict.passage_id != passage.id:
        raise VerificationError("Critic changed the citation")
    return Finding(candidate, passage) if verdict.accept else None
