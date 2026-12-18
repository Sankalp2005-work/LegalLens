"""Check the shared vocabulary before using it in analyzers."""

from packaging.licenses import canonicalize_license_expression

from core.taxonomy import CREDENTIAL_CATEGORIES, LICENSE_GROUPS, PII_CATEGORIES


def test_license_groups_use_distinct_spdx_identifiers() -> None:
    assert LICENSE_GROUPS
    seen: set[str] = set()
    for group, identifiers in LICENSE_GROUPS.items():
        assert identifiers, f"Empty license group: {group}"
        for identifier in identifiers:
            assert identifier not in seen, f"Duplicate license: {identifier}"
            assert " " not in identifier and not identifier.startswith("LicenseRef-")
            assert canonicalize_license_expression(identifier) == identifier
            seen.add(identifier)


def test_credentials_have_separate_labels_from_personal_identifiers() -> None:
    assert set(PII_CATEGORIES).isdisjoint(CREDENTIAL_CATEGORIES)
