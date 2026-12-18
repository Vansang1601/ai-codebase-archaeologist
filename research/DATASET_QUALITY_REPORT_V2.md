# Chất lượng dataset V2

## Nguồn và bảo toàn phiên bản

V2 giữ đủ 79 dòng pilot và không thay đổi các tệp pilot. Ledger 339 dòng vẫn ở `dataset_v1/legacy_review_ledger.jsonl`. Bảy dòng V2 có `legacy_id` được kiểm lại blob gốc và gắn nhãn mới giới hạn ở sự kiện AST quan sát được. Phần legacy chưa duyệt và 44 snapshot nội bộ chưa thể tái xác minh vẫn nằm ngoài gói.

| Nguồn mới | SHA | Giấy phép | Split |
|---|---|---|---|
| go-chi/chi v5.2.1 | `71307f9b7e4e9527638bc951c42b782cd1560331` | MIT | Train |
| pallets/itsdangerous 2.2.0 | `096c8d42545d3b68ea21a4f890fb2b2d8979c0bd` | BSD-3-Clause | Train |
| expressjs/express v5.1.0 | `cd7d4397c398a3f3ecadeaf9ef6ac1377bd414c4` | MIT | Test |

Train gồm Click, chi, itsdangerous; validation gồm 2048; test gồm Flask, RealWorld, Express. Builder kiểm SHA, line range, citation, dấu hiệu secret, repo/source family và toàn bộ evidence giữa các split, thêm kiểm tra Jaccard trên 5-token shingles cho excerpt từ 30 token trở lên. Ngưỡng 0,82 là kiểm tra bản sao gần đúng trên tập hiện có. Nó chưa đo được trùng lặp ngữ nghĩa hoặc dữ liệu đã xuất hiện trong pretraining.

## Kết quả kiểm chứng quan trọng

Patch Click PR #2733 lấy trực tiếp bằng `git diff` giữa merge commit `fdc6b020465751d26f9e74a707f2c058b0dd251f` và first parent `9ce8bd84a66526e194668e8d4a05c45dd5b067a4`. Builder giải nén source đã ghim vào thư mục tạm, chạy kiểm tra hành vi trước sửa, chạy `git apply --check`, áp diff upstream và chạy cùng kiểm tra lần nữa. Kết quả là **17 trước sửa**, **0 sau sửa**. Không thực thi câu lệnh hoặc patch do LLM sinh. Đây là một regression check hẹp. Hai dòng repair/validation dùng cùng thay đổi và cùng train split.

Các nhóm có nhãn từ AST ghi nhận tham số và statement trực tiếp. Nhãn tự viết từ source giới hạn phạm vi kết luận trong đoạn trích. Chưa có hai người duyệt độc lập cho mỗi câu và chưa có ground truth đầy đủ cho toàn bộ website. Báo cáo điểm phải giữ số ca từng tác vụ vì một vài metric test chỉ có một mẫu. Không đưa dữ liệu local-study, bản sao Git, ledger legacy, token hay cấu hình môi trường vào ZIP.

Đã so 3.489 cặp excerpt liên split theo bộ lọc gần trùng, không có cặp chạm ngưỡng. Tokenizer Qwen đúng revision base đã chạy trên CPU với Transformers 4.51.3 và 5.20.2. Cả 105 dòng đều có prompt label `-100`, phần đáp án giải mã khớp và có EOS. Token dài nhất là **809 train / 518 validation / 1.001 test**; không dòng nào vượt 1.024 token ở định dạng SFT. Kiểm này chỉ tải tệp tokenizer và config, chưa tải hay nạp trọng số mô hình.
