"""Inventory disclosed expressions and include each known reference text once."""

import re
from importlib.resources import files

from core.findings import ScanResult
from core.taxonomy import LICENSE_GROUPS


def render(result: ScanResult) -> str:
    licenses = {name for group in LICENSE_GROUPS.values() for name in group}
    needed: set[str] = set()
    lines = [
        "LegalLens third-party notice inventory",
        "",
        "Verify copyright holders, upstream notices and license choices before distribution.",
        "UNKNOWN means no license was established from the available metadata.",
        "",
    ]
    for subject, expression in sorted(result.notices):
        label = " ".join(subject.split())
        value = " ".join(expression.split())
        lines.append(f"{label}  |  {value}")
        needed.update(licenses.intersection(re.findall(r"[A-Za-z0-9.+-]+", expression)))
    if not result.notices:
        lines.append("No dependency or source license declarations found.")
    for name in sorted(needed):
        text = files("core.knowledge_base").joinpath("spdx_license_texts", name + ".txt")
        lines.extend(["", f"=== {name} ===", "", text.read_text(encoding="utf-8").rstrip()])
    return "\n".join(lines) + "\n"
