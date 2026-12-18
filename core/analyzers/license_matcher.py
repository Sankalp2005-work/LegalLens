"""Triage disclosed SPDX expressions. Never infer a license from a package name."""

import json
import re
from pathlib import Path

from license_expression import OR, LicenseSymbol, Licensing  # type: ignore[import-untyped]
from packaging.licenses import InvalidLicenseExpression, canonicalize_license_expression

from core.findings import Candidate, EvidenceFile, ScanResult
from core.ingestion.graph import DependencyGraph
from core.ingestion.repo_loader import read_file
from core.taxonomy import LICENSE_GROUPS

_GROUP = {name: group for group, names in LICENSE_GROUPS.items() for name in names}
_RULES = {
    "AGPL": (
        "interacting with it remotely",
        "Review modifications, network interaction and the source offer.",
    ),
    "GPL-2": (
        "accompany it with the complete",
        "Check distribution and the corresponding source delivery options.",
    ),
    "GPL-3": (
        "under the terms of sections 4 and 5",
        "Check conveyance, combined works and corresponding source.",
    ),
    "LGPL-2": (
        "work that uses the library",
        "Review how the library is linked, modified and distributed.",
    ),
    "LGPL-3": (
        "combined work under terms",
        "Check notices, relinking and the terms for combined works.",
    ),
    "MPL": (
        "covered software in source code form",
        "Identify changes to covered files and check their distribution.",
    ),
}


def _required(node) -> set[str]:
    if isinstance(node, LicenseSymbol):
        return {node.key} if _GROUP[node.key] != "permissive" else set()
    branches = [_required(child) for child in node.args]
    if isinstance(node, OR) and any(not branch for branch in branches):
        return set()  # A permissive alternative exists. Preserve the full choice in notices.
    return set().union(*branches)


def classify(expression: str) -> set[str] | None:
    """Return copyleft candidates, or None for exceptions and unsupported identifiers."""
    try:
        canonical = canonicalize_license_expression(expression)
    except InvalidLicenseExpression:
        return None
    if " WITH " in canonical:
        return None
    try:
        return _required(Licensing().parse(canonical))
    except KeyError:
        return None


def match(expression: str, file: EvidenceFile, line: int, component: str = "") -> list[Candidate]:
    matches = []
    for identifier in sorted(classify(expression) or ()):
        anchor, action = next(
            value for prefix, value in _RULES.items() if identifier.startswith(prefix)
        )
        matches.append(
            Candidate(
                "copyleft",
                "license",
                file.path,
                line,
                file.digest,
                identifier,
                anchor,
                f"The declared license expression includes {identifier}.",
                action,
                component=component,
            )
        )
    return matches


def lock_declarations(text: str) -> dict[str, tuple[str, int]]:
    """Locate the license field inside each npm installation, including compact JSON."""
    entries = json.loads(text)["packages"]
    result = {}
    for location in re.finditer(r'"(node_modules/[^"]+)"\s*:\s*\{', text):
        key = location[1]
        expression = entries.get(key, {}).get("license")
        if not isinstance(expression, str):
            continue
        start = location.end() - 1
        _, end = json.JSONDecoder().raw_decode(text, start)
        for field in re.finditer(r'"license"\s*:\s*("(?:[^"\\]|\\.)*")', text[start:end]):
            if json.loads(field[1]) == expression:
                result[key] = expression, text.count("\n", 0, start + field.start()) + 1
                break
    return result


def dependencies(graph: DependencyGraph, root: Path, result: ScanResult) -> list[Candidate]:
    candidates = []
    licenses: dict[str, tuple[str, int]] = {}
    file = None
    if graph.lockfile and graph.manifest.name == "package.json":
        raw = read_file(graph.lockfile)
        file = EvidenceFile.snapshot(root, graph.lockfile, raw)
        licenses = lock_declarations(raw.decode("utf-8-sig"))
    for package in sorted(graph.direct | graph.transitive, key=lambda p: (p.purl, p.location)):
        expression, line = licenses.get(package.location, ("UNKNOWN", 0))
        result.notices.add((package.purl, expression))
        if file and line:
            if classify(expression) is None:
                result.warnings.append(f"{file.path}:{line} needs manual license interpretation.")
            else:
                candidates.extend(match(expression, file, line, package.location))
    return candidates
