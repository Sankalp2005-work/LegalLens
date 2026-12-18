# LegalLens Web UI — Antigravity phase plan

**Approved and implemented locally.** See the [web setup and verification guide](web/README.md). This is a separate web project plan. The [scanner phase plan](<LegalLens Pivot — Phase Plan & File Structure.md>) stays unchanged.

A visitor should understand what LegalLens checks, paste one repository link, and get a report that shows where to look and what to do next. All repository access and analysis happen on the server.

## First impression

```text
  LegalLens                                      How it works    Sample report

                    Know what needs review before you ship.

             Spot license, privacy, and API terms issues in your code.
                      See the line, the source, and the next step.

         GitHub repository URL
         ┌───────────────────────────────────────────┬───────────────────┐
         │ https://github.com/owner/repo             │ Scan repository → │
         └───────────────────────────────────────────┴───────────────────┘
         Public repositories  ·  Default branch  ·  No sign-in

                          View a sample report ↓

         SAMPLE FINDING                                         Privacy
         service.py  ·  Line 6
         An authentication token may reach a log.
         Remove or redact the value before logging.       GDPR Art. 32 ↗
```

Keep the opening screen focused on the input. Use a warm ivory background, dark ink text, a deep teal action button, and monospace file references. Give the field a clear focus ring and keep it within a centered 760 px column. On phones, stack the button below the field. Let the first sample finding peek into view on taller screens.

**How it works** opens a short three-step explanation. **Sample report** opens the complete [demo](docs/demo/RELEASE_GATE.md) without starting a job. Keep the sample visibly labeled, including on mobile.

## Proposed first release

- Accept public GitHub HTTPS links and scan the default branch at a specific commit. Defer private repositories, other hosts, branch selection, accounts, and saved history.
- Use React, TypeScript, and Vite for the interface. Add a small FastAPI service and a separate Python worker. Start with a bounded SQLite job queue on one host.
- Reuse the existing local scanner, its default GDPR framework, and both report generators. The CLI and GitHub Action stay available independently.
- Keep reports accessible to the submitting browser for 24 hours through an anonymous session. Delete temporary repository files after every attempt. Show the retention period before submission.

## Phase UI-1 — Design the landing page and sample

Build the responsive landing page and a sample report using the existing [demo fixture](tests/fixtures/demo). Use the same report components for sample and live results. Show a compact summary above the findings and let visitors expand each item for evidence.

**Ready when** a visitor can identify the three checks, find the input, and inspect all three demo findings on desktop and a 360 px phone without submitting a repository.

## Phase UI-2 — Make submission easy

Support paste, Enter, and the scan button. Trim whitespace and normalize a trailing slash or `.git`. Show a specific inline correction for a blank field, a file or branch URL, or an unsupported host. Preserve the input on error. Disable repeat submission while the request is pending.

**Ready when** keyboard and touch users can correct an invalid URL and submit a valid one exactly once. Test the form against a simulated API while the server is under development.

## Phase UI-3 — Connect the scanner safely

The [current scanner](core/scanner.py) works on a local directory. Add a server-side adapter that converts a validated repository into that directory and returns a structured [ScanResult](core/findings.py).

| Request | Expected behavior |
| --- | --- |
| `POST /api/scans` | Validate `repositoryUrl` again, enqueue the job, and return HTTP 202 with an opaque ID. |
| `GET /api/scans/{id}` | Return the current stage, repository, resolved commit when available, and any safe failure message. |
| `GET /api/scans/{id}/report` | Return the completed report as typed JSON, including warnings and analysis errors. |
| `GET /api/scans/{id}/artifacts/{name}` | Serve only `RELEASE_GATE.md` and `NOTICES.txt` from the same result. |

- Require the submitting session on every job read and download. Limit request rates, queue length, concurrent jobs, and runtime.
- Parse only `https://github.com/owner/repo`. Reject credentials, custom ports, and unexpected URL parts. Construct GitHub API requests from validated identifiers. Resolve the default branch to a [commit SHA](https://docs.github.com/en/rest/commits/commits#get-a-commit) and fetch its [archive](https://docs.github.com/en/rest/repos/contents#download-a-repository-archive-tar). Check each [redirect destination](https://cheatsheetseries.owasp.org/cheatsheets/Server_Side_Request_Forgery_Prevention_Cheat_Sheet.html) against approved GitHub hosts.
- Limit file counts and [downloaded and expanded sizes](https://cheatsheetseries.owasp.org/cheatsheets/File_Upload_Cheat_Sheet.html). Reject links and paths escaping the temporary directory. Run analysis in isolation with preloaded references and networking disabled. Never install dependencies or execute repository code.
- Serialize only the fields the UI needs. Exclude raw source text, credentials, local paths, and tracebacks. Generate downloads with the [existing renderers](core/reporting/).

**Ready when** the worker matches the CLI on the same fixtures, rejects unsafe inputs, cleans up after timeouts, and prevents another browser session from accessing a job.

## Phase UI-4 — Show real progress and recovery

Open `/scans/{id}` on acceptance. Poll the job endpoint with backoff and show the reported stage — queued, fetching, scanning, preparing report, or complete. Announce changes to screen readers. Resume after refresh and stop polling on completion, failure, or expiry.

Give clear next steps for an unavailable repository, a size limit, a busy service, and an expired report. Retry a dropped connection using the same job ID. Start a new scan only on an explicit request.

**Ready when** refresh and temporary network loss preserve the job, and a failed download never appears as a clean scan.

## Phase UI-5 — Deliver an actionable report

Lead with the repository, linked commit, outcome, and counts of source files, manifests, and findings. Keep warnings and coverage gaps visible even when the finding count is zero.

| Scanner outcome | What the visitor sees |
| --- | --- |
| `PASS` | No verified findings in the files checked. Show scope and warnings. |
| `REVIEW` | Review items found. Show the findings and recommended actions. |
| `INCOMPLETE` | Some analysis could not finish. Explain why and preserve available findings. |

Offer filters for license, privacy, and API terms. Each finding links to the exact file and line at the scanned commit and shows the observation, suggested action, and cited passage with its source. Include the affected dependency or originating line when available. Render repository text safely.

Offer **Download report**, **Download notices**, and **Scan another repository**. Include a short note that static analysis cannot certify compliance. Keep job failures separate from scanner outcomes.

**Ready when** the demo shows three findings, the [clean fixture](tests/fixtures/clean) passes, and a repository with no supported files shows incomplete coverage. Both downloads match the CLI output for the same inputs.

## Phase UI-6 — Verify and release

Test the full journey from URL to downloads, including session isolation, expiry, worker restarts, and cleanup. Check keyboard navigation, contrast, visible focus, long paths, and status labels that work without color. Serve the app and API on one origin. Track job duration and failures without logging source code or submitted URLs.

**Ready when** a staging scan of a known public repository matches a local scan of the same commit, the existing scanner tests pass, and the web service can be rolled back independently.

## Proposed file structure

```text
web/
  src/
    pages/          Home, Scan, SampleReport
    components/     RepositoryForm, ScanProgress, Report, Finding
    api/            Typed requests and report models
    styles/         Shared colors, typography, responsive layout
  tests/            Form, report, and browser journey tests
api/
  main.py           Routes and session checks
  jobs.py           Queue, status, expiry
  repository.py     GitHub validation and safe extraction
  worker.py         Scan execution and cleanup
  reports.py        JSON mapping and artifact generation
  tests/            API, isolation, and scanner parity tests
core/               Existing shared scanner and reporting code
```

The first release uses public GitHub repositories, a local Python worker, and 24-hour report retention. Public hosting is a separate deployment step.
