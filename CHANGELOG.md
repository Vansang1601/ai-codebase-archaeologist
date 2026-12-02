# CHANGELOG — AI Codebase Archaeologist (Chatbox & LLM-Ready v1)

## Thay đổi chính trên nhánh `feat/chatbox-llm-ready`
1. **Chuẩn hóa cấu hình & Docker (`.env.example`, `backend/app/config.py`, `docker-compose.yml`, `.gitignore`)**:
   - Hỗ trợ `LLM_PROVIDER` (`openai_compatible | mock | custom`), `LLM_TEMPERATURE`, `LLM_MAX_TOKENS`, `LLM_TIMEOUT`.
   - Validate bằng `pydantic-settings` kèm thông báo lỗi tiếng Việt.
   - Bổ sung healthcheck cho `postgres` và `backend`; bảo đảm `.env`, `*.pem`, `*.key` không bị commit.
2. **Lớp LLM trừu tượng (`backend/app/llm/`)**:
   - `base.py`, `openai_compatible.py` (hỗ trợ SSE streaming & `/embeddings`), `mock.py`, `custom_model.py` (khung cho model tự train), `registry.py`.
   - Tách system prompt ra `prompts/project_expert.md` và `prompts/general_chat.md`.
3. **RAG & Chatbox API (`backend/app/chat_router.py`, `backend/app/models.py`)**:
   - Lưu bảng `chat_messages` và `snapshot.summary_json` trong PostgreSQL.
   - Endpoints: `POST /api/chat` (SSE streaming), `GET/DELETE /api/chat/history/{project_id}`.
   - Router phân loại ý định: hỏi về dự án (RAG + bằng chứng), hỏi chung (`general_chat.md`), hoặc chưa chọn dự án.
4. **Giao diện Chatbox hiện đại (`frontend/app/components/chat/*`)**:
   - Thiết kế Glassmorphism + Neon Gradient (`theme.css`), `AIOrb` 3D phản ứng theo trạng thái, `MessageBubble` hỗ trợ Markdown + code block + nút copy + trích dẫn `[E1]`, `Composer` hỗ trợ Dừng/Tạo lại, `QuickChips`, `EvidencePanel` (chế độ Split-view toàn màn hình), tôn trọng `prefers-reduced-motion`.
   - Thêm hiệu ứng Tilt 3D cho thẻ Tổng quan dự án.
5. **Tài liệu mới**:
   - `docs/LLM_TRAINING_GUIDE.md`, `docs/CHATBOX_INTEGRATION.md`, `docs/ARCHITECTURE.md`, `README.md`.

## Việc bạn cần làm tiếp (TODO)
1. Sao chép `.env.example` thành `.env`, điền `LLM_API_KEY` (nếu dùng Gemini/OpenAI) hoặc giữ `LLM_PROVIDER=mock` để chạy thử.
2. Chuẩn bị dữ liệu `train_code_qa.jsonl` theo `docs/LLM_TRAINING_GUIDE.md` và fine-tune model của bạn (ví dụ `Qwen2.5-Coder`).
3. Triển khai model tự train qua vLLM/Ollama và trỏ `LLM_BASE_URL` trong `.env` về endpoint của bạn.
