# Chất lượng dataset

Đã kiểm 614.906 cặp bằng chứng giữa các tập và chạy strict partition trên CPU. Train có 1.532/1.589 mẫu thuộc năm nhóm tự động đo được từ AST. Điều này đạt mốc số lượng tức thời, còn thiếu phân bổ 800 tác vụ website và 200 tác vụ Chatbox như thiết kế. Các nhóm ERD, điều hướng, sửa lỗi đã chạy test và hội thoại đa lượt cần thêm đầu ra chuẩn độc lập.

Đã chạy tokenizer Qwen từ snapshot local trên cả 2.060 mẫu. Độ dài lớn nhất lần lượt là 809, 518 và 1.001 token cho train, validation và test. Assistant-only loss mask qua kiểm tra ở mọi mẫu. Chưa chạy GPU với bản Final.

Kiểm tra riêng cho thấy 10, 3 và 5 đoạn evidence chính xác được dùng lại trong nội bộ train, validation và test. Đó là số đoạn source dùng chung, cần xem từng cặp câu hỏi khi duyệt để tránh đánh giá quá nặng một sự kiện. Không phát hiện evidence chính xác dùng chung qua các split trong lần chạy strict partition.

Chờ người dùng duyệt trước khi huấn luyện.

- train — 1589
- validation — 200
- test — 271

Đã kiểm 13890 ứng viên theo Git blob và quy tắc AST.

- pending_semantic_review — 7080
- pending_task_balance — 3131
- accepted_static_proof — 1950
- proof_verified_heldout_preserved — 605
- pending_non_python_evidence — 496
- pending_repeated_fact_pattern — 478
- verified_validation_reserve — 150

Quy tắc test contract đọc assertion từ source. Lượt xuất này không tạo kết quả chạy test cho bản sửa. Các kỹ năng hội thoại, sửa lỗi, điều hướng và điều phối công cụ cần thêm dữ liệu đánh giá độc lập.
