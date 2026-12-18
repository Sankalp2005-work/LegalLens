# LegalLens

LegalLens reviews a local checkout for dependency license questions, personal
data flows, credential logging and selected API terms. Each reported item links
a file and line to a verified reference passage and suggests what to check.
A reviewer decides whether action is needed.

[Demo report](web/public/demo/RELEASE_GATE.md) · [Notice inventory](web/public/demo/NOTICES.txt) ·
[Evaluation](docs/FINAL_REPORT.md) · [Scope and limitations](docs/LIMITATIONS_AND_ETHICS.md)

## Web scanner

The optional [React website](web/README.md) scans the default branch of a
public GitHub repository. Paste a link, follow the scan, and inspect findings
or download both files. The Python worker uses local mode with GDPR references.
The sample report works without starting a scan.

Follow the [deployment guide](docs/DEPLOYMENT.md) to host the frontend on
Vercel and the Python API and worker on Render.

After setting up the Python environment below, run these commands from the
project root with Node.js 22.12 or newer installed.

```sh
python -m pip install -r api/requirements.txt
python -m core.knowledge_base.ingest_to_vectorstore
npm ci --prefix web
python -m api
```

Leave the API running on port 8000. In another terminal at the repository root,
run `npm run dev --prefix web`. Open [LegalLens](http://localhost:5173/) or
its [sample report](http://localhost:5173/sample).
The CLI and GitHub Action run independently of the website.

## First scan

Use Python 3.11 or newer. Run these commands from the LegalLens checkout.

```sh
python -m venv .venv
```

Activate with `.\.venv\Scripts\Activate.ps1` in PowerShell or
`source .venv/bin/activate` in Bash. Then install the package and scan the demo.

```sh
python -m pip install -e ".[test]"
legallens scan tests/fixtures/demo --local --cache-dir .local --output .local/demo
```

The demo deliberately exits with **1**. Open `.local/demo/RELEASE_GATE.md` to see
the AGPL dependency, credential log and Maps scraping call. Compare it with
`legallens scan tests/fixtures/clean --local --cache-dir .local -o .local/clean`,
which exits with **0**. See the [demo walkthrough](docs/DEMO.md).

## Review a project

```sh
legallens scan ../my-project --local --framework GDPR --output .local/review
```

| Exit | Status | Meaning |
| --- | --- | --- |
| 0 | PASS | No verified review items in the patterns scanned. Read the coverage warnings. |
| 1 | REVIEW | At least one item needs human review. |
| 2 | INCOMPLETE | An input, parser, index, citation or provider failed, or the command was invalid. |

A completed scan replaces `RELEASE_GATE.md` and `NOTICES.txt` in the output
directory, which defaults to the checkout. Use a separate output directory for
read-only projects. Invalid command options or unwritable destinations can prevent
report creation. Unknown licenses and missing lock information appear as warnings.

- Select a privacy reference with `--framework GDPR` (default), `CCPA` or `DPDP`.
  The scanner checks provision dates against the local scan date. A future
  provision cannot support a current finding.
- Repeat `--exclude relative/directory` to omit specific subtrees. For a self-scan
  use `--exclude tests/fixtures` to omit intentional examples. The walker skips
  links, virtual environments and common generated directories.
- Keep `--cache-dir` in a trusted location. The default is
  `~/.cache/legallens`. Set `LEGALLENS_CACHE` to reuse another directory.
  The examples use `.local` in the trusted LegalLens checkout.

## How it works

```text
Local checkout
  ├── package.json, requirements.txt, Cargo.toml, go.mod → dependency graphs
  └── Python, JS/JSX, TS/TSX → Tree-sitter → bindings, calls and data flows
                          ↓
       License, privacy and API review candidates
                          ↓
       Local MiniLM vectors → ChromaDB → dated source passages
                          ↓
       Proposed review → evidence checks → independent critic
                          ↓
       RELEASE_GATE.md + NOTICES.txt + process exit code
```

The scanner reads project files without running installation scripts or fetching
dependencies. It follows local npm lockfile v2/v3 data, Python `pylock.toml` or
`uv.lock`, `Cargo.lock`, and a saved `go mod graph` export named
`go-mod-graph.txt`. Dependency discovery is broader than license detection.
Only explicit SPDX source comments and reachable npm lock entries provide
license evidence today.

The first scan downloads the [MiniLM ONNX model](https://docs.trychroma.com/docs/embeddings/embedding-functions)
and builds a local index. Subsequent scans reuse unchanged passages. To prefill
the project-local cache, run `python -m core.knowledge_base.ingest_to_vectorstore`
and then pass `--cache-dir .local`. The index contains only the
[bundled references](core/knowledge_base), never the scanned repository.

## Reasoning modes

Local review is deterministic. It validates content hashes, parses cited source
again and checks the selected passage against the dated corpus. No key is needed.
The optional live mode adds a proposal and a separate critic request to Anthropic.

```sh
python -m pip install -e ".[live]"
legallens scan ../my-project --live --env-file /trusted/path/legallens.env --output .local/review
```

Use [the environment template](.env.example). Supply `ANTHROPIC_API_KEY` and
`LLM_MODEL` through the environment or an explicit trusted file. Environment
variables take precedence. `MOCK_LLM=false` enables live mode when neither flag
is supplied. `--local` overrides it. No target environment file is loaded
automatically. Read [what leaves the machine](docs/LIMITATIONS_AND_ETHICS.md)
before enabling a paid provider.

## GitHub Action

The [example workflow](.github/workflows/legallens-ci.yml) checks out the
trusted scanner separately from the code under review. In another project,
replace the scanner repository and revision below with your published fork
and a reviewed commit. Use an Ubuntu runner.

```yaml
name: LegalLens
on: [pull_request]
permissions:
  contents: read
  pull-requests: write
jobs:
  review:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1
        with:
          persist-credentials: false
      - uses: OWNER/Legal-Lens@REVIEWED_COMMIT_SHA
        with:
          path: .
          comment: "true"
```

The [composite action](action.yml) always selects local mode. It uploads reports
before enforcing the exit code and updates one summary comment on eligible
same-repository pull requests. Fork and Dependabot runs skip commenting.
Set `comment: "false"` and remove write permission for read-only use. Configure
a required status check in repository settings if merges should depend on the job.

## Container and tests

```sh
docker build -f cli/Dockerfile -t legallens .
mkdir -p reports
docker run --rm --network none -v "$PWD/tests/fixtures/demo:/repo:ro" -v "$PWD/reports:/reports" legallens
python -m pytest -q
python -m tests.evaluate
```

The container examples use Bash. The image builds its own index and runs as
UID 10001. Give that user write access to the reports mount. The unit suite
uses offline fixtures. The evaluation uses real local embeddings from `.local`
and can download the weights on first use.

LegalLens offers no formal legal advice or indemnification. It performs static
analysis only and no dynamic runtime penetration testing.
