# Kiến Trúc Hệ Thống — AI Codebase Archaeologist

```mermaid
flowchart LR
    U[Người dùng / Trình duyệt] -->|Next.js :3000| FE[Frontend UI + ChatWidget 3D]
    FE -->|REST & SSE /api/chat| BE[FastAPI Backend :8000]
    BE -->|Đọc/Ghi| DB[(PostgreSQL :5432)]
    BE -->|Hàng đợi Sync| WK[Parser Worker]
    WK -->|Clone & Bóc tách AST| DB
    BE -->|RAG + Intent Router| LLM[LLM Registry]
    LLM -->|openai_compatible| EXT[Gemini / OpenAI / Ollama / vLLM]
    LLM -->|mock| MOCK[Mock / Evidence-Only]
    LLM -->|custom| CUST[CustomLocalModelClient]
```

## Các thành phần chính
- **Frontend (`frontend/`)**: Next.js 15 + React 19. Giao diện tổng quan dự án (phân loại Web/App, ngôn ngữ %, công nghệ, phụ thuộc, cây thư mục/sửa code) và Chatbox Glassmorphism (`components/chat/*`).
- **Backend (`backend/app/`)**: FastAPI, SQLAlchemy, Pydantic Settings, xác thực OAuth GitHub/Google + JWT, upload `.zip`, xuất `.docx`/`.zip`, và `chat_router.py` (SSE streaming + lưu lịch sử `chat_messages`).
- **Lớp LLM (`backend/app/llm/`)**: Giao diện trừu tượng `LLMClient`, hỗ trợ streaming SSE, prompt tách riêng tại `prompts/*.md`.
- **Parser Worker (`parser-worker/`)**: Clone kho mã GitHub, phân tích AST, đồ thị phụ thuộc, lịch sử commit và tìm lỗi/nợ kỹ thuật.
