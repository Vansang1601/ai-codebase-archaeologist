# CHANGELOG — AI Codebase Archaeologist v2 (`feat/upgrade-v2`)

## Tóm tắt nâng cấp (PHẦN 0 – PHẦN 12)
1. **PHẦN 0 (`docs/DESIGN_TOKENS.md`):** Trích xuất bảng màu Sáng/Tối, typography, bo góc, kiểu Chatbox và animation chuẩn.
2. **PHẦN 1 (`.env.example`, `backend/app/config.py`, `backend/app/llm/`):** Chuẩn hóa biến môi trường (`TRASH_RETENTION_DAYS=30`, `ANALYSIS_MAX_CONCURRENT=1`, `LLM_PROVIDER=openai_compatible|mock|custom`), validate tiếng Việt, lớp LLM trừu tượng sẵn sàng cắm API hoặc model tự train.
3. **PHẦN 2 (`frontend/app/globals.css`):** Chuẩn hóa cỡ chữ (`16/14/20/28/40px`), `.skeleton-line`, `.empty-state`, `.toast-banner`, tôn trọng `prefers-reduced-motion`.
4. **PHẦN 3 (`HomeHero.tsx`, `StrataFigure.tsx`):** Bỏ mục "Thử ngay với...", kiểm tra link GitHub realtime, nút "Bắt đầu phân tích", và Mặt cắt mã nguồn khảo cổ 6 tầng có đường quét + đếm số liệu.
5. **PHẦN 4 (`RepositoryLibrary.tsx`, `repos/[id]/page.tsx`, `main.py`, `worker/main.py`):** Thư viện 6 tab, gắn thẻ, Thùng rác xóa mềm 30 ngày + khôi phục/xóa vĩnh viễn/dọn thùng rác, hàng đợi `ANALYSIS_MAX_CONCURRENT`, tiến độ SSE realtime 6 giai đoạn, dừng phân tích 2 lựa chọn & tiếp tục phân tích.
6. **PHẦN 5 (`RepoPanels.tsx`, `main.py`):** Dashboard Tổng quan 8 phần (Header, 7 thẻ KPI, "Dự án này là gì", lưới Chức năng chính, biểu đồ ngôn ngữ & công nghệ, sơ đồ kiến trúc 4 lớp, 4 Mục phân tích chính kèm vòng độ phủ % & cảnh báo tệp bỏ qua, dòng thời gian Git).
7. **PHẦN 6 (`DependencyMap.tsx`):** Định vị đường đi từ gốc, nhánh thượng nguồn/hạ nguồn kèm nhãn quan hệ, mặc định 1 cấp (chọn 1–3 cấp), lọc loại quan hệ, nút "Hiện toàn bộ" có cảnh báo, gắn nhãn `ước đoán` cho heuristic.
8. **PHẦN 7 (`RepoPanels.tsx`):** Trình duyệt mã nguồn nâng cấp (`Ctrl+P` tìm nhanh, lọc theo mục phân tích, multi-tab, Outline hàm/lớp, phân trang tệp lớn, nút "Giải thích đoạn đã chọn").
9. **PHẦN 8 (`report_builder.py`, `ReportExportModal.tsx`):** Xuất báo cáo chuẩn A4 (DOCX, PDF, Markdown) theo 3 mẫu mục đích với 11 mục nội dung và **Xem trước A4** khớp 100% trước khi tải (`<tên-dự-án>_BaoCao_<ngày>`).
10. **PHẦN 10 (`backend/Dockerfile`, `frontend/vercel.json`, `rate_limit.py`, `.env.production.example`, `docs/DEPLOY.md`):** Multi-stage non-root Dockerfile + healthcheck, cấu hình Vercel, rate limit theo người dùng/ngày, hướng dẫn deploy production.
11. **PHẦN 11 (`docs/LLM_TRAINING_GUIDE.md`):** Hướng dẫn chuẩn bị dataset JSONL, fine-tune QLoRA và thay model không cần sửa code.
12. **PHẦN 12:** Kiểm thử toàn bộ Docker build + endpoint và đóng gói `codebase-archaeologist-v2.zip`.
