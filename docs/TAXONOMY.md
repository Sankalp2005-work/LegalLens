# Review scope and taxonomy

The GitHub Action runs the same scanner as the CLI. The scanner parses Python,
JavaScript and TypeScript, including JSX and TSX. It can read dependency
manifests for Rust and Go without parsing their source. C and C++ are deferred.

[The shared vocabulary](../core/taxonomy.py) lists the exact identifiers in scope.
These labels describe what to review. They do not decide whether a project can ship.

## Dependency licenses

Use the [SPDX License List](https://spdx.org/licenses/) for identifiers.
Keep each declared [license expression](https://spdx.github.io/spdx-spec/v2.3.1/SPDX-license-expressions/)
intact, including version choices, alternatives, and exceptions.

| Review group | Initial license families | Context to collect |
| --- | --- | --- |
| Strong copyleft | GPL 2.0 and 3.0 | How the project combines and distributes the component |
| Network copyleft | AGPL 3.0 | Modifications and how users interact with the service |
| Weak copyleft | LGPL 2.0, 2.1, and 3.0, MPL 2.0 | Library linking for LGPL or changes to covered files for MPL |
| Permissive | MIT, Apache 2.0, BSD 2-Clause and 3-Clause | Copyright statements, license text, and notices |

For example, `MIT OR GPL-3.0-only` offers a choice. A report that drops the MIT
branch could mislead a reviewer. Missing or unfamiliar licenses stay unresolved.
A dependency name or license family alone cannot establish a conflict.

## Sensitive data flows

| Category | Evidence to look for |
| --- | --- |
| Contact details | An email address or phone number passed to a logger or external API |
| Government identifiers | An SSN or Aadhaar number included in a payload or log message |
| Credentials | An authentication token exposed in a log or sent to an unexpected destination |

Record the source, destination, and relevant file locations without copying raw
personal data or credentials into reports. A variable name alone is a weak signal.
For example, `logger.info(email)` suggests a flow to inspect. A declaration of
`email` alone gives no evidence of where the value went.

The initial privacy references are the EU [GDPR](https://commission.europa.eu/law/law-topic/data-protection/legal-framework-eu-data-protection_en),
California [CCPA](https://oag.ca.gov/privacy/ccpa), and India's
[DPDP Act](https://www.indiacode.nic.in/indiacode/handle/123456789/22037?view_type=browse).
Reviewers need deployment and processing context to assess applicability.
Track tokens separately, since a credential may belong to a service account.

## API terms

The first checks cover GitHub token pooling associated with rate limits,
OpenAI key transfer, Google Maps scraping or caching, and Stripe key logging.
They use specific call patterns and service indicators. An SDK import alone
does not establish how the project uses the service. Compare the behavior
with the agreement that governs the actual account.

## Evidence required for a finding

A reported finding needs a repository path and line, the observed behavior,
and a verifiable passage from the relevant license, law, or terms. If the
evidence is incomplete, leave the question open for review. A scan with no
verified findings cannot certify compliance.
