# Điểm tiếp tục công việc

Branch `integration/mvp`, workspace `E:\AI_PROJECT\Archaeologist_Complete_Source`. Dừng tại P0 theo yêu cầu tắt máy. Các chỉnh sửa đang nằm trong workspace, chưa tạo Git commit cho lượt này. Giữ nguyên V1, dữ liệu V2 và kết quả Kaggle V2.

## P0 — Adapter V2 và runtime

- **VERIFIED** — `research/integrate_model.py inspect` kiểm tra đạt 8/8 tệp của adapter thật tại `research/model_artifacts/kaggle-v2/adapter/`. Base `Qwen/Qwen2.5-Coder-7B-Instruct`, revision `c03e6d358207e414f1eca0bb1891e29f1db0e242`, rank 16. Không train lại V2 hoặc merge FP16.
- **VERIFIED** — Đã chạy trình chuyển đổi LoRA của llama.cpp commit `62e9a6c5690a52758c4c0e0ae2512b3f5ddb6d1c` trên CPU bằng cấu hình base đúng revision. Kết quả `research/model_artifacts/kaggle-v2/adapter-v2.gguf`, 80.767.648 byte, SHA-256 `3766a1f80b5fb2f315160e3e24163e634bea86c454f44765f18caac26257223c`. Lệnh `adapter-gguf` đã được thêm vào script để tái lập, wrapper chưa chạy trực tiếp trong lần chuyển đã xác minh.
- **VERIFIED** — Đã tải tệp Q4_K_M đơn chính thức của Qwen (revision GGUF `13fb94b`) vào `research/model_artifacts/kaggle-v2/qwen2.5-coder-7b-instruct-q4_k_m.gguf`, SHA-256 `509287f78cb4d4cf6b3843734733b914b2c158e43e22a7f4bf5e963800894d3c` trùng với nguồn công bố. Lịch sử repo base cho thấy các commit sau khi phát hành GGUF chỉ đổi README và cấu hình/tokenizer, không đổi tệp trọng số. Vẫn cần đối chiếu chat template và token IDs ở runtime. [Tệp GGUF chính thức](https://huggingface.co/Qwen/Qwen2.5-Coder-7B-Instruct-GGUF/blob/main/qwen2.5-coder-7b-instruct-q4_k_m.gguf) · [Lịch sử base](https://huggingface.co/Qwen/Qwen2.5-Coder-7B-Instruct/commits/main)
- **BLOCKED trên Ollama 0.40.19** — Kho Ollama riêng tại `research/model_artifacts/kaggle-v2/ollama-store` trên cổng 11435 đã tạo được `archaeologist-base:q4_k_m`. Lệnh tạo `archaeologist:v2` với `ADAPTER` thất bại với `LoRA adapters are no longer supported`. Tag gốc `archaeologist-ai:v1` vẫn ở kho V1 riêng. Không dùng tag base để báo tích hợp V2. Tải qua Ollama registry cũng trả lỗi bản chia shard. Ổ C lúc đo chỉ còn khoảng 1,06 GB, ưu tiên chứa artifacts và runtime trên ổ E.
- **PENDING** — Fallback llama-server với `--lora`. Chưa có kết quả model load, generation, streaming, TTFT hoặc FastAPI/website E2E từ adapter V2. Đã bắt đầu tra asset Windows chính thức của llama.cpp v1.1.1, chưa xác nhận tải runtime. Phiên công cụ tra asset là cell 245, có thể mất khi tắt máy.

## Dataset và công việc đã triển khai

- **VERIFIED** — V2 giữ nguyên 55 train, 7 validation, 43 test. V3 hiện có **417 train, 7 validation, 46 test**, tổng 470. Đã xử lý hàng đợi 3.000 ứng viên. 360 mẫu có chứng minh tĩnh được nhận, 42 trùng sự kiện nguồn, 165 bị giới hạn cân bằng tác vụ, 605 có chứng minh nhưng giữ ngoài train do nhóm repository, 1.332 cần kiểm chứng ngữ nghĩa Python và 496 thuộc ngôn ngữ chưa có quy tắc tương ứng. Đã kiểm tra 23.511 cặp gần trùng. Test contract trích từ assertion trong source, chưa chứng minh unit test đã chạy.
- **PENDING** — Mục tiêu mới **12.000 mẫu train** còn thiếu **11.583**, mốc trung gian 2.000 còn thiếu 1.583. Chưa hoàn tất coverage điều hướng, hội thoại đa lượt, tool calling, patch kiểm chứng runtime và các năng lực khác còn ít mẫu. Kiểm tra thư mục thu thập trước khi tiếp tục fetch Starlette/Requests. Chỉ công bố mẫu có biên nhận kiểm chứng và giữ split theo repository/nhóm nguồn.
- **IMPLEMENTED** — Xếp hạng tệp bằng PageRank cá nhân hóa, fan-in/fan-out và vai trò suy luận từ AST. Smart Navigation đã có hành động mở page/source với repo, snapshot, path và line range đã xác minh. Còn thiếu nghiệm thu xuyên UI và các action chuyên biệt cho symbol, commit, PR, safe tests. Script đánh giá đã thêm progress, ETA, lưu kết quả nguyên tử theo từng mẫu và resume có kiểm tra danh tính. Notebook V3 chưa truyền `--resume`; ZIP V3 chưa đóng gói lại theo dataset 470 mẫu.

## Tệp đã chỉnh sửa

- P0: `research/integrate_model.py`, `research/benchmark_ollama_v2.py`, và các tệp cục bộ dưới `research/model_artifacts/kaggle-v2/` gồm cấu hình base, hai GGUF, Modelfiles, log và kho Ollama thử nghiệm.
- V3: `research/verify_candidates.py`, `research/dataset_v3/` (gồm `verification_summary.json`), `research/evaluate_training.py`. Biên nhận hiện có tại `research/collection_runs/v3-verified-receipts.jsonl`.
- Backend: `backend/app/file_importance.py`, `backend/app/snapshot_tools.py`, `backend/app/contextual_intent.py`, `backend/app/chat_router.py`, `backend/app/main.py`, `backend/app/website_agent.py`.
- Frontend: `frontend/lib/chatNavigation.ts`, `frontend/app/components/ChatProvider.tsx`, `frontend/app/components/chat/` (ChatWidget, ChatWindow, MessageBubble) và `frontend/app/repos/[id]/page.tsx`. Workspace cũng còn thay đổi từ các lượt trước. Dùng `git status --short` và `git diff --stat` để nhận diện chính xác phạm vi checkpoint; giữ các tệp untracked và artifacts hiện có.

## Kết quả kiểm thử

- Research hiện tại: **16 passed** với basetemp trong workspace và pytest cache tắt. Lượt đầu 12 passed, 4 lỗi setup do quyền thư mục tạm. Lượt chạy lại đã qua cả 16.
- Trước các thay đổi chưa nghiệm thu ở trên: **88 backend** với PostgreSQL thật, **4 parser-worker**, **2 frontend**, TypeScript và lint đạt. Cần chạy lại các phần chạm bởi Smart Navigation và file ranking, cùng test repo chưa xuất hiện trong train.
- Chưa chạy benchmark A–D, chưa có số đo runtime V2 và chưa có nghiệm thu production.

## Lệnh chạy tiếp khi mở máy

Từ gốc workspace trong PowerShell, kiểm tra nhanh trạng thái rồi tiếp tục fallback P0. Các đường dẫn artifacts có thể cần quyền người dùng đã dùng cho lần kiểm tra trước.

```powershell
git status --short
$root = (Resolve-Path research/model_artifacts/kaggle-v2).Path
$base = Join-Path $root 'qwen2.5-coder-7b-instruct-q4_k_m.gguf'
$adapter = Join-Path $root 'adapter-v2.gguf'
Get-FileHash $base, $adapter
curl.exe -fsSL https://github.com/ggml-org/llama.cpp/releases/expanded_assets/v1.1.1
```

Tải và giải nén bản llama.cpp Windows chính thức vào `research/work/llama-runtime/`, kiểm checksum theo asset. Kiểm tra `llama-server.exe --help` trên bản đã chọn. Chạy base và adapter tuần tự với cùng binary, GGUF và cấu hình, để tránh giữ hai model trong RAM. Ví dụ cấu hình ban đầu dưới đây dùng GPU offload 12 lớp nếu bản CUDA và driver hỗ trợ. Với bản CPU, dùng `--n-gpu-layers 0`.

```powershell
$server = Resolve-Path research/work/llama-runtime/llama-server.exe
$common = @('--model', $base, '--host', '127.0.0.1', '--port', '11436', '--ctx-size', '1024', '--parallel', '1', '--n-gpu-layers', '12')
# Terminal A, lần 1: base. Dừng riêng tiến trình thử sau khi đo.
& $server @common --alias 'archaeologist-base:q4_k_m'
# Terminal A, lần 2: adapter. Xác minh log thực sự nạp LoRA.
& $server @common --alias 'archaeologist:v2' --lora $adapter
```

```powershell
# Terminal B, chạy lệnh tương ứng với model đang phục vụ.
Invoke-RestMethod http://127.0.0.1:11436/health
Invoke-RestMethod http://127.0.0.1:11436/v1/models
python research/benchmark_ollama_v2.py --port 11436 --openai-model archaeologist-base:q4_k_m --dataset research/dataset_v2/test.jsonl --out research/model_artifacts/kaggle-v2/benchmark-base.json
python research/benchmark_ollama_v2.py --port 11436 --openai-model archaeologist:v2 --dataset research/dataset_v2/test.jsonl --out research/model_artifacts/kaggle-v2/benchmark-adapter.json
```

Chỉ sau khi V2 sinh phản hồi thật, chạy FastAPI bằng cấu hình phiên riêng `LLM_PROVIDER=openai_compatible`, `LLM_BASE_URL=http://127.0.0.1:11436/v1`, `LLM_MODEL=archaeologist:v2`. Nếu FastAPI ở Docker Desktop, dùng địa chỉ host thực sự truy cập được từ container và giới hạn cổng inference trong mạng nội bộ. Kiểm tra `/api/llm/health` và streaming từ Chatbox trước khi đổi cấu hình mặc định.

```powershell
python research/integrate_model.py health --url http://127.0.0.1:11436/v1 --model archaeologist:v2 --fastapi http://127.0.0.1:8000 --generate
python -B -m pytest -q research/tests -p no:cacheprovider --basetemp research/test-tmp-resume
```

Sau P0/P1, xử lý V3 bằng biên nhận cũ và biên nhận mới. Lệnh publish phải giữ đối số `--reviews`, vì publish đơn lẻ có thể đưa split về dữ liệu nhỏ hơn. Hoàn thiện resume trong notebook và cập nhật báo cáo trước khi đóng gói.

```powershell
python research/build_dataset_v3.py publish --reviews research/collection_runs/v3-verified-receipts.jsonl
python research/build_training_bundle.py kaggle-v3
```
# Mốc tiếp tục — dataset Final

Bản sửa chức năng mới nhất và phép đo ZIP thực tế nằm tại `CRITICAL_FUNCTIONAL_VERIFICATION.md`. Lệnh khởi động Windows là `.\scripts\start-local-v2.cmd`. Phải kiểm tra lại CUA trên trình duyệt trước khi đánh dấu nghiệm thu UI. Giữ riêng bộ dataset chờ duyệt và V2 đang phục vụ.

Cập nhật cuối: website tại `http://localhost:3000` đã chạy V2 bằng `docker-compose.v2.yml`. Streaming qua Next.js đã đo được và backend 88/88 đạt sau sửa Change Lab. Bản chọn quota tại `dataset_final_balanced/` gồm 308 train, 200 validation, 271 test và 1.281 train reserve. Xem `DELIVERY_V2_REPORT.md` và hướng dẫn restart trong `DEPLOYMENT_GUIDE_VI.md`. Fine-tuning Final chờ phê duyệt.

Dataset Final đã xuất ở `research/dataset_final/`, gồm **1.589/200/271** mẫu train/validation/test và **11.940** ứng viên chờ xử lý. V2 và V3 đã được giữ riêng. Kiểm tra strict split, 614.906 cặp gần trùng và assistant-only loss mask trên 2.060 mẫu đã qua. Có Excel, HTML, manifest nguồn, giấy phép, notebook và ZIP riêng. Chờ người dùng duyệt trước mọi lượt smoke train hoặc fine-tuning Final.

V2 đã chạy bằng llama-server b13146, tại `127.0.0.1:11436` trong phiên này. Endpoint `/lora-adapters` xác nhận scale 1.0. FastAPI đã khởi động đầy đủ với PostgreSQL cô lập và health đúng model. Xem `EVALUATION_V2_LOCAL.md` cho phép đo hai mẫu. Bộ backend đạt 87 và có 1 lỗi Change Lab. Sau khi sửa xung đột đối số trong `chat_router.py`, ca lỗi đã qua khi chạy lại. Docker Desktop và trang chủ đã lên. Còn nghiệm thu Chatbox từ trình duyệt đến V2 và các luồng website. Các mục P0 ở phần lịch sử ghi theo phiên cũ.

```powershell
python research/build_final_dataset.py
python research/build_training_bundle.py kaggle-final
python research/train_lora.py --model Qwen/Qwen2.5-Coder-7B-Instruct --revision c03e6d358207e414f1eca0bb1891e29f1db0e242 --data research/dataset_final --out research/work/final-dry-run --strict-splits --dry-run
```

## Cập nhật tiếp theo — Final-633 đã tích hợp, 2026-12-11

- ZIP `research/archaeologist_final_adapter.zip`: SHA-256 `3d93209d65d9b31385d3083c8038c1a9df2f51c12b295ee7ad0369d39073f295`; CRC và 8/8 checksum manifest adapter đạt. Metadata đúng base revision `c03e6d358207e414f1eca0bb1891e29f1db0e242`, rank 16, alpha 32; training log: 633 train/200 validation/271 test, epoch 1.
- GGUF adapter-only tại `research/model_artifacts/kaggle-final/adapter-final.gguf`: 392 tensors, 80.767.648 byte, SHA-256 `8c30ecac08658fb767cbe72942ed61fd03a00a55099534e95b94e473b667cfb5`. Đã tái sử dụng base Q4_K_M, không merge FP16, không tải model, không đụng V1/V2.
- Website đang dùng Final: llama.cpp alias `archaeologist:final-633`, `/lora-adapters` scale 1.0, FastAPI `/api/llm/health` model available. Trang chủ HTTP 200; Chatbox `hi` fast path trả lời. Inference source-grounded 19,894 giây, output khác base-only cùng prompt (27,671 giây); chỉ là smoke, chưa phải benchmark chất lượng. Adapter SHA không có trong output benchmark Kaggle (`adapter_sha256=null`), nên so sánh Final/V2 còn pending.
- Đã thêm `docker-compose.final.yml`, `scripts/start-local-final-633.cmd/.ps1` và `scripts/rollback-local-v2.cmd/.ps1`. Khởi động: `scripts\start-local-final-633.cmd`; rollback: `scripts\rollback-local-v2.cmd`.
- Test lượt này: worker 6/6; frontend stream 2/2; TypeScript hoàn tất không lỗi. Backend: 84 test không phụ thuộc Git đạt; 6 code-edit unit đạt, 2 test Git integration bỏ qua. Lần chạy full dừng sau 18 pass tại một test do backend image thiếu Git. Frontend live container là image cũ nên thiếu test file; frontend production build chưa chạy.
- Tiếp tục: kiểm thử repository mới qua upload/index→overview, ERD có/không DB, Chatbox retrieval/multi-turn/navigation, streaming browser→Final; chạy đầy đủ backend suite trong môi trường có Git; đo latency/VRAM ổn định và đợi benchmark Kaggle Final gắn đúng adapter SHA. Không train lại V2.

