# Kết quả kiểm tra thực tế (07/12/2026)

## 1. Kiểm thử tự động đã chạy sau lần chỉnh sửa cuối
- **Backend (`backend/`):** **66 passed** (`pytest -q`, SQLite temp DB, `AUTH_SECRET` test). Bao gồm bộ test gốc + `test_p0_upgrades.py` (`/api/llm/health`, `display_name`, `/api/repos/{id}/notes` user+repo isolation) + `test_p1_upgrades.py` (`detect_query_intent`, `rank_candidates`, Python & JS/TS `extract_routes`, `validate_action`, `/api/research/split-preview`).
- **Parser Worker (`parser-worker/`):** **4 passed** (`pytest -q`). Bao gồm bộ test gốc + `test_findings_upgrade.py` (`high_complexity`, `suspicious_duplicate`, `dependency_cycle`, structured `priority`/`recommended_tests`).
- **Research (`research/`):** **4 passed** (`pytest -q`). Bao gồm `test_two_repos.py` (disjoint file split, whitespace-normalized near-duplicate dedup, adversarial candidates, `compute_dataset_stats`, `train_lora.py --dry-run`).
- **Frontend (`frontend/`):**
  - `npx.cmd tsc --noEmit`: **0 errors**.
  - `npm.cmd run build`: **Exit code 0** (`Next.js 15.5.29`, toàn bộ routes `/`, `/about`, `/guide`, `/library`, `/login`, `/profile`, `/repos/[id]`, `/research`, `/support` build thành công).
- **Python syntax (`compileall`):** 0 errors trên `backend/app`, `parser-worker/worker`, `research/*.py`, `benchmarks/run_experiments.py`.
- **Two-Repo Real Git Clone (`research/two_repos.py collect`):** Đã clone thật `pallets/flask` (`3.1.0`, SHA `ab8149664182b662453a563161aa89013c806dc9`) và `pallets/click` (`8.1.8`, SHA `934813e4d421071a1b3db3973c02fe2721359a6e`), trích xuất **56 mẫu ứng viên** (kèm adversarial candidates) vào `research/data/candidates.jsonl`.
- **Benchmark Inventory (`benchmarks/run_experiments.py`):** 42 câu hỏi (6 `insufficient_evidence`, 13 `fastapi/fastapi` generalization) và 12 kịch bản impact analysis.

## 2. Giới hạn phần cứng & hạng mục chưa chạy trực tiếp
- **GPU Training:** Máy hiện tại dùng NVIDIA GeForce RTX 3050 Laptop (4096 MiB VRAM), không đủ VRAM để chạy QLoRA 4-bit cho `Qwen/Qwen3-4B` (cần >= 12 GB VRAM trên Google Colab / Lab thông qua `research/Archaeologist_QLoRA_Colab.ipynb`). Chưa tạo trọng số fine-tuned `archaeologist-ai:v1`.
- **Ollama & Docker Live:** Ollama client `0.40.19` và Docker `29.9.3` có sẵn trên máy nhưng chưa khởi chạy daemon Ollama hoặc `docker compose up -d --build` trong phiên kiểm thử này.
