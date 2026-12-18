"""Coordinate one filesystem walk, analyzer runs and two-stage evidence checks."""

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date
from pathlib import Path

from core.analyzers import api_tos_evaluator, license_matcher, pii_flow_analyzer
from core.ast import tree_sitter_engine as syntax
from core.findings import Candidate, EvidenceFile, ScanResult
from core.ingestion import manifest_parser
from core.ingestion.repo_loader import iter_files, read_file
from core.knowledge_base.corpus import load_corpus
from core.rag.embeddings import LocalEmbeddings
from core.rag.retriever import Retriever
from core.rag.vector_store import open_store
from core.reasoning.compliance_llm import ComplianceLLM, ReasoningError
from core.reasoning.critic_gate import VerificationError, verify


@contextmanager
def references(cache: Path, as_of: date) -> Iterator[Retriever]:
    corpus = load_corpus()
    with open_store(cache / "chroma", LocalEmbeddings(cache / "models")) as store:
        store.sync(corpus)
        yield Retriever(store, corpus, as_of)


def _inspect(root: Path, path: Path, result: ScanResult, framework: str) -> list[Candidate]:
    relative = path.relative_to(root).as_posix()
    if manifest_parser.supports(path):
        result.manifests += 1
        graph = manifest_parser.parse_manifest(path)
        result.warnings.extend(f"{relative} — {warning}" for warning in graph.warnings)
        return license_matcher.dependencies(graph, root, result)
    if not syntax.supports(path):
        return []
    result.sources += 1
    raw = read_file(path)
    file = EvidenceFile.snapshot(root, path, raw)
    parsed = syntax.parse_source(raw, path)
    if parsed.has_errors:
        result.errors.append(f"Partial syntax tree in {relative}")
    candidates = pii_flow_analyzer.analyze(parsed, file, framework)
    candidates.extend(api_tos_evaluator.analyze(parsed, file))
    for line, expression in parsed.licenses:
        if license_matcher.classify(expression) is None:
            result.warnings.append(f"{relative}:{line} needs manual SPDX interpretation.")
            continue
        result.notices.add((relative, expression))
        candidates.extend(license_matcher.match(expression, file, line))
    return candidates


def scan(
    root: Path,
    retriever: Retriever,
    model: ComplianceLLM,
    framework: str = "GDPR",
    excluded: set[Path] | None = None,
) -> ScanResult:
    root = root.resolve(strict=True)
    result = ScanResult(model.mode)
    if excluded:
        result.warnings.extend(
            f"Excluded {path.relative_to(root).as_posix()}" for path in sorted(excluded)
        )
    candidates: list[Candidate] = []
    for path in iter_files(root):
        if excluded and any(path.is_relative_to(directory) for directory in excluded):
            continue
        try:
            candidates.extend(_inspect(root, path, result, framework))
        except (OSError, ValueError, RecursionError):
            result.errors.append(f"Could not analyze {path.relative_to(root).as_posix()}")
    if not result.sources and not result.manifests:
        result.errors.append("No supported source files or dependency manifests found.")
    unknown = sum(expression == "UNKNOWN" for _, expression in result.notices)
    if unknown:
        result.warnings.append(f"{unknown} dependencies have no verified license metadata.")
    for candidate in dict.fromkeys(candidates):
        result.candidates += 1
        try:
            passages = retriever.retrieve(candidate)
            if not passages:
                raise VerificationError("No applicable verified citation")
            proposal = model.propose(candidate, passages)
            finding = verify(
                root, candidate, proposal, passages, retriever.corpus, retriever.as_of, model
            )
            if finding:
                result.findings.append(finding)
            else:
                result.dismissed += 1
        except (VerificationError, ReasoningError, OSError) as error:
            message = "Source unavailable" if isinstance(error, OSError) else str(error)
            result.errors.append(f"{candidate.path}:{candidate.line} — {message}.")
            if isinstance(error, ReasoningError):
                break
    return result
