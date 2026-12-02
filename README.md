# AI Codebase Archaeologist

Nền tảng sử dụng AI phân tích mã nguồn & lịch sử Git giúp kỹ sư tiếp nhận dự án nhanh chóng: nhận diện loại ứng dụng (Web/Mobile/API), ngôn ngữ, công nghệ, phụ thuộc, lịch sử đóng góp, nợ kỹ thuật và tích hợp **Chatbox AI** hỗ trợ cắm API hoặc model tự huấn luyện.

---

## Cài đặt nhanh trong 5 phút

1. **Sao chép file cấu hình mẫu:**
   ```bash
   cp .env.example .env
   ```
   *(Mặc định `LLM_PROVIDER=mock` chạy được ngay mà không cần API key; hoặc điền `LLM_PROVIDER=openai_compatible` + `LLM_BASE_URL` + `LLM_API_KEY` + `LLM_MODEL` để dùng Gemini/OpenAI/Ollama).*

2. **Khởi chạy toàn bộ hệ thống bằng Docker:**
   ```bash
   docker compose up -d --build
   ```

3. **Truy cập ứng dụng:**
   - Giao diện Web: `http://localhost:3000`
   - API Backend & Docs: `http://localhost:8000/docs`

---

## Bảng biến môi trường chính (`.env`)

| Biến | Mô tả | Mặc định / Ví dụ |
| :--- | :--- | :--- |
| `LLM_PROVIDER` | Nhà cung cấp AI (`openai_compatible`, `mock`, `custom`) | `mock` |
| `LLM_BASE_URL` | Endpoint chuẩn OpenAI (Gemini, OpenAI, Ollama, vLLM) | `https://generativelanguage.googleapis.com/v1beta/openai` |
| `LLM_API_KEY` | Khóa API bí mật (chỉ dùng ở backend) | *(trống nếu dùng `mock`)* |
| `LLM_MODEL` | Tên model sử dụng | `gemini-2.5-flash` |
| `LLM_TEMPERATURE` | Độ sáng tạo khi trả lời (`0.0` – `2.0`) | `0.2` |
| `LLM_MAX_TOKENS` | Số token tối đa mỗi câu trả lời | `2048` |
| `LLM_TIMEOUT` | Thời gian chờ tối đa (giây) | `45` |
| `DATABASE_URL` | Chuỗi kết nối PostgreSQL | `postgresql+psycopg://archaeologist:archaeologist@postgres:5432/archaeologist` |
| `NEXT_PUBLIC_API_BASE_URL` | URL backend cho trình duyệt | `http://localhost:8000` |
| `CORS_ORIGINS` | Danh sách origin được phép gọi API | `http://localhost:3000` |
| `GITHUB_CLIENT_ID` / `SECRET` | OAuth đăng nhập bằng GitHub | *(tùy chọn)* |
| `GOOGLE_CLIENT_ID` / `SECRET` | OAuth đăng nhập bằng Google | *(tùy chọn)* |

---

## Tài liệu liên quan
- [Kiến trúc hệ thống (Mermaid)](docs/ARCHITECTURE.md)
- [Hướng dẫn tích hợp Chatbox & đổi API](docs/CHATBOX_INTEGRATION.md)
- [Hướng dẫn chuẩn bị Dataset & tự huấn luyện LLM](docs/LLM_TRAINING_GUIDE.md)
- [Lịch sử thay đổi (CHANGELOG)](CHANGELOG.md)
