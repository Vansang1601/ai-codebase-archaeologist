# Nghiệm thu bổ sung — website V2 và dữ liệu theo quota

## Website

Địa chỉ đã kiểm tra là `http://localhost:3000`. Backend được build lại với `docker-compose.v2.yml`. Request health qua Next.js báo `archaeologist:v2` khả dụng. Hai lượt HTTP streaming qua proxy Next.js trả đầy đủ frame `delta` và `done`. Lượt đo bằng `smoke_website_v2.py` có TTFT 3,603 s, tổng 19,005 s, 17 frame delta. Delta là đơn vị SSE của frontend, không dùng số này làm token/s. Snapshot hệ thống ghi nhận 2.471/4.096 MiB GPU đang sử dụng trên toàn hệ thống. Working set của tiến trình llama-server khoảng 466 MiB tại thời điểm lấy mẫu, không phản ánh toàn bộ RAM, bộ đệm file hoặc peak. Các phép đo token/s từ runtime có trong `EVALUATION_V2_LOCAL.md`.

Browser automation host trả lỗi không khả dụng khi mở tab. Kết quả HTTP xác minh đường gọi thật từ proxy web, vẫn cần kiểm thử tương tác trực quan và toàn bộ action. Backend 88/88 đạt trên PostgreSQL riêng sau sửa Change Lab. Bộ test bao gồm ZIP nguồn không README, xác thực, phân quyền, tenant isolation và admission limit. Có cảnh báo phụ thuộc Starlette cùng cảnh báo độ dài khóa JWT của fixture test.

## Dataset và huấn luyện

Giữ nguyên bản 1.589 train, 200 validation và 271 test. Bản chọn theo quota xuất riêng gồm 308 train và 1.281 train reserve. 278/308 mẫu là source-only theo kiểm tra loại tệp và dạng tác vụ. Các tập validation và test giữ nguyên byte. 11.940 ứng viên chưa được tự động thăng hạng. Còn thiếu 1.692 train theo chỉ tiêu 2.000, đặc biệt hiểu dự án ở cấp nghiệp vụ, xác minh bản sửa và Chatbox. Xem bảng 12 nhóm trong `dataset_final_balanced/DATASET_COVERAGE.md`.

Fine-tuning Final chờ phê duyệt. Chưa có benchmark ba model trên cùng test và chưa có kết luận chọn Final.

Ca ZIP không README đã được mở rộng và chạy lại sau full suite. Kết quả đạt cho nhận diện nghiệp vụ thư viện, action mở `backend/routers/books.py:1` trên đúng snapshot và HTTP 403 khi tenant khác gửi cùng yêu cầu.
