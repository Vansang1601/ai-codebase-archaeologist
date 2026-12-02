# Hướng Dẫn Chuẩn Bị Dataset & Tự Huấn Luyện LLM Cho AI Codebase Archaeologist

Tài liệu này hướng dẫn cách bạn tự chuẩn bị dữ liệu, fine-tune một mô hình ngôn ngữ (LLM) riêng để phân tích mã nguồn tiếng Việt, và cắm trực tiếp vào hệ thống **mà không cần sửa code giao diện hay backend**.

---

## 1. Kiến trúc cắm model (Plug & Play)

Hệ thống đã tách lớp AI thành gói `backend/app/llm/`:
- `base.py`: Giao diện chuẩn `LLMClient` (`chat`, `embed`).
- `openai_compatible.py`: Kết nối mọi server chuẩn `/v1/chat/completions` (vLLM, Ollama, TGI, LM Studio, Gemini, OpenAI).
- `custom_model.py`: File khung mẫu nếu bạn muốn nạp thẳng checkpoint PyTorch/HuggingFace trong backend.
- `registry.py`: Tự động chọn provider theo biến `LLM_PROVIDER` trong `.env`.

---

## 2. Chuẩn bị Dataset (Định dạng JSONL)

Tạo tệp `data/train_code_qa.jsonl`, mỗi dòng là một mẫu hội thoại gồm cặp **câu hỏi + ngữ cảnh code + câu trả lời chuẩn có trích dẫn**:

```jsonl
{"messages": [{"role": "system", "content": "Bạn là AI Codebase Archaeologist, trả lời dựa trên bằng chứng [E1], [E2]."}, {"role": "user", "content": "Hỏi: Luồng đăng nhập OAuth nằm ở đâu?\n[E1] backend/app/auth_routes.py:45-90\n..."}, {"role": "assistant", "content": "Luồng OAuth được xử lý tại [E1] `backend/app/auth_routes.py` (dòng 45–90), gồm endpoint tạo URL chuyển hướng và callback cấp JWT session."}]}
{"messages": [{"role": "system", "content": "Bạn là AI Codebase Archaeologist..."}, {"role": "user", "content": "Hỏi: Hệ thống dùng database nào?"}, {"role": "assistant", "content": "Hệ thống sử dụng PostgreSQL kết hợp SQLAlchemy ORM, cấu hình tại [E1] `backend/app/database.py`."}]}
```

**Mẹo tạo nhanh dataset chất lượng:**
- Thu thập 300–1.000 mẫu từ các repo mẫu (FastAPI, Next.js, Django, Spring Boot...).
- Chia đều các nhóm câu hỏi: Tổng quan dự án, Luồng API & DB, Giải thích hàm/lớp, Phát hiện nợ kỹ thuật/bảo mật, và Hỏi đáp ngoài luồng.

---

## 3. Gợi ý Fine-tune (QLoRA trên GPU 12–16GB / Google Colab T4)

- **Model nền khuyên dùng:** `Qwen/Qwen2.5-Coder-3B-Instruct` hoặc `Qwen/Qwen2.5-Coder-7B-Instruct` (hiểu code + tiếng Việt rất tốt).
- **Công cụ:** `Unsloth` hoặc `LLaMA-Factory` với cấu hình QLoRA 4-bit (`r=16`, `lora_alpha=32`, `lr=2e-4`, `epochs=3`).

---

## 4. Thay model mới mà KHÔNG cần sửa code

### Cách 1 (Khuyên dùng): Chạy model thành OpenAI-compatible server
1. Export model đã train ra **Ollama** (`ollama create my-code-llm -f Modelfile`) hoặc **vLLM** (`vllm serve ./merged-model --port 8001`).
2. Mở `.env` và sửa đúng 4 dòng:
   ```env
   LLM_PROVIDER=openai_compatible
   LLM_BASE_URL=http://host.docker.internal:8001/v1
   LLM_API_KEY=local-token
   LLM_MODEL=my-code-llm
   ```
3. Khởi động lại backend (`docker compose up -d backend`) — toàn bộ Chatbox và trang Phân tích sẽ dùng model của bạn ngay lập tức.

### Cách 2: Nạp trực tiếp bằng Python trong `custom_model.py`
1. Mở `backend/app/llm/custom_model.py`, điền code nạp checkpoint vào `CustomLocalModelClient`.
2. Đặt `LLM_PROVIDER=custom` và `LLM_MODEL=./checkpoints/my-lora` trong `.env`.
