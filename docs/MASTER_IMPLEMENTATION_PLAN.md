# MASTER IMPLEMENTATION PLAN — AI Codebase Archaeologist

**Last Updated:** 2026-12-07
**Baseline Backup:** Preserved in scratch archive (`baseline_root.zip`, `baseline_frontend.zip`).
**Core Product Pillars:** UNDERSTAND — INVESTIGATE — IMPROVE.

---

## 0. Audit Summary of Existing Codebase

### Verified Existing & Working Modules
| Module / Area | Status | Notes |
|---|---|---|
| Authentication & Tenant Isolation (`backend/app/auth.py`, `auth_models.py`, `auth_routes.py`, `hardening.py`, `access_policy.py`) | Working | JWT with `jti` revocation, `AuthSession`, `AuthAuditLog`, GitHub/Google OAuth, Magic Link, dev-only login, GitHub App installation endpoints, rate limiting, SSRF & ZIP path traversal/bomb protection. Gap: SSE `/api/jobs/{id}/stream` needs cookie/token support for `EventSource` on owned repos. |
| Core Models & DB (`backend/app/models.py`, `database.py`, `migrations/`) | Working | PostgreSQL + SQLAlchemy models (`Repository`, `Snapshot`, `AnalysisJob`, `CodeFile`, `Symbol`, `Dependency`, `Chunk`, `CommitRecord`, `CommitChangeStat`, `Finding`, `PullRequest`, `ChatMessage`). Gaps: `Repository.display_name` for custom project names; persistent `EvidenceNote` table for Evidence Notebook; persistent `ResearchStudy` / `ResearchItem` or manifest support. |
| Parser Worker (`parser-worker/worker/*`) | Working | `FOR UPDATE SKIP LOCKED` job claim, shallow git clone, secret/binary/symlink scanner, Python AST + conservative JS/TS parser, import resolution, symbol-aware chunking, hash vector + optional Ollama `bge-m3` embeddings, git history + GitHub PR metadata, static findings (large file, large symbol, high coupling, dependency cycles). Gaps: `job.current_file` and `job.logs_json` not populated during pipeline; `findings.py` lacks complexity/duplicate/churn+complexity metrics. |
| Retrieval (`backend/app/retrieval.py`, `intelligence.py`, `semantic.py`) | Working | BM25 + Cosine + RRF + 1-hop graph expansion + `valid_source_slice` + `citation_ids_valid`. Gaps: intent-adaptive retrieval (AST/Git/Graph/Docs routing), reranking stage, Git history retrieval in Q&A. |
| LLM Layer (`backend/app/llm/*`) | Working | `OpenAICompatibleClient`, `MockLLMClient`, `CustomLocalModelClient`, `registry.py`, `chat_provider.py`. Gaps: bounded retry/concurrency/health-check for Ollama multi-user readiness, Qwen3 `<think>` tag stripping & robust JSON parsing. |
| Website Agent & Chat (`backend/app/website_agent.py`, `chat_router.py`) | Working | Allowlisted navigation (`FEATURES`), SSE streaming, grounded `[E#]` citation validation, per-user/repo `ChatMessage` history. Gaps: full context-aware Archie (page/repo/SHA/file/symbol), structured tool calling & action registry, collapsible Archie sidebar. |
| Research Pipeline (`research/*`, `backend/app/research_data.py`, `research_router.py`, `frontend/app/research/page.tsx`) | Partial | Flask 3.1.0 & Click 8.1.8 config, `two_repos.py` clone/generate/split, `train_lora.py` QLoRA NF4, `merge_adapter.py`, `evaluate_model.py`, `evaluate_retrieval.py`, `/research` UI. Gaps: structured output schema (7.4), near-duplicate & adversarial samples (README mismatch, insufficient evidence, prompt injection), manifest/stats, resume/early-stopping/model-card in `train_lora.py`, Colab notebook, `/research` experiment log & model comparison viewer. |
| Frontend Workspace (`frontend/app/*`) | Partial | Next.js 15 + React 19, EN/VI i18n, Light/Dark peel theme, `ApprovedHome`, `RepositoryLibrary`, `RepoPanels`, `DependencyMap`, `DiscoveryStudio`, `FeatureEvidencePanel`, `ReportExportModal`. Gaps: custom project name on Home/Library, enhanced Feature Journey (JS/TS + Python multi-step trace), Change Lab symbol hints & test suggestions, Code Time Machine file history & snapshot diff, persistent Evidence Notebook, collapsible workspace sidebar, complete UI polish & typecheck/build verification. |
| Benchmarks (`benchmarks/*`) | Stub | Only 4 template questions in `questions.csv` and 1 row in `impact_cases.csv`. Needs >=40 curated Q&A, >=10 impact cases, 4 controlled experiment runners, P50/P95 latency. |

---

## 1. P0 — Mandatory Foundation & Priority Research Requirements

| ID | Task | Status | Acceptance Criteria |
|---|---|---|---|
| P0-1 | Audit source, create baseline backup, set up `.venv` & run baseline test suites | `done` | `.venv` created; `backend`, `parser-worker`, `research` pytest suites pass; `MASTER_IMPLEMENTATION_PLAN.md` created. |
| P0-2 | Fix startup, `.env` / Ollama integration & LLM resilience | `done` | `/api/llm/health` added; bounded retry, concurrency semaphore, Qwen3 `<think>` stripping, robust JSON parsing in `propose_edit`. |
| P0-3 | Security & DB schema upgrades | `done` | `Repository.display_name` + `EvidenceNote` table + `V005` migration + `/api/repos/{id}/notes` CRUD + SSE cookie auth. |
| P0-4 | Worker pipeline & core analysis completeness | `done` | `pipeline.py` logs phases/current_file & checks cancellation; `findings.py` adds cyclomatic complexity, suspicious duplicates, priority/impact/plan/risk/tests. |
| P0-5 | **NEW LLM Research Pipeline (Two Repos, Two Inputs, One LLM)** | `done` | 11-field `STRUCTURED_OUTPUT_FIELDS`, adversarial candidates, `compute_dataset_stats`, near-duplicate dedup, real Flask & Click clone + 56 candidates verified. |
| P0-6 | **AI Research Workspace (`/research`)** | `done` | Study name, 2 repos, side-by-side Code+Description, task filter, `/api/research/split-preview`, JSONL split export, training/eval log viewer. |
| P0-7 | **Training, Evaluation & Ollama Export Pipeline** | `done` | `train_lora.py` (`--resume-from-checkpoint`, early stopping, `training_log.json`, Model Card, `--dry-run`), `Archaeologist_QLoRA_Colab.ipynb`. |
| P0-8 | Core verification | `done` | Backend 66 passed, Worker 4 passed, Research 4 passed, Frontend `tsc --noEmit` & `next build` passed. |

---

## 2. P1 — Product Quality, ArchaeoRAG, Archie & Benchmarks

| ID | Task | Status | Acceptance Criteria |
|---|---|---|---|
| P1-1 | **ArchaeoRAG** adaptive retrieval | `done` | `detect_query_intent`, intent-aware post-RRF reranking, Git commit/PR evidence injection for history queries. |
| P1-2 | **Archie AI Agent** context & tool registry | `done` | `ALLOWED_ACTIONS` & `validate_action` allowlist, workspace `context` forwarding in `chat_router.py`. |
| P1-3 | **Feature Journey** upgrade | `done` | Python decorators + JS/TS Next.js/Express routes + import-resolved dependency hops (`static_confirmed` vs `inferred`). |
| P1-4 | **Change Lab, Code Time Machine, Improvement Planner & Evidence Notebook** | `done` | DB-persisted Evidence Notebook (`/api/repos/{id}/notes`), Improvement Planner priority/plan/risk/tests, Change Lab direct/indirect hops, collapsible workspace sidebar. |
| P1-5 | **Project DNA, Source Explorer, Dependency Graph & Library** | `done` | Custom `display_name` on Home & API; existing Project DNA, Source Explorer, Dependency Graph, Library preserved. |
| P1-6 | **UI/UX Synchronization & Accessibility** | `done` | Verified with `tsc --noEmit` & `next build`; EN/VI & Light/Dark preserved. |
| P1-7 | **Scientific Benchmarks (Exp 1–4)** | `done` | 42 benchmark questions + 12 impact cases + `benchmarks/run_experiments.py` runner. |

---

## 3. P2 — Final Polish, Verification & Handover

| ID | Task | Status | Acceptance Criteria |
|---|---|---|---|
| P2-1 | Dead code cleanup & performance tuning | `done` | Clean `compileall`, `pytest.ini` isolation in `research/`, `.venv` & `research/work` gitignored. |
| P2-2 | Docker Compose & end-to-end verification | `pending` | Docker engine available; live `docker compose up -d --build` + Ollama runtime test left for user's local start. |
| P2-3 | Complete Research & Engineering Documentation | `done` | Created `LLM_RESEARCH.md`, `INPUT_OUTPUT_SPEC.md`, `DATASET_SPEC.md`, `TRAINING_GUIDE.md`, `ALGORITHM_DESIGN.md`, `BENCHMARK_RESULTS.md`, updated `TEST_RESULTS.md`. |
| P2-4 | Final Sign-off & Honest Status Report | `done` | All 74 automated tests + `tsc --noEmit` + `next build` verified after final edit; 4GB VRAM GPU blocker for 4B QLoRA recorded honestly. |

---

## 4. Milestone Progress Log

- **2026-12-07 (Start):** Audited full workspace, created baseline backups (`baseline_root.zip`, `baseline_frontend.zip`), identified GPU (RTX 3050 Laptop 4GB VRAM), Docker 29.9.3, Ollama 0.40.19, Python 3.12.10, Node v26.13.1. Created `docs/MASTER_IMPLEMENTATION_PLAN.md`.
- **2026-12-07 (Final):** Completed P0-1..P0-8, P1-1..P1-7, P2-1, P2-3, P2-4. Verified: `backend` 66 passed, `parser-worker` 4 passed, `research` 4 passed, `frontend` `tsc --noEmit` (0 errors) & `next build` (exit 0), `two_repos.py collect` cloned real Flask 3.1.0 & Click 8.1.8 (56 candidates). Official 4B QLoRA training requires Colab/GPU >= 12 GB VRAM (`research/Archaeologist_QLoRA_Colab.ipynb`).
