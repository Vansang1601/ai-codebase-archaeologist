# AI Codebase Archaeologist — Bản nâng cấp tích hợp source gốc

Bản bàn giao lấy **ai-codebase-archaeologist(6).zip** do nhóm cung cấp làm nền. Không cần chạy installer để ghép code. Không chứa ảnh mockup, HTML demo, .git, .env thật, model weights hay node_modules. PNG nhỏ còn lại là favicon/app icon. Giao diện thật bằng Next.js/React/CSS/SVG. Không ghi đè repository đang làm.

## 1. Chạy trên Windows / Antigravity

Giải nén, mở đúng thư mục `Archaeologist_Complete_Source` có `docker-compose.yml`, không mở `research` hoặc `backend/tests` riêng. Mở Terminal PowerShell. Cần Git, Python 3.10+, Docker Desktop (engine đang chạy), Ollama đang chạy và mạng để tải dependencies / clone GitHub.

```powershell
ollama list
ollama pull qwen3:4b
py -3 scripts/configure_local.py
# Nếu py không có: python scripts/configure_local.py
# Nếu .env đã tồn tại, script không ghi đè. Kiểm tra LLM_MODEL, LLM_BASE_URL và AUTH_SECRET.
docker compose up -d --build
docker compose ps
```

Mở http://localhost:3000. Health: http://localhost:8000/health. API Swagger: http://localhost:8000/docs.

Nếu có bản cũ đang chiếm cổng 3000, 8000 hoặc 5432, dừng compose của bản cũ bằng `docker compose down` trong **thư mục cũ** (không dùng `-v`, tránh mất dữ liệu), rồi chạy bản này. Bản mới dùng Compose project name riêng theo tên thư mục. Không dùng dữ liệu thật để test tính tương thích migration khi chưa sao lưu.

```powershell
docker compose logs --tail=100 backend worker frontend
docker compose exec backend python -c "import urllib.request; print(urllib.request.urlopen('http://host.docker.internal:11434/api/tags').read().decode())"
```

Nếu Ollama không truy cập được từ container, kiểm tra Docker Desktop, host network và firewall. Không công khai port 11434 ra Internet. File `.env` do script tạo dùng OpenAI-compatible adapter với Qwen3-4B; không yêu cầu Google API key. Chưa có mô hình đã fine-tune. Đăng nhập thử bằng Dev Login (đăng ký email) **chỉ trên localhost**. OAuth GitHub/Google cần client ID/secret và callback phù hợp. Không bật dev login trên production.

## 2. Dùng website

1. Đăng ký / đăng nhập trên localhost. Nhập URL Flask hoặc Click ở trang chủ và bấm Analyze; chờ job hoàn thành. Làm tương tự với kho thứ hai, ưu tiên nhánh/tag cố định. Hai repo có thể chọn trên trang AI Research.
2. Workspace có Tổng quan & Mã nguồn, AI Inspector, Timeline, Technical Debt, Contributors, API Evidence, Discovery Studio, Dependencies. Tổng quan chia ba mục; graph tách tab; Change Lab dùng reverse BFS; notebook ghi chú trong phiên và xuất Markdown. Bản đồ API mới hỗ trợ Python decorator, chưa khẳng định toàn luồng frontend–database.
3. Archie xuất hiện toàn web, chọn Auto / Website / Repository. Ví dụ “Mở thư viện”, “Mở Change Lab”, “Tôi muốn xuất báo cáo”, “Hướng dẫn train AI”. Bấm nút hành động để điều hướng. Bộ định tuyến dùng registry/rule, không tự tạo URL. Câu hỏi về mã nguồn có dẫn chứng theo snapshot; ID/dòng được kiểm tra, không phải chứng minh ngữ nghĩa.
4. AI Research: chọn hai snapshot đã phân tích, đặt tên nghiên cứu, lấy đoạn mã và README/docs, nhập câu hỏi/đáp án, giấy phép đã kiểm tra, xác nhận duyệt. Xuất JSONL sau khi có mẫu duyệt ở cả hai repo. Mẫu không phải đáp án chuẩn cho đến khi kiểm duyệt. Ghi chú/nhãn giữ trong trang đang mở; xuất trước khi rời trang.

## 3. BGE-M3 tùy chọn

Mặc định chạy BM25 + hash vector + RRF/graph. Để dùng semantic embedding: `ollama pull bge-m3`, sửa `EMBEDDING_MODEL=bge-m3` trong `.env`, giữ `EMBEDDING_BASE_URL=http://host.docker.internal:11434`, chạy `docker compose up -d --force-recreate backend worker`. Phân tích snapshot mới; snapshot cũ sẽ được reuse theo SHA và vẫn dùng baseline hash. Nếu muốn đánh giá lại cùng SHA, dùng database thử nghiệm mới riêng. Không xóa database cũ. Worker mới ghi cả hash và embedding kèm model tag vào JSON; query chỉ dùng embedding khi toàn bộ chunk cùng model, nếu lỗi fallback baseline. ZIP import hiện dùng hash. Chưa dùng pgvector ANN; có giới hạn mở rộng. Không gửi repo riêng tư sang model bên thứ ba khi chưa có quyền.

## 4. Train một LLM từ hai kho

Xem `research/README.md`. Toàn bộ pipeline thu thập, gán nhãn, chia nhóm, QLoRA, merge adapter, kiểm thử Ollama nằm trong `research/`; không tự chạy train trên website hoặc chạy code repo lạ. Dataset thật phải được nhóm kiểm duyệt. GPU cần thiết; Colab/Lab tùy tài nguyên. Dùng Qwen3-4B trước, sau khi đánh giá thành công mới đổi `LLM_MODEL=archaeologist-ai:v1`.

## 5. Kiểm thử và cập nhật Git

```powershell
cd frontend
npm.cmd ci
npx.cmd tsc --noEmit
npm.cmd run build
cd ..
docker compose exec backend pytest -q
docker compose exec worker pytest -q
```

Kiểm tra chi tiết ở TEST_RESULTS.md. Không push `.env`, dataset riêng tư, checkpoints/weights hoặc clone thí nghiệm. Tích hợp trên nhánh riêng sau khi build/test; chưa tự push hoặc sửa nhánh nhóm. Không dùng lại installer/bản vá cũ trên source này.
