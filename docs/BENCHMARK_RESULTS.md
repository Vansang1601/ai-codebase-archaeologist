# Benchmark & Verification Results

## 1. Benchmark Inventory (`benchmarks/run_experiments.py`)
- **Questions (`benchmarks/questions.csv`):** 42 curated questions across `pallets/flask` (3.1.0), `pallets/click` (8.1.8), and `fastapi/fastapi` (generalization). Includes 6 `insufficient_evidence` abstention cases and 13 unseen-repo generalization questions.
- **Impact Cases (`benchmarks/impact_cases.csv`):** 12 reverse-dependency impact scenarios across Flask, Click, and FastAPI.

## 2. Experiment Status
| Experiment | Status | Notes |
|---|---|---|
| Exp 1: Dual-Input Ablation | Pipeline Ready | Requires live Ollama/LLM + reviewed dataset |
| Exp 2: Base vs QLoRA (`qwen3:4b` vs `archaeologist-ai:v1`) | Pending GPU Training | Blocked locally by 4 GB VRAM (RTX 3050 Laptop); use `research/Archaeologist_QLoRA_Colab.ipynb` |
| Exp 3: Retrieval 4-Way (`benchmarks/run_experiments.py`) | Runner Ready | Provide `--retrieval-data` JSONL from indexed snapshots |
| Exp 4: Generalization (`fastapi/fastapi`) | Benchmark Ready | 13 questions + 2 impact cases in `benchmarks/` |

*No benchmark target numbers are fabricated or hardcoded.*
