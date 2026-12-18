# LegalLens release gate — REVIEW

Reviewed 2 source files and 1 manifest in local mode. 3 verified review items. 0 dismissed.

## 1. maps-scrape · Google Maps

`maps.ts:2` — A scraping or bulk extraction call targets Maps content.

Confirm the intended use and the terms for this service and region.

[Google Maps Platform Terms of Service, 3.2.3(a)](https://cloud.google.com/maps-platform/terms) · Reviewed 2026-12-17

> scrape Google Maps Content for use outside the Services

## 2. copyleft · AGPL-3.0-only

`package-lock.json:18` (`node_modules/network-helper`) — The declared license expression includes AGPL-3.0-only.

Review modifications, network interaction and the source offer.

[SPDX AGPL-3.0-only, Characters 27649-28451](https://github.com/spdx/license-list-data/blob/v3.29.0/text/AGPL-3.0-only.txt) · v3.29.0

> … your modified version must prominently offer all users interacting with it remotely through a computer network (if your version supports such interaction) …

## 3. credential-log · GDPR

`service.py:6` (source at line 4) — An authentication token may reach a log or console.

Remove or redact the value before logging. Review log access and retention. Check whether the credential identifies a person before applying privacy law.

[General Data Protection Regulation, Article 32(1)(a)](https://eur-lex.europa.eu/eli/reg/2016/679/oj/eng/) · EU 2016/679

> the pseudonymisation and encryption of personal data

This static review cannot certify compliance or provide legal advice or indemnification.
