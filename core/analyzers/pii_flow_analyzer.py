"""Flag specific data flows for contextual review without retaining their values."""

from core.ast.data_flow_tracker import track_data_flow
from core.ast.tree_sitter_engine import ParsedFile
from core.findings import Candidate, EvidenceFile

_LABELS = {
    "auth_token": "An authentication token",
    "email": "An email address",
    "phone": "A phone number",
    "ssn": "A Social Security number",
    "aadhaar": "An Aadhaar number",
}

_SECTIONS = {
    "GDPR": {"log": "Article 32(1)(a)", "http": "Article 5(1)(c)"},
    "CCPA": {"log": "1798.100(e)", "http": "1798.100(c)"},
    "DPDP": {"log": "Section 8(5)", "http": "Section 6(1)"},
}


def analyze(parsed: ParsedFile, file: EvidenceFile, framework: str = "GDPR") -> list[Candidate]:
    candidates = []
    for flow in track_data_flow(parsed).flows:
        source, sink = flow.source, flow.sink
        credential = source.category == "auth_token"
        if credential and sink.kind == "http":
            # Ordinary authentication traffic alone does not establish disclosure.
            continue
        if sink.kind == "log":
            rule = "credential-log" if credential else "personal-log"
            action = "Remove or redact the value before logging. Review log access and retention."
            if credential:
                action += (
                    " Check whether the credential identifies a person before applying privacy law."
                )
        else:
            rule = "personal-http"
            action = "Verify the destination, processing purpose and necessity of each field."
        target = "a log or console" if sink.kind == "log" else "an HTTP call"
        candidates.append(
            Candidate(
                rule,
                "privacy",
                file.path,
                sink.line,
                file.digest,
                framework,
                _SECTIONS[framework][sink.kind],
                f"{_LABELS[source.category]} may reach {target}.",
                action,
                source.line,
            )
        )
    return list(dict.fromkeys(candidates))
