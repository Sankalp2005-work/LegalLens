# Run the LegalLens demo

Use the [installation instructions](../README.md#first-scan) and start in the
LegalLens project root. The fixtures contain synthetic code. The scanner reads
them without executing the example calls.

## 1. See a release that needs review

```sh
legallens scan tests/fixtures/demo --local --cache-dir .local -o .local/demo
```

Expect exit code **1**. Open the [saved release gate](../web/public/demo/RELEASE_GATE.md)
and compare the observations with the source.

| Evidence | What to check |
| --- | --- |
| [maps.ts, line 2](../tests/fixtures/demo/maps.ts#L2) | A scraping call uses a Maps endpoint. Check the permitted use and exceptions. |
| [package-lock.json, line 18](../tests/fixtures/demo/package-lock.json#L18) | Follow the MIT widget to its AGPL dependency. Verify modifications, network access and applicable source obligations. |
| [service.py, lines 4–6](../tests/fixtures/demo/service.py#L4-L6) | The token passes through an alias into a logger. Remove the logged value and evaluate whether it identifies a person. |

The [notice inventory](../web/public/demo/NOTICES.txt) lists both packages and reference
texts. Confirm attribution and notice obligations with the upstream artifacts.

## 2. Compare the controls

```sh
legallens scan tests/fixtures/clean --local --cache-dir .local -o .local/clean
legallens scan tests/fixtures/aggregate --local --cache-dir .local -o .local/aggregate
```

Both commands should exit **0**. The clean checkout uses a token for an
authentication header. The aggregate example logs only a length. Its report
should show one dismissal. A pass applies only to the checks that ran.

## 3. Reproduce the measurements

```sh
python -m pytest -q
python -m tests.evaluate
```

Compare the counts with the [final report](FINAL_REPORT.md). Elapsed time
depends on the machine and cache state. No Anthropic key or GitHub token is
required for this demonstration.
