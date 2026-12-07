# Nghiệm thu theo đề tài M1–M7 và yêu cầu mới

| Nội dung | Có trong source này | Giới hạn / cần nghiệm thu |
|---|---|---|
| M1, M2 | Giữ kiến trúc gốc, OAuth, public GitHub clone, ZIP, job queue, Docker | OAuth thật và private GitHub App clone chưa được nghiệm thu, không tuyên bố private repo support hoàn chỉnh |
| M3 | AST, symbols, import graph, chunking, SHA, BM25 + hash, optional BGE-M3 | Python và parser JS/TS bảo thủ; chưa pgvector/ANN, chưa mapping PR–hunk đầy đủ |
| M4 | Qwen-compatible provider, grounded reference IDs, repository Q&A, Archie website registry và điều hướng | Kiểm chứng cấu trúc chứ chưa entailment từng claim; không tự tạo URL; chưa kiểm thử LLM thật |
| M5 | Graph, reverse BFS shortest path, technical-debt, API evidence, notebook/plan | Phân tích tĩnh file-level; decorator Python mới, chưa đầy đủ UI→DB; ghi chú chỉ trong phiên |
| M6 | Test phân quyền, ZIP, chat history, research pairs, model tag isolation, CI | Không có real Postgres/Docker load test; benchmark còn cần labels thật, đo P50/P95, 3 lần đo, >=40 Q&A / >=10 impact |
| M7 | Source đã tích hợp, README, hướng dẫn chạy và research | Chưa deploy public hoặc production build |
| Yêu cầu mới: quản lý tên + URL + SHA | AI Research chọn 2 repo, tên nghiên cứu, description; CLI clone hai repo | Quyền/giấy phép phải kiểm tra thủ công; clone live chưa chạy |
| Hai đầu vào | Code + description thật từ snapshot; dataset preview/review/export JSONL | Không tự nhận ground truth |
| Một LLM | QLoRA script, split hai repo theo file, merge và evaluate | Chưa có GPU/trọng số fine-tuned, cần nghiệm thu export/LLM |

Không khẳng định đạt ngưỡng khoa học của tài liệu nhiệm vụ. Xem TEST_RESULTS.md cho kết quả thực tế. Đừng chạy bản này trên kho dữ liệu production chưa sao lưu.
