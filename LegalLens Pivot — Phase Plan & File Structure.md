# LegalLens Pivot: Phase Plan & File Structure

**From:** Legal Lens — an Indian legal Q&A chatbot (React + FastAPI)\
**To:** LegalLens — an AI compliance agent for codebase legal/policy audit (RAG + AST + CI/CD)

These are two different products that happen to share a name. The old repo is a consumer-facing legal-advice search assistant. The synopsis describes a developer-tooling compliance scanner that reads *source code*, not legal questions typed by a citizen. Almost nothing in the old domain logic carries over — what carries over is the *engineering pattern*: FastAPI/Python project layout, a Pydantic-validated LLM wrapper, a JSON-then-vector knowledge base idea, and Docker/CI scaffolding.

---

## 1. Old vs New, side by side

|  | Old: Legal Lens | New: LegalLens (per synopsis) |
| --- | --- | --- |
| **Domain** | Indian legal procedure Q&A for end users | Compliance audit of a software repository |
| **Input** | A typed natural-language question (English/Hindi/Hinglish) | A git repository: source files + dependency manifests |
| **Core logic** | TF-IDF + fuzzy match against 12 curated topics, LLM only as fallback | Tree-sitter AST parsing + dependency graph + RAG over legal corpora + LLM reasoning, always |
| **Knowledge base** | 12 hand-written topic objects (steps, documents, authority) | SPDX license texts, GDPR/CCPA/DPDP clauses, API ToS corpus, embedded in a vector store |
| **“Retrieval”** | None really — just TF-IDF ranking of 12 topics | Genuine RAG: embedding similarity search over a large legal corpus |
| **Output** | A conversational answer with sources/disclaimer | `RELEASE_GATE.md` + `NOTICES.txt`, PR comments, CI pass/fail |
| **Interface** | React chat UI + REST API | CLI tool + GitHub Action (no end-user web UI required by the synopsis) |
| **Safety mechanism** | Prompt-injection keyword filter, legal-topic keyword gate | Adversarial **critic agent** that rejects any finding lacking a verified source citation |
| **Users** | General public asking legal questions | Developers / CI pipelines / autonomous coding agents |

**Bottom line:** this isn’t a refactor, it’s a rewrite with a few components salvaged. Plan accordingly.

---

## 2. One decision to make before Phase 1

The synopsis’s architecture and scope sections name a **CLI tool and GitHub Action** as the interface (section 4.6, section 5, Figure 1’s top module). There is no requirement for an end-user web app. That means:

- The entire `frontend/` directory (React chat UI, search history, feedback widgets) has no equivalent in the new system and should be **dropped**, not migrated.
- The FastAPI `main.py` web server is only needed if you *also* want a hosted dashboard to browse past `RELEASE_GATE.md` reports. That’s not in scope per the synopsis — treat it as an optional Phase 8+ stretch goal, not part of the core 16-week plan below.

If you did want to keep a thin report-viewer dashboard, say so and I’ll fold a `dashboard/` phase back in — the plan below assumes CLI + GitHub Action only, matching the synopsis exactly.

---

## 3. File-by-file reuse map

| Old file | Disposition | Why |
| --- | --- | --- |
| `backend/app/main.py` | **Discard** | FastAPI Q&A endpoints (`/api/ask`, `/api/feedback`, rate limiter) have no role in a CLI/CI tool |
| `backend/app/llm/client.py` | **Adapt → `core/reasoning/compliance_llm.py`** | The thin Anthropic wrapper (env-based key, mock mode, timeout/retry) is a good pattern to reuse for the compliance reasoning LLM and the critic LLM |
| `backend/app/llm/prompts.py` | **Replace contents, keep the file’s role** | Old prompt was a single legal-Q&A fallback system prompt; new system needs 2+ prompt templates (reasoning over license/PII/ToS vectors, and the critic’s citation-check prompt) |
| `backend/app/nlp/normalizer.py`, `spellfix.py`, `ranker.py`, `hinglish_map.json` | **Discard entirely** | TF-IDF/fuzzy topic matching and Hinglish spelling correction are specific to fielding typed human questions — irrelevant once input is source code |
| `backend/app/data/knowledge_base.json` | **Discard content, keep the idea** | The “structured JSON → searchable” pattern reappears as the SPDX/GDPR/ToS corpus, but now it must be embedded into a vector store, not TF-IDF-ranked |
| `backend/tests/test_normalizer.py`, `test_spellfix.py`, `test_llm.py`, `test_accuracy.py`, `eval_set.csv` | **Discard**, replace with new eval harness | Old eval measured topic-matching accuracy on 120 Q&A pairs; new eval needs precision/recall/F1 and citation-accuracy on sample repos with planted violations (synopsis §12) |
| `backend/Dockerfile` | **Adapt** | Reuse the Docker pattern, but the entrypoint becomes the CLI, not `uvicorn` |
| `backend/.env.example` | **Adapt** | Keep the “never put keys in frontend, load via dotenv” pattern for `ANTHROPIC_API_KEY` / `LLM_MODEL` |
| `frontend/**` (all of it) | **Discard** | No web UI in scope (see §2) |
| `docs/LIMITATIONS_AND_ETHICS.md` | **Keep, rewrite content** | Every project needs this; the new one must state “not formal legal advice or indemnification” and “no dynamic runtime penetration testing” per the synopsis’s explicit Out-of-Scope line |
| `README.md` | **Discard, rewrite from scratch** | Entirely different setup, architecture diagram, and usage instructions |

---

## 4. Target file structure (new repo)

```text
LegalLens/
├── .github/
│ └── workflows/
│ └── legallens-ci.yml        # Example consumer workflow
├── action.yml                  # Composite GitHub Action wrapping the CLI
├── cli/
│ ├── __init__.py
│ ├── main.py                   # Typer/Click entrypoint: `legallens scan <repo>`
│ └── config.py                 # Loads .env, scan options, output paths
├── core/
│ ├── __init__.py
│ ├── ingestion/
│ │ ├── repo_loader.py          # Clone/mount + file-tree walk (§8.1)
│ │ └── manifest_parser.py      # package.json, requirements.txt, Cargo.toml, go.mod (§8.2)
│ ├── ast/
│ │ ├── tree_sitter_engine.py   # Tree-sitter parsing, Python/JS/TS/C++ (§7.2)
│ │ └── data_flow_tracker.py    # Source→sink tracing for email/ssn/auth_token (§7.5)
│ ├── knowledge_base/
│ │ ├── spdx_license_texts/     # Canonical SPDX corpus
│ │ ├── gdpr_ccpa_dpdp_clauses/
│ │ ├── api_tos_corpus/
│ │ └── ingest_to_vectorstore.py
│ ├── rag/
│ │ ├── embeddings.py           # text-embedding-3-small / BGE-large-en
│ │ ├── vector_store.py         # ChromaDB/Qdrant wrapper (§7.3)
│ │ └── retriever.py            # Dense query construction per flagged pattern (§8.3)
│ ├── analyzers/
│ │ ├── license_matcher.py      # SPDX viral-infection triage (§7.4)
│ │ ├── pii_flow_analyzer.py    # GDPR/CCPA/DPDP exposure detection (§7.5)
│ │ └── api_tos_evaluator.py    # Semantic ToS constraint matching (§7.6)
│ ├── reasoning/
│ │ ├── compliance_llm.py       # Multi-vector LLM reasoning (§8.4) — adapted from old llm/client.py
│ │ └── critic_gate.py          # Adversarial citation-verification gate (§8.5)
│ └── reporting/
│   ├── release_gate_report.py  # RELEASE_GATE.md generator
│ └── notices_generator.py    # NOTICES.txt generator
├── tests/
│ ├── fixtures/                   # Sample repos with planted violations
│ ├── test_manifest_parser.py
│ ├── test_ast_engine.py
│ ├── test_license_matcher.py
│ ├── test_pii_flow_analyzer.py
│ ├── test_api_tos_evaluator.py
│ └── test_critic_gate.py
├── docs/
│ └── LIMITATIONS_AND_ETHICS.md   # Rewritten for the new scope
├── Dockerfile                      # Adapted from backend/Dockerfile
├── .env.example                    # Adapted from backend/.env.example
├── requirements.txt
├── pyproject.toml
└── README.md                       # Rewritten from scratch
```

---

## 5. Phase plan (16 weeks, matching the synopsis’s own Gantt chart)

### Phase 1 — Requirement Analysis & Legal Taxonomy Definition (Weeks 1–2)

- Lock the scope decision in §2 (CLI + Action, no web UI) in writing so later phases don’t drift back toward the old chat-app shape.
- Define the legal taxonomy: which SPDX licenses matter for viral-infection checks (GPL-2.0/3.0, AGPL-3.0, LGPL, MPL vs MIT/Apache/BSD), which PII categories to track (email, phone, SSN/Aadhaar-equivalents, auth tokens), which regulations (GDPR, CCPA, DPDP), and which languages to support first (Python and JS/TS before C/C++, since tree-sitter grammars and ecosystems are most mature there).
- **Remove:** `frontend/**`, `backend/app/nlp/**`, `backend/app/data/knowledge_base.json`, `backend/app/main.py`.
- **Add:** repo skeleton (empty folders above), `pyproject.toml`, draft `README.md`.

### Phase 2 — AST Parser & Manifest Extractor Engine Development (Weeks 3–4)

- Build `core/ingestion/manifest_parser.py`: parse `package.json`, `requirements.txt`, `Cargo.toml`, `go.mod`; resolve the transitive dependency graph.
- Build `core/ast/tree_sitter_engine.py`: wire up tree-sitter grammars for Python/JS/TS (C/C++ can follow later); extract function calls, variable bindings, imports.
- Build `core/ast/data_flow_tracker.py` skeleton: mark variables named/typed like `email`, `ssn`, `auth_token` as sensitive sources, and outbound HTTP/log calls as sinks.
- **Add:** `tests/test_manifest_parser.py`, `tests/test_ast_engine.py`.
- **Dependencies to add:** `tree-sitter`, `tree-sitter-languages`, `packageurl-python`, `tomli`.

### Phase 3 — Legal Knowledge Base Curation & Vector DB Ingestion (Weeks 5–6)

- Curate the SPDX license text corpus, GDPR/CCPA/DPDP clause excerpts, and a sample API ToS corpus (a handful of major APIs to start: GitHub, OpenAI, Google Maps, Stripe).
- Build `core/rag/embeddings.py` and `core/rag/vector_store.py` (ChromaDB is the simpler local option for a student project; Qdrant if you want a server-based setup).
- Build `core/knowledge_base/ingest_to_vectorstore.py` to load and embed the corpus once.
- **Decision point:** a cloud embedding API (`text-embedding-3-small`) sends code-derived queries off-machine; a local model (`BGE-large-en`) keeps everything on-device, which matters if “PII flow tracking” is itself a privacy-sensitive feature. Worth a line in the report either way.

### Phase 4 — RAG Retrieval & Multi-Vector Reasoning Logic (Weeks 7–9)

- Build `core/rag/retriever.py`: construct a dense query per flagged code pattern or license configuration and retrieve top-k legal clauses.
- Build the three analyzers: `license_matcher.py`, `pii_flow_analyzer.py`, `api_tos_evaluator.py`.
- Build `core/reasoning/compliance_llm.py`, adapting the old `llm/client.py` wrapper (env-based key, mock mode, timeout+retry) to call the LLM with retrieved context across all three vectors.
- Rewrite `core/reasoning/prompts.py` (successor to old `llm/prompts.py`) with reasoning templates per vector.
- **Add:** `tests/test_license_matcher.py`, `test_pii_flow_analyzer.py`, `test_api_tos_evaluator.py`.

### Phase 5 — Critic Verification Gate & Hallucination Filter (Weeks 10–11)

- Build `core/reasoning/critic_gate.py`: a second LLM call that checks every proposed finding against the actual source file/line and the retrieved legal snippet, rejecting anything without a verifiable citation.
- Stand up an eval harness analogous to the old `tests/eval_set.csv` idea, but now built from sample repositories with known, planted violations (an AGPL-linked dependency, a logged auth token, a scraping call against a ToS that forbids it) instead of 120 Q&A pairs.
- **Add:** `tests/fixtures/` (planted-violation sample repos), `tests/test_critic_gate.py`.

### Phase 6 — CI/CD GitHub Action & CLI Integration (Weeks 12–13)

- Build `cli/main.py` (Typer or Click) exposing `legallens scan <path>`.
- Build `action.yml` as a composite GitHub Action that runs the CLI inside CI, posts PR comments, and sets a pass/fail status check.
- Build `core/reporting/release_gate_report.py` (`RELEASE_GATE.md`) and `notices_generator.py` (`NOTICES.txt`).
- Adapt `Dockerfile` from the old `backend/Dockerfile`: same layering approach, but the entrypoint runs the CLI instead of `uvicorn`.

### Phase 7 — System Testing & Precision Evaluation (Weeks 14–15)

- Run the full fixture suite; compute precision, recall, F1, citation-accuracy rate, and scan latency exactly as defined in the synopsis’s §12 formulas.
- Tune the critic gate’s strictness against the false-positive rate found during testing.

### Phase 8 — Documentation, Final Report & Submission (Week 16)

- Rewrite `README.md` end to end (architecture diagram, CLI usage, GitHub Action usage — none of the old Render/Vercel/Railway web-deploy instructions apply).
- Rewrite `docs/LIMITATIONS_AND_ETHICS.md` to state plainly that the tool gives no formal legal advice or indemnification and performs no dynamic runtime penetration testing (per the synopsis’s explicit Out-of-Scope line).
- Finalize the project report and demo.

---

## 6. Open questions worth settling early

- **Languages for v1:** synopsis lists Python, JS/TS, C/C++ — recommend shipping Python + JS/TS first and listing C/C++ as a stretch goal, since tree-sitter support and PII-pattern idioms (e.g. logging frameworks) are better documented there.
- **Vector DB choice:** ChromaDB (embedded, zero-ops) vs Qdrant (separate service) — ChromaDB is the lower-friction choice for a solo/small-team student project.
- **Embedding model:** cloud vs local (see Phase 3 decision point).
- **Keep or drop a report-viewer web UI:** the synopsis doesn’t ask for one; dropping it fully justifies retiring `frontend/` and simplifies the whole plan.
