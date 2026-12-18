# Tích hợp adapter Kaggle V2

Tải thư mục `adapter/` từ output của Cell 15, gồm `adapter_model.safetensors`, `adapter_config.json`, tokenizer, `run-config.json` và `SHA256.json`. Giữ kết quả Cell 14 cùng run ở Kaggle hoặc sao lưu riêng. Đích mặc định trong workspace là **`research/model_artifacts/kaggle-v2/adapter/`**. Thư mục này và tệp GGUF được Git bỏ qua.

```powershell
python research/integrate_model.py import C:/Downloads/archaeologist-kaggle-output.zip
python research/integrate_model.py inspect
```

Có thể đưa đường dẫn thư mục `adapter` trực tiếp cho lệnh `import`. Chương trình xác minh SHA-256, base `Qwen/Qwen2.5-Coder-7B-Instruct` tại revision `c03e6d358207e414f1eca0bb1891e29f1db0e242`, cấu hình LoRA causal LM, tokenizer và cấu trúc cặp tensor A/B. ZIP chỉ được đọc theo danh sách tệp cho phép, sau đó bản đã kiểm được chuyển vào thư mục đích. Nếu có bản đang dùng, chỉ định `--out` mới. Kiểm tra metadata và checksum không thay cho suy luận thật hoặc đánh giá chất lượng.

## Từ adapter đến mô hình phục vụ

Merge bản FP16 trên máy đủ RAM và đĩa. Đường `merge` dùng lại script PEFT hiện có và tải đúng revision base. Cố định revision llama.cpp trên máy chuyển đổi.

```powershell
python research/integrate_model.py merge --out research/model_artifacts/kaggle-v2/merged
python research/integrate_model.py gguf --merged research/model_artifacts/kaggle-v2/merged --llama C:/tools/llama.cpp --quantizer C:/tools/llama.cpp/build/bin/Release/llama-quantize.exe --out research/model_artifacts/gguf/archaeologist-q4_k_m.gguf
```

Đặt `Modelfile` cạnh GGUF khi chạy Ollama trên máy local, hoặc trong thư mục mount `/models` khi chạy production. Ví dụ production:

```text
FROM /models/archaeologist-q4_k_m.gguf
PARAMETER num_ctx 4096
PARAMETER temperature 0.2
```

Nạp với `ollama create archaeologist:v2 -f /models/Modelfile` ở inference host, rồi kiểm sinh văn bản. Nếu vận hành inference server OpenAI-compatible khác, nạp adapter cùng base revision theo server đó hoặc phục vụ bản merged, đặt cùng model tag ở FastAPI. RTX 3050 4 GB có thể cần CPU offload và context nhỏ hơn để chạy 7B Q4. [Ollama Import](https://docs.ollama.com/import)

## Kết nối FastAPI và kiểm khả dụng

Đặt `LLM_PROVIDER=openai_compatible`, `LLM_BASE_URL` kết thúc bằng `/v1`, `LLM_MODEL=archaeologist:v2` cùng cấu hình key theo server. Máy local chạy Ollama trực tiếp dùng `http://127.0.0.1:11434/v1`. Nếu FastAPI chạy trong Docker Desktop còn Ollama nằm trên host, cấu hình địa chỉ host mà container truy cập được. Production overlay đã dùng `http://inference:11434/v1`. Với Ollama private có thể dùng giá trị placeholder cho `LLM_API_KEY`.

```powershell
python research/integrate_model.py health --url http://127.0.0.1:11434/v1 --model archaeologist:v2 --fastapi http://127.0.0.1:8000 --generate
```

Lệnh xác nhận tag xuất hiện, gọi một lượt sinh ngắn và đối chiếu trạng thái FastAPI. Chạy từ host có quyền truy cập endpoint inference. Với mạng private Compose, dùng `docker compose exec inference ollama list` và gọi `/api/llm/health` qua domain; không mở cổng inference ra Internet để chạy probe.

Các bước benchmark V2 ở phần này là lịch sử. Adapter Final-633 hiện đã được nạp; kết quả kiểm tra thật và giới hạn đánh giá được ghi trong mục Final-633 cuối tài liệu.
# Runtime V2 trên Windows

Chuẩn bị adapter Final sau Kaggle bằng một lệnh dưới đây. Dùng Python có các dependency của trình chuyển đổi llama.cpp. Lệnh kiểm manifest và revision, nhập vào thư mục mới và chuyển riêng LoRA sang GGUF.

```powershell
python research/integrate_model.py prepare-final path/to/archaeologist_final_adapter.zip --config research/model_artifacts/kaggle-v2/base-config/config.json --llama research/work/llama.cpp --out research/model_artifacts/kaggle-final
```

Dùng quy trình `prepare-final` dưới đây nếu cần nhập một adapter Final mới vào thư mục output khác. Trạng thái tích hợp Final-633 hiện tại và cách bật website nằm ở mục cuối tài liệu.

Khi có adapter Final sau khi duyệt và huấn luyện, giải nén vào thư mục riêng. Kiểm tra SHA-256 manifest, revision base và tokenizer từ output Kaggle. Dùng lệnh `adapter-gguf` với đúng `config.json` của base revision, sau đó chạy llama.cpp với adapter mới dưới alias riêng như `archaeologist:final`. Chạy từng model trên cùng benchmark độc lập và chọn model dựa trên kết quả validation. Các lần kiểm thử trên máy local chạy tuần tự để giữ đủ RAM. Chỉ đổi cấu hình website sau khi model mới được nghiệm thu.

Adapter V2 vẫn được giữ tại `research/model_artifacts/kaggle-v2/adapter/`; Ollama 0.40.19 không hỗ trợ đường adapter này, nên runtime là llama.cpp. Hướng dẫn llama-server V2 tiếp theo chỉ dành cho rollback; cấu hình website hiện đã chuyển sang Final-633 bằng Compose overlay.

```powershell
$root = (Resolve-Path research/model_artifacts/kaggle-v2).Path
& research/work/llama-runtime-b13146/llama-server.exe --model "$root/qwen2.5-coder-7b-instruct-q4_k_m.gguf" --lora "$root/adapter-v2.gguf" --alias archaeologist:v2 --host 127.0.0.1 --port 11436 --ctx-size 1024 --parallel 1 --n-gpu-layers 14
python research/integrate_model.py health --url http://127.0.0.1:11436/v1 --model archaeologist:v2 --generate
```

## Adapter Final-633 đã tích hợp local

ZIP `research/archaeologist_final_adapter.zip` có SHA-256 `3d93209d65d9b31385d3083c8038c1a9df2f51c12b295ee7ad0369d39073f295`. ZIP CRC và 8 checksum trong `adapter/SHA256.json` khớp. Metadata xác nhận base revision `c03e6d358207e414f1eca0bb1891e29f1db0e242`, LoRA rank 16/alpha 32 và tokenizer Qwen. Adapter-only GGUF được tạo bằng llama.cpp b13146: 392 tensors, 80.767.648 byte, SHA-256 `8c30ecac08658fb767cbe72942ed61fd03a00a55099534e95b94e473b667cfb5` tại `research/model_artifacts/kaggle-final/adapter-final.gguf`. Không merge FP16 và không tải base weights; tái sử dụng base Q4_K_M V2.

Runtime local hiện phục vụ `archaeologist:final-633`. `/lora-adapters` xác nhận adapter Final scale 1.0, FastAPI `/api/llm/health` xác nhận model sẵn sàng, và source-grounded inference thành công. Với cùng prompt deterministic trên cùng base, câu trả lời Final khác base-only. Đây là smoke tích hợp, không chứng minh Final tốt hơn V2. ZIP có benchmark nhưng `adapter_sha256: null`, nên đánh giá model Final còn pending.

Khởi động website lần sau bằng `scripts\start-local-final-633.cmd`. Script xác minh model, bật Compose overlay Final cho backend và đợi FastAPI health. Website: `http://localhost:3000`. Rollback một lệnh bằng `scripts\rollback-local-v2.cmd`; script thay phiên llama-server về V2 và khôi phục Compose config V2. V1/V2 artifacts vẫn nguyên vẹn.

Đo một lượt đơn trên llama.cpp b13146, base Q4_K_M, context 1024, 14 GPU layers, một slot: base-only 27,671 giây, Final 19,894 giây. Thứ tự/cache khác nhau; đây không phải benchmark ổn định. GPU dùng khoảng 2.443 MiB khi model nạp. Chưa đo p50/p95 hoặc peak RAM/VRAM theo tải.

