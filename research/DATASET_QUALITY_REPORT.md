# Báo cáo chất lượng dataset V1

Đã kiểm tra cả 339 dòng gốc. Bản gốc trong `research/data/` và `research/splits/` được giữ để truy vết. Bản V1 độc lập nằm trong `research/dataset_v1/`. Ledger ghi quyết định mức ID cho cả 339 dòng. Không sao chép nội dung cách ly vào bộ Colab.

| Kết quả | Số mẫu |
|---|---:|
| Bản gốc có tất cả evidence khớp blob/dòng | 295 |
| Mẫu thiếu snapshot kiểm lại (RepairFlowAI 26, WebQuanLiTiemBanh 18) | 44 |
| Giữ tham chiếu gốc đủ điều kiện | 63 |
| Sửa và giữ tham chiếu impact | 2 |
| Tạm giữ ngoài V1 vì cần duyệt nội dung | 127 |
| Evidence khớp nhưng chỉ dùng để audit workspace, không đưa vào ZIP | 103 |
| Mẫu bổ sung từ Git đã ghim | 14 |
| **Bản V1** | **79** |

Hai bộ local-study không có checkout khớp trong workspace. Không tìm thấy snapshot có nguồn và quyền chia sẻ đủ để khôi phục trong lần này. Tài liệu của chính Archaeologist tại revision cũ có thể dùng nội bộ để quay lại duyệt; nguồn đó không được đóng gói vào pilot công khai. Nhóm chờ duyệt gồm template tự gắn cờ reviewed, cặp đáp án lặp của Flask, ví dụ JSON sai hợp đồng và các flow thiếu caller thật. Số 63 gồm phần nhãn từng được đánh dấu duyệt và đã kiểm lại bằng chứng, một số từ chối đủ phạm vi và các ca đã đối chiếu trực tiếp. Chưa có lượt chấm độc lập theo từng mệnh đề cho cả bộ.

Hai ID impact được sửa là `71cfc8bc8133a47ca4ef9c31` và `4c80550847e76637a6d79de1`. Đã kiểm đầy đủ tệp đích ở SHA gốc. Chúng không có import trực tiếp được mô tả trong đáp án cũ. V1 ghi nhu cầu bằng chứng nếu muốn kết luận tác động gián tiếp. Hai mẫu ERD trích từ SQL thật trong tutorial Flask tại SHA dự án gốc.

Train Click, validation 2048, test Flask và RealWorld. V1 chuyển 2048 từ test cũ sang validation và Flask từ train cũ sang test, do đó không so sánh trực tiếp điểm với mô hình từng huấn luyện trên dữ liệu cũ. Validator kiểm ID, canonical repository, nhóm nguồn nếu có, file path và toàn bộ đoạn bằng chứng sau chuẩn hóa trên từng cặp splits. Exact duplicate answer trong nguồn hợp lệ được loại. Trùng nguồn chỉ trong cùng một split được phép khi câu hỏi đo góc khác nhau. Chưa có phép đo nhiễm từ pretraining hay rà near-duplicate ở quy mô internet.

Quy trình đóng gói dùng danh sách tệp tường minh, bảo toàn license pinned và không đưa ledger, snapshot local, cấu hình môi trường hoặc các tệp công việc vào ZIP. Quét mẫu token phổ biến là kiểm tra bổ sung. Dataset pilot còn nhỏ và nhãn test chưa đủ để ra quyết định triển khai.

Đã kiểm toàn bộ 79 mẫu với tokenizer chính thức Qwen2.5-Coder-7B-Instruct tại revision `c03e6d358207e414f1eca0bb1891e29f1db0e242`, dùng Transformers 4.51.3 trên CPU. Toàn bộ prompt khớp tiền tố và có label `-100`. Phần được supervise giải mã lại đúng đáp án và chứa EOS. Token tối đa là 809 ở train, 518 ở validation và 1.001 ở test. Không có mẫu vượt 1.024 token trong phép đo này.

Kiểm thử CPU cuối gồm 84 backend trên SQLite, 10 research và 4 parser-worker, tất cả đều qua. Kiểm tra kiểu TypeScript, cú pháp 16 cell mỗi notebook và strict dry-run từ ZIP giải nén cô lập đều qua. Lần thử với PostgreSQL mặc định không kết nối được hostname của service Compose, nên kết quả SQLite chưa xác nhận migration PostgreSQL. Chưa có lần chạy CUDA, baseline A–D, smoke, checkpoint huấn luyện hoặc kiểm chứng DDP trên Kaggle.
