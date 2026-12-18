# Triển khai Archaeologist cho nhiều người dùng

Local dùng `docker-compose.yml` và `.env`. Production dùng `docker-compose.prod.yml` cùng overlay `docker-compose.prod.inference.yml`, trên Linux có Docker Compose hỗ trợ `gpus: all` và NVIDIA Container Toolkit. Chỉ Caddy công bố 80/443. Frontend, API, PostgreSQL, parser-worker và Ollama chạy phía máy chủ. Ollama nằm trong mạng private với backend. Người dùng mở website qua trình duyệt.

## Cấu hình production

1. Sao chép `deploy/production.env.example` thành `.env.production`. Đặt domain, PostgreSQL secret, `DATABASE_URL` trỏ vào `postgres`, và JWT secret riêng. Nếu password có ký tự đặc biệt, encode trong URL. Chọn Ollama image ghim tag hoặc digest trước khi triển khai. Nếu dùng OAuth/GitHub App, cấu hình callback và secret theo domain production.
2. Nhập adapter và tạo GGUF bằng [hướng dẫn tích hợp](MODEL_INTEGRATION_GUIDE_VI.md). Đặt GGUF và `Modelfile` dưới `research/model_artifacts/gguf/`, hoặc trỏ `GGUF_DIR` tới vị trí read-only trên host.
3. Xác minh cấu hình, khởi động stack và import model. Các lệnh dùng cùng file env và cùng thứ tự overlay.

```sh
docker compose --env-file .env.production -f docker-compose.prod.yml -f docker-compose.prod.inference.yml config --quiet
docker compose --env-file .env.production -f docker-compose.prod.yml -f docker-compose.prod.inference.yml up -d --build
docker compose --env-file .env.production -f docker-compose.prod.yml -f docker-compose.prod.inference.yml exec inference ollama create archaeologist:v2 -f /models/Modelfile
docker compose --env-file .env.production -f docker-compose.prod.yml -f docker-compose.prod.inference.yml exec inference ollama list
```

Nếu inference server do tổ chức quản lý, dùng file production cơ sở và đặt URL OpenAI-compatible trong env. Giữ kết nối server sau private network hoặc proxy đã xác thực. Kaggle dùng cho huấn luyện và đo mô hình.

## Luồng dữ liệu và giới hạn tải

- Parser-worker đợi PostgreSQL và backend khỏe trong overlay, rồi thực thi hàng đợi ingest. API kiểm tenant/repository/snapshot trước khi truy xuất, chạy tool chỉ đọc hoặc tạo diff nháp. Các chức năng quyết định như ERD và findings tĩnh giữ nguồn dữ liệu gốc.
- Mặc định một tiến trình Uvicorn, hai lượt inference đang chạy, sáu lượt chờ và tối đa bốn giây chờ slot ở API. Ollama có hàng chờ riêng và song song hai lượt. Điều chỉnh dựa trên GPU, context và đo tải. Khi chạy nhiều worker hay replica, giới hạn admission ở API được tính theo tiến trình; giữ hàng đợi inference server làm giới hạn chung. [Ollama FAQ](https://github.com/ollama/ollama/blob/main/docs/faq.mdx)
- Cache retrieval gắn với snapshot, kết quả dùng riêng theo phạm vi truy cập. Caddy bỏ nén đường Chatbox và job SSE. Khi đưa thêm proxy phía trước, kiểm tra SSE truyền sự kiện trước khi hoàn tất.

## Xác minh trước khi mở traffic

Kiểm `/health` cho FastAPI và `/api/llm/health` cho model tag; trạng thái khả dụng cần cả server reachable và tag có trong danh sách. Thử tenant A/B với kho riêng, snapshot cũ/mới, truy cập mã nguồn được chia sẻ, logout, stream đồng thời và phản hồi khi inference quá tải. Ghi latency/TTFT và peak VRAM trên phần cứng đích. Kiểm tra khôi phục từ bản sao PostgreSQL và giữ model tag cũ để rollback backend nếu phiên bản mới không đạt.

Triển khai thực tế trên máy chủ, migration PostgreSQL, TLS, benchmark tải và đăng nhập OAuth cần nghiệm thu ở môi trường đích. Kiểm tra SQLite trong workspace không xác nhận các hành vi này.
# Khởi động môi trường phát triển

Sau khi Docker Desktop sẵn sàng, chạy `.\scripts\start-local-v2.cmd` từ thư mục gốc. Lệnh xác minh adapter V2 hiện chạy hoặc khởi động llama.cpp trước khi dựng stack. Xem `research/CRITICAL_FUNCTIONAL_VERIFICATION.md` để đối chiếu các phép đo ZIP và ca kiểm thử.

Kiến trúc chính thức dùng một llama.cpp phục vụ Qwen2.5-Coder-7B-Instruct Q4_K_M kèm adapter V2 SFT/QLoRA. Cả website lẫn Chatbox gọi model `archaeologist:v2` qua FastAPI. Tại Windows, khởi động Docker Desktop rồi mở hai terminal từ gốc workspace.

```powershell
# Terminal 1
$root = (Resolve-Path research/model_artifacts/kaggle-v2).Path
& research/work/llama-runtime-b13146/llama-server.exe --model "$root/qwen2.5-coder-7b-instruct-q4_k_m.gguf" --lora "$root/adapter-v2.gguf" --alias archaeologist:v2 --host 127.0.0.1 --port 11436 --ctx-size 1024 --parallel 1 --n-gpu-layers 14
```

```powershell
# Terminal 2, sau khi llama-server báo sẵn sàng
docker compose -f docker-compose.yml -f docker-compose.v2.yml up -d --build
Invoke-RestMethod http://127.0.0.1:3000/api/llm/health
python research/smoke_website_v2.py
```

Website tại `http://localhost:3000`. Compose dùng một lượt inference đồng thời, hàng đợi hai lượt và giới hạn sinh 128 token. Giữ cổng 11436 ở loopback.

Từ thư mục gốc, cấu hình `.env` theo mẫu của dự án. Chạy `docker compose config --quiet` rồi `docker compose up -d --build`. Mở frontend tại `http://localhost:3000` và kiểm tra backend tại `http://localhost:8000/health`. Chỉ dùng tag `archaeologist:v2` sau khi runtime đã xác minh nạp adapter. Với inference chạy trực tiếp trên Windows, FastAPI trong Docker cần địa chỉ host mà container truy cập được. Giữ cổng inference trong mạng riêng.

