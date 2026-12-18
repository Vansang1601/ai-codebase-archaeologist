# Duyệt dữ liệu và chạy Kaggle Final

Bản cập nhật có 633 train, gồm 308 mẫu lõi và 325 mẫu bổ trợ từ kho mở rộng: 200 hợp đồng assertion trong source và 125 định vị khai báo ngoại lệ. Hai nhóm bổ trợ không chứng minh test đã chạy, không phải ca sửa lỗi đã kiểm chứng và không làm tăng số mẫu Chatbox. Giữ 200 validation và 271 test. Còn thiếu 1.367 mẫu so với mốc 2.000; dùng bảng coverage để đánh giá phần thiếu theo tác vụ, không chọn model theo tổng số mẫu.

Bản chọn theo quota nằm ở `dataset_final_balanced/`. Trong notebook hiện có, đặt `BUNDLE_OVERRIDE` thành đường dẫn của `kaggle_training_bundle_final_balanced.zip` dưới `/kaggle/input` và dùng SHA-256 của tập train tương ứng sau khi duyệt. Hai gói dùng cùng validation và test. Gói cân bằng là bản để rà độ thiếu hụt tác vụ, chưa đạt chỉ tiêu 2.000 mẫu.

Mở `dataset_final/DATASET_REVIEW.xlsx` hoặc `dataset_final/XEM_DATA_TRAIN.html`. Bộ lọc mặc định hiển thị tập đã xuất và hàng đợi. Chọn `VERIFIED` và từng split để xem tập chính thức. Đối chiếu path và line range với commit trong `SOURCE_MANIFEST.json`. `test_contract` mô tả assertion tại commit. Kết quả thực thi test cho bản sửa cần biên nhận riêng.

Sau khi người dùng duyệt phiên bản dữ liệu, gắn riêng tư `kaggle_training_bundle_final.zip` vào notebook `Archaeologist_Final_Training_Kaggle.ipynb`, bật Internet và GPU T4. Khi chọn T4 x2, notebook vẫn dùng một T4.

| Cell | Việc thực hiện |
|---|---|
| 1–3 | Kiểm tra GPU, CUDA, RAM, đĩa. Chọn bundle, kiểm tra runtime NF4. Giữ PyTorch của Kaggle. |
| 4–6 | Kiểm tra SHA-256 từng split, strict partition, tokenizer, chat template và assistant-only loss mask. Lưu định danh phiên chạy. |
| 7–8 | Kiểm tra nạp base đúng revision và chạy baseline validation. Có thể tiếp tục baseline đang dở. |
| 9–10 | Khởi tạo QLoRA r16/alpha32. Sau khi duyệt dữ liệu, điền SHA-256 của `train.jsonl` vào `APPROVED_DATASET_SHA256` tại cell 2. Chạy một bước smoke và đo thời gian thực. |
| 11–13 | Chạy một epoch nếu dự toán nằm trong ngân sách GPU. Lưu checkpoint và dùng `RESUME_FROM_OUTPUT` để nối phiên có cùng định danh. Lưu Kaggle Notebook Output trước khi rời phiên. |
| 14 | Đánh giá test độc lập. Kết quả được lưu theo từng mẫu và kiểm tra định danh khi resume. Các chế độ có sẵn trong script là thí nghiệm notebook, chưa thay cho nghiệm thu website A–D. |
| 15–17 | Xuất adapter, tokenizer, cấu hình, hash và gói log. Có thể bỏ qua merge tùy tài nguyên. |

Số liệu đối chiếu cho bản đã xuất nằm ở `dataset_final/dataset_stats.json`. Checkpoint và adapter V2 tiếp tục dùng làm baseline.
