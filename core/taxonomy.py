"""Initial review scope. Membership alone never establishes a violation."""

SOURCE_LANGUAGES = ("python", "javascript", "typescript")

# Keep credentials distinct from personal identifiers. Both need careful handling.
PII_CATEGORIES = ("email", "phone", "ssn", "aadhaar")
CREDENTIAL_CATEGORIES = ("auth_token",)
PRIVACY_FRAMEWORKS = ("GDPR", "CCPA", "DPDP")

# Preserve the SPDX version choice. An unknown ID has no default group.
LICENSE_GROUPS = {
    "strong_copyleft": (
        "GPL-2.0-only",
        "GPL-2.0-or-later",
        "GPL-3.0-only",
        "GPL-3.0-or-later",
    ),
    "network_copyleft": ("AGPL-3.0-only", "AGPL-3.0-or-later"),
    "weak_copyleft": (
        "LGPL-2.0-only",
        "LGPL-2.0-or-later",
        "LGPL-2.1-only",
        "LGPL-2.1-or-later",
        "LGPL-3.0-only",
        "LGPL-3.0-or-later",
        "MPL-2.0",
    ),
    "permissive": ("MIT", "Apache-2.0", "BSD-2-Clause", "BSD-3-Clause"),
}
