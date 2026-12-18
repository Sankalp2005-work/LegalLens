"""Render verified evidence only. Never paste raw source or provider output."""

import html
import re

from core.findings import ScanResult


def _safe(value: str) -> str:
    text = " ".join(value.split())
    return html.escape(re.sub(r"[`\\]", "_", text), quote=False).replace("@", "&#64;")


def render(result: ScanResult) -> str:
    sources = "source file" if result.sources == 1 else "source files"
    manifests = "manifest" if result.manifests == 1 else "manifests"
    items = "item" if len(result.findings) == 1 else "items"
    lines = [
        f"# LegalLens release gate — {result.status}",
        "",
        f"Reviewed {result.sources} {sources} and {result.manifests} {manifests} in {result.mode} mode. "
        f"{len(result.findings)} verified review {items}. {result.dismissed} dismissed.",
        "",
    ]
    for title, entries in (
        ("Incomplete checks", result.errors),
        ("Coverage limits", result.warnings),
    ):
        if entries:
            lines.extend([f"## {title}", ""])
            lines.extend(f"- `{_safe(warning)}`" for warning in entries)
            lines.append("")
    for number, finding in enumerate(result.findings, 1):
        c, p = finding.candidate, finding.citation
        location = f"{_safe(c.path)}:{c.line}"
        origin = f" (source at line {c.source_line})" if c.source_line else ""
        if c.component:
            origin = f" (`{_safe(c.component)}`)"
        quote = _safe(p.quote)
        if p.kind == "license":
            start = len(quote.lower().split(c.reference, 1)[0].split())
            quote = "… " + " ".join(quote.split()[max(0, start - 8) : start + 14]) + " …"
        lines.extend(
            [
                f"## {number}. {c.rule} · {p.authority}",
                "",
                f"`{location}`{origin} — {c.observation}",
                "",
                c.action,
                "",
                f"[{p.title}, {p.section}]({p.url}) · {p.version}",
                "",
                f"> {quote}",
                "",
            ]
        )
    if not result.errors and not result.findings:
        lines.extend(["No verified review items in the supported patterns.", ""])
    lines.append(
        "This static review cannot certify compliance or provide legal advice or indemnification."
    )
    return "\n".join(lines) + "\n"
