# LegalLens 0.1.0 — project report

17 December 2026

## Outcome

LegalLens reads a local repository and produces a release gate and a third-party
notice inventory. The [demo](DEMO.md) shows three decisions a reviewer can make
from one scan. It identifies a credential reaching a log, a Maps extraction call
and a transitive dependency declaring AGPL. The report links each observation
to source evidence and a specific reference passage.

The earlier product ranked 120 natural-language questions against 12 legal
topics. That accuracy measure did not test code or citations. This release
keeps the provider timeout and retry approach, replaces the chatbot with
static analysis and evaluates review items against labeled source locations.

## Implementation by phase

| Phase | Delivered |
| --- | --- |
| 1. Scope | [Review taxonomy](TAXONOMY.md) and a Python package for CLI and CI use |
| 2. Extraction | Four manifest readers, local dependency graphs, Tree-sitter parsing and data flow tracking |
| 3. Reference corpus | 17 SPDX texts, 9 privacy excerpts and 8 API terms excerpts, stored as 685 citable passages |
| 4. Reasoning | Three analyzers, local vector search constrained by authority and effective date, optional structured Anthropic proposals |
| 5. Verification | File digests, line checks, repeat parsing, citation matching, model vetoes and a local verification path |
| 6. Delivery | Click CLI, [composite action](../action.yml), [workflow](../.github/workflows/legallens-ci.yml), [CLI Dockerfile](../cli/Dockerfile) and both reports |
| 7. Evaluation | Nine small repositories, hand-labeled expectations, recorded before and after measurements |
| 8. Handoff | Installation and architecture in the [README](../README.md), [limitations](LIMITATIONS_AND_ETHICS.md), demo and this report |

### How evidence is handled

The index uses local MiniLM CPU inference and ChromaDB. Six pairs of SPDX variants
share identical texts, so the initial 685 citations require only 380 distinct
embedding inputs. Each version choice retains its own provenance. The license
loader checks hashes against the [SPDX snapshot](../core/knowledge_base/spdx_license_texts/index.json).

A candidate selects a review category and authority. The retriever ranks passages
for that authority and retains up to three with the requested section or license
phrase. The selected passage must match the bundled corpus. A result based on
changed code, an unknown citation or a failed provider becomes an incomplete
check. When a critic vetoes a validly cited proposal, the report records the
dismissal count. Live model prose is never inserted directly into a report.

## Evaluation

The [harness](../tests/evaluate.py) uses a fixed set of 12 positive labels across
six repositories and three negative controls. Run `python -m tests.evaluate`
from the project root with the virtual environment active. It runs the local
scanner, including the real CPU encoder and ChromaDB, without sending source to
a provider. Every fixture directory must have labels. An incomplete scan aborts
the measurement.

| Metric | [Baseline](evaluation-baseline.json) | [Final](evaluation.json) |
| --- | ---: | ---: |
| True positives | 11 | 12 |
| False positives | 1 | 0 |
| False negatives | 1 | 0 |
| Precision | 91.67% | 100% |
| Recall | 91.67% | 100% |
| F1 | 91.67% | 100% |
| Citation accuracy | 11/12 | 12/12 |
| Mean scan latency | 87.42 ms | 103.44 ms |
| Median scan latency | 61.14 ms | 66.39 ms |

The baseline incorrectly treated `print(len(email))` as disclosure of the
address. The verifier now distinguishes a length-only argument from the address
itself. The baseline also missed a direct forwarding call to a small logging
helper. The tracker now recognizes a single parameter passed to the only call in
a module-level helper. The expected labels stayed unchanged.

**These are tuning-set results.** The fixtures motivated the changes. This small
sample does not measure performance on independent repositories or predict legal
accuracy. The measured latency increased. Independent repeated benchmarks would
be needed to attribute that difference to a particular change.

### Definitions and timing

The plan refers to a separate synopsis section 12. That document was unavailable
in the project, so these operational definitions make the measurements reproducible.

- A true positive matches one unused label by repository, rule, path and line.
  An extra report counts as a false positive. An unused label counts as a miss.
- Precision is TP / (TP + FP). Recall is TP / (TP + FN).
  F1 is 2TP / (2TP + FP + FN). These are pooled counts across the suite.
- Citation accuracy is the number of reported items matching a label, the
  expected authority and section or license phrase, and a verified corpus record,
  divided by all reported items. An empty denominator yields an undefined metric.
- Latency uses the elapsed wall time to walk the repository, parse, analyze,
  retrieve, verify and render both reports in memory. It excludes installation,
  index initialization, model warm-up, process startup and report file writes.
  One warm process shares a query cache across repositories. Each observation
  is one run on Windows with Python 3.11.7. See the JSON files for per-case times.

## Release checks and remaining limits

The test suite covers changes to source evidence, invented citations, critic
vetoes, malformed provider output, clean and incomplete exit codes, versioned
licenses and offline persistence. The live provider protocol was exercised with
test responses. No paid inference or remote GitHub run was used. Workflow
validation and a simulated PR comment API cannot verify a repository's actual
permissions or branch rules.

Before wider use, independently label larger repositories, expand the legal
corpus, review jurisdiction and service-specific exceptions, and assess cross-file
flows. A verified citation anchors an observation. A qualified reviewer still
needs to assess its consequences.
