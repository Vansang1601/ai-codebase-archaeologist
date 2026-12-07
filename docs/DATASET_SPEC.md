# Dataset Specification & Curation Workflow

## 1. JSONL Record Schema
Each line in `candidates.jsonl`, `reviewed.jsonl`, `train.jsonl`, `validation.jsonl`, `test.jsonl`:
- `id`: 24-char deterministic SHA-256 prefix
- `repository`: Canonical repository URL
- `project_name`: Custom study name
- `commit_sha`: Fixed 40/64 hex commit SHA
- `group`: Source file path (used as the split grouping key)
- `task_type`: `code_and_description` | `readme_code_mismatch` | `insufficient_evidence` | `prompt_injection`
- `instruction`: Task prompt
- `input`: `{ "source_code": Evidence, "description": Evidence }`
- `evidence`: `[source_code, description]`
- `license`: Verified license string (e.g. `BSD-3-Clause`)
- `reviewed`: `boolean` (must be `true` for training/evaluation; never auto-marked)
- `answer`: Human-verified answer with `[E1]`, `[E2]` citations
- `structured_output`: Optional 11-field structured JSON target

## 2. Quality, Security & Leakage Controls
- **Secret Filtering (`eligible()`):** Excludes `.env*`, `.git`, `.ssh`, `.aws`, `*.pem`, `*.key`, `credentials.json`, and regex-matched tokens/keys.
- **Deduplication:** Exact SHA-256 + whitespace-normalized near-duplicate removal.
- **Disjoint Splits (`split_two`):** Grouped by `(repository, source_file_path)` so no source file appears in more than one split (`train` / `validation` / `test`), while both repositories appear in all splits. Minimum 3 distinct reviewed source files per repository.
- **Adversarial Coverage:** Includes `readme_code_mismatch`, `insufficient_evidence`, and `prompt_injection` candidates.
