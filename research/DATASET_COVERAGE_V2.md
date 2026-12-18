# Coverage V2

V2 có **105 mẫu**, gồm **55 train / 7 validation / 43 test**. Bảy repository có bằng chứng Python, Go, JavaScript, TypeScript và SQL. Pilot 79 mẫu nằm nguyên ở đầu từng split tương ứng. V2 có thêm 26 mẫu, gồm 7 dòng cũ được gắn nhãn lại bằng AST.

| Năng lực | Train | Validation | Test | Phạm vi |
|---|---:|---:|---:|---|
| Giải thích code và logic nguồn | 30 | 0 | 26 | Giải thích cũ và nhãn mới từ tham số, return/raise có trong AST. |
| Tổng quan, công nghệ, kiến trúc | 6 | 0 | 0 | Manifest, core/decorator và hợp thành router. |
| Nhận diện chức năng | 1 | 1 | 1 | Chức năng có trong source, chưa đo được recall trên toàn dự án. |
| ERD và database | 0 | 0 | 2 | Cùng schema SQLite ở Flask. |
| API, luồng, nghiệp vụ, dependency | 2 | 3 | 2 | Mô hình đăng ký route Go, callback Python, luồng backend JS và dependency. |
| Impact | 0 | 0 | 5 | Import trực tiếp và đối chứng kết luận sai. |
| Git và PR | 1 | 0 | 0 | PR Click #2733, commit gốc và source path. |
| Định vị lỗi và exception | 3 | 0 | 1 | Click, itsdangerous, chi và Express. |
| Bản sửa và kiểm chứng patch | 2 | 0 | 0 | Hai mục tiêu từ một thay đổi Click đã replay baseline/after. |
| Chất lượng và chấm điểm | 1 | 0 | 0 | Một tiêu chí rõ về hành vi stderr. |
| Hiệu năng | 1 | 0 | 0 | Nhận diện pool tĩnh và từ chối suy đoán thông lượng. |
| So tài liệu với code | 2 | 0 | 0 | Docstring/implementation Python và Go. |
| Hội thoại đa lượt | 1 | 0 | 1 | Vị trí và hành vi exception/callback. |
| Nhiều nhiệm vụ, chọn tool | 2 | 0 | 1 | JSON chọn task allowlist và câu hỏi hai ý. |
| Thiếu bằng chứng | 3 | 3 | 4 | Từ chối theo phạm vi dữ liệu có sẵn. |
| **Tổng** | **55** | **7** | **43** | Số liệu chi tiết trong `dataset_v2/dataset_stats.json`. |

Viết tắt, bỏ dấu và VI/EN xuất hiện trong một số mẫu có dẫn chứng. Lỗi chính tả có unit test cho router, chưa có bộ đánh giá suy luận đủ lớn. Website navigation và administration có logic quyền/điều hướng đang hoạt động; V2 chưa có nhãn huấn luyện chuyên biệt cho các thao tác đó. Chưa có coverage riêng cho kiểm toán bảo mật, technical debt, refactoring, tối ưu thuật toán, phát hiện trùng code, đánh giá độ hoàn thành toàn dự án, onboarding, báo cáo/export, sharing và nghiên cứu. Không có test-set patch replay hoặc profiling runtime. Mục tiêu 20.000 chỉ tính các mẫu train đã duyệt; V2 mới có 55.
