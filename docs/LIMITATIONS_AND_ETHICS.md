# Limitations and responsible use

LegalLens is a static review aid. It provides **no formal legal advice or
indemnification** and performs **no dynamic runtime penetration testing**.
A reported item means a code pattern and a source passage warrant review.
Neither a passing scan nor a high similarity score establishes compliance.

## What the scanner can miss

- Tree-sitter covers Python, JavaScript, JSX, TypeScript and TSX. C and C++,
  dynamically generated code, most framework behavior and runtime configuration
  are outside this release. A partial syntax tree makes the scan incomplete.
- Source labels use identifier and type names. Aliases, uncertain control flow,
  reused names and incomplete sanitization models can produce false alarms or
  missed flows. The tracker follows simple assignments and one direct helper
  call in the same file. It cannot reconstruct an entire application.
- The credential check flags logging. An account token might have no relation to
  an identifiable person. Check ownership, destination and exposure before
  applying a privacy provision. The scanner does not determine jurisdiction,
  consent, legal basis, processing purpose or whether a recipient is authorized.
- API checks cover specific operations and identifiers. An apparent cache
  write or scraping operation may be permitted by an applicable exception.
  Review the customer's contract, region, service tier and current terms.
- Dependency graphs depend on local evidence. An unresolved graph can contain
  additional packages. Python, Go and Cargo packages may be listed with unknown
  licenses. License headers and npm metadata can be stale or wrong. A copyleft
  identifier prompts review of use, linking, modifications or distribution.
  It cannot establish incompatibility on its own.
- The notice inventory cannot reconstruct missing copyright notices,
  attributions or upstream NOTICE files. Obtain them from the actual release
  artifacts. Confirm dual-license choices and exceptions before shipping.

## Evidence and time

The bundled corpus covers [selected sources](TAXONOMY.md). The privacy and API
excerpts are short snapshots checked on 17 December 2026. Follow the citation to
read the full text and verify applicability and amendments. The scanner excludes
future-dated privacy passages. In particular, the selected DPDP clauses are
scheduled for 13 May 2027 under
[G.S.R. 843(E)](https://upload.indiacode.nic.in/showfile?actid=AC_CEN_45_0_00003_2023-22_1763464807080&filename=c56ceae6c383460ca69577428d36828b.pdf&type=hindinotification#page=2).
An otherwise relevant candidate with no eligible source makes the scan incomplete.

The deterministic verifier checks file contents, locations and stored passages.
Only the live mode adds a second model call. Both model responses can be wrong,
and a veto can hide a valid issue. Inspect dismissals, warnings and the actual
repository before making a release decision. An incomplete scan warrants a rerun.

## Privacy and trust boundaries

Use a trusted installation, cache and output directory. Treat the checkout as
untrusted input. Review only repositories you have permission to inspect.
For unfamiliar repositories use a read-only mount and the network-disabled
container. The file walker has a fixed directory exclusion list and does not
implement every Git ignore rule.

Local mode downloads model weights on first use. It runs inference on the CPU
and stores the legal corpus and vectors locally. It does not send source code to
an inference provider. No remote repository cloning or package installation
takes place during analysis.

Live mode sends Anthropic a digest-based evidence ID, line numbers, rule and
category descriptions, proposed review action and selected public passages.
The critic also receives the model proposal and a structural rendering of the
cited line with words and numbers masked. This still discloses aspects of the
project. Obtain authorization for this data transfer and consider provider
retention, costs and regional processing rules. Store keys outside the checkout.

Reports contain paths, package names, versions, line numbers and license data.
Treat them as internal records. The GitHub Action uploads them as workflow
artifacts and can post a status and link on the pull request. Limit repository
and artifact access, configure retention and disable comments where necessary.
