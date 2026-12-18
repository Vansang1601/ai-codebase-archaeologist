# Độ bao phủ dữ liệu V1

Pilot có 79 mẫu từ 4 repository và 4 nhóm ngôn ngữ/định dạng có bằng chứng trực tiếp gồm Python, JavaScript, TypeScript và SQL. Train chỉ gồm Click. Validation 2048 và test Flask/RealWorld đo thay đổi repository, nhưng phân bố tác vụ khác nhau nên không dùng để suy ra năng lực sản phẩm chung.

| Nhóm chức năng | Train | Validation | Test | Ghi chú |
|---|---:|---:|---:|---|
| Đọc code, định vị qua code và mô tả | 24 | 0 | 25 | Mẫu gốc đã qua sổ review cũ và kiểm lại Git. |
| Tổng quan dự án | 1 | 0 | 0 | Có nguồn từ README và metadata. |
| Nhận diện chức năng | 1 | 1 | 0 | Phân biệt code và tài liệu, chưa có nhãn coverage toàn dự án. |
| Công nghệ và framework | 1 | 0 | 0 | Manifest Python. |
| Kiến trúc | 1 | 0 | 0 | Public entry point, core, decorators. |
| Database/ERD | 0 | 0 | 2 | Cùng schema SQLite thật, gồm bài thực thể và bài chủ đích về FK. |
| Luồng dữ liệu, logic nghiệp vụ | 1 | 2 | 0 | Luồng callback và khởi tạo game. |
| Dependency Graph | 0 | 1 | 0 | Kết hợp wiring và constructor. |
| Impact Analysis | 0 | 0 | 5 | 3 import thật, 2 ca gỡ kết luận import sai. |
| Chẩn đoán, định vị lỗi | 1 | 0 | 0 | Một lỗi context Click có kiểm thử CPU tái hiện. |
| Chất lượng, chấm điểm | 1 | 0 | 0 | Rubric nhị phân về luồng báo lỗi có evidence. |
| Đối chiếu tài liệu với code | 1 | 0 | 0 | Docstring và hành vi của cùng hàm. |
| Chatbox đa lượt | 1 | 0 | 0 | Câu nối không dấu gắn với lỗi context. |
| Thiếu bằng chứng | 3 | 3 | 4 | Ưu tiên từ chối có scope. |
| **Tổng** | **36** | **7** | **36** | Số liệu máy đọc được trong `dataset_v1/dataset_stats.json`. |

Các nhóm chưa có mẫu riêng đủ điều kiện gồm phát hiện đầy đủ endpoint và luồng client–server, Git/commit/PR, bug detection tổng quát, sửa code/patch/test bản sửa, kiểm toán bảo mật, hiệu năng/profile, nợ kỹ thuật, refactor, tối ưu thuật toán, phát hiện trùng code, đánh giá độ hoàn thành, structured tool calls, nhiều nhiệm vụ, onboarding, ghi chú, search, share, export/report, import/retry và việc quản trị workspace. Các phân tích tĩnh đang có trên website vẫn phục vụ các mục tương ứng. Bộ mẫu này chưa thể huấn luyện chúng một cách độc lập.

Để tăng lên 20.000, thu thập theo cohort repository và phiên bản; thêm các dự án có migrations, test, lịch sử thay đổi và chuỗi UI–API. Với mỗi patch, giữ issue/diff gốc, test baseline và sau sửa, sandbox digest và exit code của công cụ allowlist. Với tác vụ bảo mật, dùng mô tả và kiểm chứng phòng thủ, lọc nội dung nhạy cảm. Duyệt claim cấp dòng rồi nhập vào split đã khóa theo family. Lặp trước với một cohort nhỏ có benchmark thực, sau đó tăng quy mô theo chất lượng.
