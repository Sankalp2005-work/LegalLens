"""Select API operations worth checking against the applicable service agreement."""

import re

from core.ast.tree_sitter_engine import ParsedFile
from core.findings import Candidate, EvidenceFile

# Each rule requires a service indicator and an observed operation.
_RULES = {
    "maps-scrape": (
        "Google Maps",
        "3.2.3(a)",
        "A scraping or bulk extraction call targets Maps content.",
        "Confirm the intended use and the terms for this service and region.",
    ),
    "maps-cache": (
        "Google Maps",
        "3.2.3(b)",
        "A cache write includes a Maps request.",
        "Check the service-specific caching permissions and retention period.",
    ),
    "github-token-pool": (
        "GitHub",
        "H, API token sharing",
        "GitHub token rotation is associated with a rate limit.",
        "Check for shared credentials used to exceed quotas. Prefer backoff.",
    ),
    "openai-key-transfer": (
        "OpenAI",
        "3.3(g)",
        "An OpenAI key is passed to a sharing or transfer operation.",
        "Verify the recipient and keep keys inside the authorized account boundary.",
    ),
    "stripe-key-log": (
        "Stripe",
        "3, Stripe Account Security",
        "A Stripe key reference reaches a logging call.",
        "Check the key type, redact it and review who can read these logs.",
    ),
}


def analyze(parsed: ParsedFile, file: EvidenceFile) -> list[Candidate]:
    candidates = []
    for call in parsed.calls:
        operation = call.name.rsplit(".", 1)[-1].lower().replace("_", "")
        names = {re.sub("[^a-z0-9]", "", name.lower()) for name in call.references}
        rule = None
        if "Google Maps" in call.services:
            if operation in {"scrape", "scrapemaps", "bulkdownload", "scrapepages", "scrapeplaces"}:
                rule = "maps-scrape"
            elif operation in {"cache", "savecache", "cacheput"} or call.name.lower() in {
                "cache.set",
                "cache.put",
                "localstorage.setitem",
            }:
                rule = "maps-cache"
        if operation in {"rotateonratelimit", "retrywithnexttoken", "pooltokensforratelimit"} and (
            "GitHub" in call.services or any("githubtoken" in n for n in names)
        ):
            rule = "github-token-pool"
        if operation in {"share", "transfer", "sharekey", "transferkey", "sellkey"} and any(
            n.endswith(("openaikey", "openaiapikey")) for n in names
        ):
            rule = "openai-key-transfer"
        if call.name in {
            "print",
            "console.log",
            "console.error",
            "logger.info",
            "logger.debug",
            "logging.info",
        } and any(n.endswith(("stripesecretkey", "stripeapikey", "stripesecret")) for n in names):
            rule = "stripe-key-log"
        if rule:
            authority, section, observation, action = _RULES[rule]
            candidates.append(
                Candidate(
                    rule,
                    "terms",
                    file.path,
                    call.line,
                    file.digest,
                    authority,
                    section,
                    observation,
                    action,
                )
            )
    return list(dict.fromkeys(candidates))
