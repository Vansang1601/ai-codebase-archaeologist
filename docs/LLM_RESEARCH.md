# LLM Research — Two Repositories, Two Inputs, One Unified Model

## 1. Research Objective
Train a single evidence-grounded LLM (**Archaeologist AI v1**, based on `Qwen/Qwen3-4B`) from **two paired input sources** (Source Code + Project Description) across **two repositories** (`pallets/flask` v3.1.0 and `pallets/click` v8.1.8, BSD-3-Clause), and evaluate its citation correctness, abstention accuracy, and generalization to an unseen third repository (`fastapi/fastapi`).

## 2. Base Model & Fine-Tuning Method
- **Base Model:** `Qwen/Qwen3-4B` (revision SHA pinned at run time via `huggingface_hub.model_info('Qwen/Qwen3-4B').sha`).
- **Method:** Supervised Fine-Tuning (SFT) with **QLoRA**:
  - 4-bit NormalFloat (`NF4`) quantization + double quantization (`bitsandbytes`).
  - LoRA rank $r = 16$, scaling $\alpha = 32$, dropout $0.05$, `target_modules="all-linear"`.
  - Effective update: $W' = W_0 + \frac{\alpha}{r} BA$, where $W_0$ is frozen in 4-bit NF4 and only low-rank adapters $A, B$ are trained in `bfloat16`/`float16`.
  - **Assistant-only loss masking:** Prompt tokens (`system` + `user`) are masked with `-100`; loss is computed strictly on the assistant response + EOS token.
  - **Non-thinking chat template consistency:** Uses `enable_thinking=False` consistently in both training (`research/train_lora.py`) and evaluation (`research/evaluate_model.py`).

## 3. Experimental Design (Controlled Comparisons)
1. **Experiment 1 (Dual-Input Ablation):** Compare (A) Source Code Only vs (B) Description Only vs (C) Source Code + Description under identical model and evaluation questions.
2. **Experiment 2 (Fine-Tuning Effectiveness):** Compare `qwen3:4b` (base) vs `archaeologist-ai:v1` (QLoRA) on the held-out test split using `research/evaluate_model.py`.
3. **Experiment 3 (Retrieval Effectiveness):** Compare `lexical` vs `vector` vs `hybrid` vs `hybrid+graph` (`ArchaeoRAG`) via `benchmarks/run_experiments.py`.
4. **Experiment 4 (Generalization):** Evaluate on unseen 3rd repository (`fastapi/fastapi`) in `benchmarks/questions.csv`.

## 4. Current Execution Status
- **Completed:** Real cloning & candidate extraction for `pallets/flask` (`ab8149664182b662453a563161aa89013c806dc9`) and `pallets/click` (`934813e4d421071a1b3db3973c02fe2721359a6e`), schema & adversarial pipeline, `train_lora.py --dry-run`, and Colab notebook (`research/Archaeologist_QLoRA_Colab.ipynb`).
- **Hardware Blocker for Official 4B QLoRA Run:** Local workstation GPU is NVIDIA GeForce RTX 3050 Laptop (4096 MiB VRAM), which cannot load 4B QLoRA + optimizer states at 1024–2048 context. Official fine-tuning and GGUF Q4_K_M export are executed via `research/Archaeologist_QLoRA_Colab.ipynb` (T4/L4/A100 GPU) after human review of `research/data/candidates.jsonl`.
