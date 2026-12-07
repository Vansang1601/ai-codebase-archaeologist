# Algorithm Design — AI Codebase Archaeologist

## 1. ArchaeoRAG (Adaptive Hybrid Retrieval)
Implemented in `backend/app/intelligence.py` and `backend/app/retrieval.py`:
1. **Tokenization:** Unicode NFKD normalization (Vietnamese diacritic folding) + camelCase splitting + stopword removal (`terms()`).
2. **Intent Classification (`detect_query_intent`):** Routes queries to `history`, `impact`, `feature`, or `technical`.
3. **Scoring & Fusion:**
   - Lexical BM25 (`k1=1.2`, `b=0.75`) over `path + symbol + content`.
   - Vector cosine similarity (deterministic 256-dim SHA-256 hash vector baseline, or Ollama `bge-m3` when `EMBEDDING_MODEL=bge-m3`). Vector spaces are never mixed.
   - Weighted Reciprocal Rank Fusion (RRF): `0.65 / (60 + rank_lex) + 0.35 / (60 + rank_vec)`.
4. **Graph Expansion:** Bounded 1-hop undirected neighbor expansion (`<= 24` neighbors per seed file) from `dependencies`.
5. **Intent-Aware Reranking:** Small bounded boost (`<= 0.08`) for symbol overlap, route decorators (`feature`), or documentation (`technical`).
6. **Evidence Verification:** `valid_source_slice()` verifies line bounds and exact content match before returning chunks; `citation_ids_valid()` verifies `[E#]` bounds.

## 2. Change Lab (Reverse Dependency BFS)
Implemented in `backend/app/change_planner.py`:
- Builds reverse adjacency `dependency -> {importers}`.
- Runs BFS from `target_path` up to configurable `depth` (`1..4`), tracking `visited` to prevent cycles and guaranteeing one shortest impact path per affected file.

## 3. Technical Debt & Quality Findings
Implemented in `parser-worker/worker/findings.py`:
- **God File (`large_file`):** `line_count >= 700`.
- **God Function/Class (`large_symbol`):** `line_end - line_start + 1 >= 180`.
- **High Complexity (`high_complexity`):** Python AST cyclomatic complexity `>= 15` (branches + boolean ops).
- **Suspicious Duplicate (`suspicious_duplicate`):** Normalized 12-line block SHA-256 across `>= 2` distinct files.
- **High Outgoing Coupling (`high_out_coupling`):** Outgoing dependencies `>= max(8, 90th percentile)`.
- **Circular Dependency (`dependency_cycle`):** DFS cycle detection on resolved static import graph.
