# QLoRA Training, Merge & Ollama Deployment Guide

## 1. Prepare Dataset Splits
```powershell
py -3 research/two_repos.py collect --work research/work --out research/data/candidates.jsonl --limit 100
# Manually review and set "reviewed": true + "answer" with [E1]/[E2] in research/data/reviewed.jsonl
py -3 research/two_repos.py split --input research/data/reviewed.jsonl --out research/splits --work research/work
```
Or use the web UI at `/research` -> **Build Train / Val / Test Splits**.

## 2. Dry-Run Verification (CPU / Any Machine)
```powershell
python research/train_lora.py --model Qwen/Qwen3-4B --revision main --data research/splits --out research/checkpoints/archaeologist-lora --dry-run
```

## 3. GPU Training (Google Colab / CUDA >= 12GB VRAM)
Use `research/Archaeologist_QLoRA_Colab.ipynb` or run:
```bash
python -m pip install -r research/requirements.txt
MODEL_SHA=$(python -c "from huggingface_hub import model_info; print(model_info('Qwen/Qwen3-4B').sha)")
python research/train_lora.py \
  --model Qwen/Qwen3-4B \
  --revision "$MODEL_SHA" \
  --data research/splits \
  --out research/checkpoints/archaeologist-lora \
  --max-length 1024 \
  --epochs 2 \
  --lr 1e-4 \
  --early-stopping-patience 2
```
Outputs: adapter weights, `run-config.json`, `training_log.json`, and `README.md` (Model Card).

## 4. Merge, GGUF Q4_K_M & Ollama Import
```bash
python research/merge_adapter.py --adapter research/checkpoints/archaeologist-lora --out research/outputs/merged
python llama.cpp/convert_hf_to_gguf.py research/outputs/merged --outfile research/outputs/archaeologist-f16.gguf --outtype f16
./llama.cpp/build/bin/llama-quantize research/outputs/archaeologist-f16.gguf research/outputs/archaeologist-q4_k_m.gguf Q4_K_M
ollama create archaeologist-ai:v1 -f research/Modelfile.example
python research/evaluate_model.py --test research/splits/test.jsonl --models qwen3:4b archaeologist-ai:v1 --out research/outputs/eval_compare.json
```
Then set `LLM_MODEL=archaeologist-ai:v1` in `.env` and restart backend.
