"""One explicit web projection of the same evidence used by both CLI renderers."""

from core.findings import ScanResult
from core.reporting import notices_generator, release_gate_report

ARTIFACTS = ("RELEASE_GATE.md", "NOTICES.txt")


def report_data(result: ScanResult) -> dict:
    findings = []
    for finding in result.findings:
        item, source = finding.candidate, finding.citation
        findings.append({
            "kind": item.kind,
            "path": item.path,
            "line": item.line,
            "sourceLine": item.source_line,
            "component": item.component,
            "observation": item.observation,
            "action": item.action,
            "citation": {
                "authority": source.authority,
                "title": source.title,
                "section": source.section,
                "version": source.version,
                "url": source.url,
                "quote": source.quote,
            },
        })
    return {
        "status": result.status,
        "sources": result.sources,
        "manifests": result.manifests,
        "warnings": result.warnings,
        "errors": result.errors,
        "findings": findings,
    }


def artifacts(result: ScanResult) -> dict[str, str]:
    return {
        "RELEASE_GATE.md": release_gate_report.render(result),
        "NOTICES.txt": notices_generator.render(result),
    }
