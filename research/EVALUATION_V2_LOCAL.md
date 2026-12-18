# Kiểm thử runtime V2 cục bộ

llama.cpp b13146, Windows Vulkan, Qwen2.5-Coder-7B-Instruct Q4_K_M, context 1.024, một slot, yêu cầu offload 14 lớp. Endpoint `/lora-adapters` trả adapter ID 0, đúng đường dẫn GGUF, scale mặc định 1.0. Inference thật và streaming thành công. FastAPI TestClient gọi `/api/llm/health` với cấu hình phiên và nhận HTTP 200, `model=archaeologist:v2`, `available=true`.

| Mẫu V2 test | LoRA scale | TTFT (giây) | Tổng (giây) | Token/giây |
|---|---:|---:|---:|---:|
| `2f3be4aabe12a5b8bf5d462b` | 1 | 41,119 | 69,495 | 2,82 |
| `6d71cd48bd6f562f678de29a` | 1 | 2,129 | 29,076 | 2,97 |
| `2f3be4aabe12a5b8bf5d462b` | 0 | 9,102 | 34,672 | 3,13 |
| `6d71cd48bd6f562f678de29a` | 0 | 2,194 | 23,809 | 3,70 |

Cả hai đầu ra khác giữa hai scale và đều chạm ngưỡng 80 token. Tất cả lượt dùng seed 42 và temperature 0. Hai scale được chạy ở thời điểm khác nhau, lượt scale 0 yêu cầu tắt prompt cache. Kết quả là kiểm tra thực thi và đo thăm dò, chưa đủ để kết luận tốc độ tương đối, chất lượng, p95 hay kết quả A–D. Log và kết quả đầy đủ được lưu tại `research/model_artifacts/kaggle-v2/` trong hai tệp `benchmark-adapter.json` và `benchmark-base-scale0.json`.
