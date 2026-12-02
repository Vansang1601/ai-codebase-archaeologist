# Hướng Dẫn Tích Hợp & Thay Thế Model Cho Chatbox AI

## 1. Kiến trúc kết nối
Mọi lời gọi LLM đều đi qua backend (`POST /api/chat`), **tuyệt đối không lộ `LLM_API_KEY` ra trình duyệt**.

```text
Frontend (ChatWidget) ──SSE──► Backend (/api/chat) ──► Intent Router
                                                         ├── Hỏi dự án ──► RAG (PostgreSQL summary_json + chunks) + project_expert.md
                                                         └── Hỏi chung ──► general_chat.md
                                                                               │
                                                                               ▼
                                                                    backend/app/llm/registry.py
                                                                      ├── mock (MockLLMClient)
                                                                      ├── openai_compatible (Gemini/OpenAI/Ollama/vLLM)
                                                                      └── custom (CustomLocalModelClient)
```

## 2. Chế độ chạy không cần API Key (`mock`)
Đặt trong `.env`:
```env
LLM_PROVIDER=mock
```
Hệ thống trả về câu trả lời mẫu / trích xuất bằng chứng tĩnh (`evidence-only`), không bao giờ crash.

## 3. Gắn API Gemini / OpenAI / Ollama / vLLM
Sửa `.env` hoặc bấm nút **🔑** trực tiếp trên giao diện Chatbox:
```env
LLM_PROVIDER=openai_compatible
LLM_BASE_URL=https://generativelanguage.googleapis.com/v1beta/openai
LLM_API_KEY=your-key-here
LLM_MODEL=gemini-2.5-flash
```

## 4. Chuyển sang Model tự huấn luyện
1. Chạy model tự train của bạn bằng vLLM/Ollama ở cổng `http://localhost:8001/v1` và trỏ `LLM_BASE_URL` tới đó.
2. Hoặc cài đặt trực tiếp trong `backend/app/llm/custom_model.py` và đặt `LLM_PROVIDER=custom`.
