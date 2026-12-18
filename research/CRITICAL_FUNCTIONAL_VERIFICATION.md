# Kiểm chứng bản sửa chức năng

Website V2 chạy tại `http://localhost:3000`. Lệnh khởi động từ gốc repository là `.\scripts\start-local-v2.cmd`. Lệnh tái sử dụng llama.cpp nếu adapter V2 đã nạp, sau đó khởi động Docker Compose bằng cấu hình V2.

## ZIP thật 20,51 MiB

Tệp thử là `Downloads/SourceCode.zip`, 21.505.040 byte. Cả hai luồng đo qua frontend localhost trong tenant thử riêng. Luồng cũ trả một HTTP 500 và một lần hết thời gian chờ 300 giây. Log Next.js xác nhận request nguyên tệp bị cắt tại 10 MB. Vì baseline lỗi, không có thời gian hoàn tất cũ để tính tỷ lệ tăng tốc. Upload mới dùng từng phần tối đa 4 MiB và tạo job sau khi các phần đã vào PostgreSQL.

| Chỉ số | Lượt đo luồng mới |
|---|---:|
| Truyền tệp, gồm khởi tạo phiên upload và đọc lại offset từ client mới | 2,318 s |
| Xác nhận archive và tạo repository, snapshot, job | 0,624 s |
| Từ nhận job đến lượt polling thấy hoàn tất | 3,158 s |
| Khôi phục và giải nén | 0,722 s |
| Lọc/đọc mã nguồn đã giải nén | 0,010 s |
| Ghi 77 source file | 0,110 s |
| AST và dependency | 0,023 s |
| Tạo và index 152 chunk | 0,261 s |
| Gọi semantic embedding | Chưa cấu hình trong lượt đo |
| HTTP Tổng quan | 0,085 s |
| HTTP ERD | 0,052 s |
| HTTP Chatbox “hi” trong lần chạy upload | 0,051 s |
| TTFT lượt sinh thật qua Chatbox V2 | 18,533 s |
| Toàn lượt sinh thật qua Chatbox V2 | 23,648 s |

Các số đo job con nằm trong số đo toàn job. Tổng quan hiện trả phân tích tĩnh trước; tác vụ LLM dài không chạy mặc định trong request tải trang. Bộ phân tích ERD không tìm thấy DDL trong ZIP PHP này. API trả 7 tên bảng quan sát được trong literal truy vấn, kèm tệp và dòng. Không suy ra kiểu cột hay FK khi chỉ có truy vấn. Một fixture độc lập có frontend, FastAPI và SQL migrations, không README, đã cho đúng 2 bảng và 1 FK khai báo.

Streaming trả 17 frame SSE trong lượt thử câu hỏi tiếng Anh qua Next.js và FastAPI. Frame SSE không tương đương token. Snapshot GPU toàn hệ thống là 2.475/4.096 MiB; chưa có phép đo RAM/VRAM đỉnh riêng theo request.

## Kiểm thử và phạm vi

- 92 backend test đạt trên PostgreSQL kiểm riêng, gồm hồi quy upload theo phần, replay, hoàn tất idempotent, chặn tenant khác, câu chào khi snapshot còn building, ERD SQL một dòng, FK tự tham chiếu và migration. 6 worker test đạt, gồm loại node_modules, giữ schema và từ chối đường dẫn thoát thư mục. 2 frontend test SSE đạt, lint và TypeScript đạt.
- Upload chưa hoàn tất có thể tạm dừng và tải tiếp bằng cách chọn lại đúng tệp và tên dự án trên cùng trình duyệt. Sau xác nhận, trang dự án dùng job đã lưu. Retry cùng upload không tạo job mới; lệnh resume analysis có thể tạo job khác dùng lại archive/snapshot. Worker có khóa phiên PostgreSQL để chỉ một tiến trình xử lý và đưa job còn trạng thái running về queued khi tiến trình mới khởi động.
- Câu chào và trạng thái repository phục vụ từ dữ liệu ứng dụng. Tra cứu snapshot giới hạn số đoạn đưa vào model. Đã bỏ lượt gọi model riêng cho phân tuyến trước mỗi yêu cầu nguồn và không tự gửi lại khi inference timeout. Chatbox nền tối dùng màu đặc.
- Chưa có phép đo p50/p95, tỷ lệ timeout qua tập đủ lớn, retrieval riêng hoặc frontend rendering. Chưa nghiệm thu mọi tab/action bằng trình duyệt, chưa thử gián đoạn đúng giữa một đợt parse trên website và chưa có bộ đánh giá accuracy theo chức năng. Các patch do hệ thống đề xuất vẫn cần kiểm thử cô lập trước khi áp dụng. Chưa bổ sung mẫu train mới trong lượt sửa runtime.
