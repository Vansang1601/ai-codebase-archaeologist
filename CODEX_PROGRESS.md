# Archaeologist · 17/12/2026

- Tiếp tục trên integration/mvp, 296 đường dẫn đang thay đổi. Ưu tiên đặc tả mới cho khu vực phân tích. Kiểm thử riêng trên SQLite cổng 8100, giữ nguyên dịch vụ cổng 3000.

- P0 · Đã thay token, menu, bỏ quiz, thêm chọn theo cột Unicode, đóng gói đoạn mã, kiểm tra phiên bản và ghi chú. Worker 7/7. Backend 139/140 lần đầu, đã chỉnh lại điều hướng lệnh mở hướng dẫn khi có vùng chọn kiểu cũ, cần chạy lại. Hai ZIP đã có snapshot thử nghiệm.

- P1 · Màn hình Tổng quan, chức năng, kiến trúc, tác động ngược BFS và chất lượng lấy từ API /analysis theo snapshot. Đã thêm ghi chú từ đoạn mã, sửa và xuất Markdown. Backend 140/140 sau sửa, worker 7/7, frontend 8/8, tsc và ESLint qua. Đối chiếu Haneul phát hiện thiếu biến thể servlet có name và tiêu đề dùng chung, đang khắc phục.

- P1–P2 · Phát hiện lỗi ENGINE=InnoDB qua ảnh tablet. Đã sửa tách SQL, kiểm tra trực tiếp 71 bảng/86 FK HaneulKorean, users còn 15 cột. ORM toàn backend đạt 22/27. Ma trận đầu Edge 184 ảnh, 0 lỗi trang, 8 tải PDF. Luồng thực với final-633 đã tải PDF 172418 byte. Lần đầu E2 không liên quan nên giới hạn truy xuất bổ sung theo dependency trước khi thử lại.

- P2 · Bộ Edge sau sửa đạt 184/184 ảnh với 0 lỗi trang và không tràn chiều rộng tài liệu, đủ 8 PDF tóm tắt. HaneulKorean và Lớp học đều đã kiểm tra hai luồng thực sau nhập API, final-633 trả chưa đủ bằng chứng. Kéo chuột, chọn bằng Shift + mũi tên, tạo/sửa/xuất ghi chú, tác động, toàn màn hình và mở cột users.username đều đạt. Thêm kiểm thử wildcard Java và nhập trực tiếp từ trang chủ.

- P2 · Đã nhập ZIP Lớp học từ giao diện Edge, 22/22 chunk có vector 384 chiều local. Tải được báo cáo 3 định dạng và kiểm tra tóm tắt đúng 1 trang A4. Đã sửa tìm đích tác động để ưu tiên định danh AST khi truy xuất theo câu trả về mẫu giao diện thay vì hàm. Đang chạy kiểm thử sau cùng.

- Rerun · Edge nhập trực tiếp HaneulKorean 115385545 byte, worker hoàn thành sau 18 giây. Cả hai dự án mới có vector cho 1010/1010 chunk. Lượt chụp đồng thời với inference gặp timeout ảnh khi RAM trống xuống dưới 200 MB, sẽ kiểm lại tuần tự. PDF đủ 11 trang và bản tóm tắt 1 trang, DOCX và Markdown đã đọc lại.

- Hoàn tất nối tiếp (17/12/2026) · Nâng cấp `backend/app/analysis_view.py` + `frontend/app/components/LearningPanel.tsx` hỗ trợ trích xuất có dẫn chứng cho PHP MVC (`SourceCode`: 32 chức năng, 56 route, 199 cạnh, ngôn ngữ PHP/JavaScript/CSS), C# 3 tầng (`DoAnCNPM`: 7 nhóm chức năng BLL→DAL→SQL, 55 cạnh), chuẩn hóa tên ngôn ngữ (`infer_file_language`/`display_language`, không còn `text` cho `.css`) và bổ sung phân tầng kiến trúc `Frontend UI / Backend & API / Database & ORM`. Toàn bộ bộ test đạt: Backend SQLite **148/148**, Backend PostgreSQL 16 **147/147**, Parser-worker **7/7**, Research **16/16**, Frontend unit **8/8**, `tsc --noEmit` `0` lỗi, `next lint` `0` cảnh báo. Đã build & triển khai bản mới nhất lên cụm Docker (`backend`, `worker`, `frontend` cổng `:3000/:8000` + PostgreSQL 16 + Cloudflare Tunnel) và chạy hoàn tất 3 kịch bản Edge tuần tự trực tiếp trên `:3000`: `verify_selection.py` (tải `HaneulKorean.zip` 115 MB, inference thực `archaeologist:final-633`, PDF `144.192 byte`), `verify_reader_actions.py` (bôi chuột/phím, ghi chú sửa/xuất `.md`, tác động vùng chọn, toàn màn hình Graph/ERD, bấm cột `users.username`), và `verify_ui.py` (**184/184 ảnh, 0 lỗi, 0 tràn ngang, 8/8 PDF đạt** trên 4 kích thước `390/768/1366/1920` × 2 chủ đề Sáng/Tối). Không tự commit hoặc push Git.

- Tiếp nhận đặc tả báo cáo 18/12, giữ 336 đường dẫn thay đổi. Tìm thấy Archaeologist-Demo.zip ở E:/Downloads, giải nén riêng, không thay Docker cổng 3000.

- Pha A · Đã chạy training/train.py, src/build.py, training/qwen.py trong bản sao tạm. 216 cụm, 18 nhãn, 39/44. 18 train và 6 validation Qwen qua kiểm tra. Đã khởi chạy benchmark per-request, không đổi trọng số dịch vụ. Mốc ba ZIP ban đầu 5/4, 13/8, 2/1 tệp và đường dẫn.

## Tiếp tục 18/12/2026 · Overview → Archie → Impact → Code Quality

- Khắc phục lỗi đầu cuối terminal: `exec_command` mặc định không khởi tạo được; tiếp tục bằng PowerShell có quyền phù hợp trong workspace. Không thao tác IDE, không train và không đổi model.
- Overview: sửa `backend/app/analysis_view.py` để đọc `name` từ `@WebServlet`, nhóm các URL của cùng servlet theo snapshot source, và khi JSP dùng chung tiêu đề thì dùng tên servlet đã kiểm chứng làm nhãn chức năng. Bổ sung ánh xạ `catalog`/`catalogs` → “Danh mục” và bỏ hậu tố `Servlet` khi tạo nhãn. Tiêu đề JSP vẫn được ưu tiên nếu không bị dùng chung.
- Regression mới: `backend/tests/test_analysis_view.py::test_named_servlets_disambiguate_a_shared_view_title` xác nhận hai servlet quản trị trỏ cùng JSP vẫn thành hai chức năng riêng; một servlet có hai URL vẫn được gom đúng; route count là 3 và title evidence còn nguyên.
- Kiểm thử: `test_analysis_view.py` 9/9; `test_final_upgrade.py` + `test_p1_upgrades.py` 16/16; Archie/context/inference/resumable upload 42/42; end-to-end/tenant/view inventory/security 17/17; frontend `chatStream.test.mjs` 5/5. Tổng lượt kiểm thử thành công được ghi nhận: 84 backend + 5 frontend (một test overview chạy lại sau khi mở rộng fixture, vẫn 9/9).
- Lần chạy đầu nhóm integration có 6 lỗi do `.env`/môi trường host kế thừa `DATABASE_URL` trỏ hostname Docker `postgres`; không phải test logic. Rerun cùng nhóm với SQLite cô lập trong `backend/test-review-local.sqlite`: 16/16 qua. Có cảnh báo Starlette về `httpx` trong test client; không ảnh hưởng kết quả.
- Archie: các test hiện có xác nhận định tuyến tiếng Việt/Anh, phát âm sai/không dấu, ngữ cảnh file và hội thoại, streaming action an toàn, patch preview không sửa source, xử lý provider lỗi và tenant isolation. Không có test live inference trong lượt này.
- Impact/quality: integration test trên PHP e-commerce và full-stack xác nhận dependency/cross-layer impact, route/schema liên quan; các test quality và inventory cũng qua. Không đo latency hay chạy benchmark model.
- Triển khai local: backend Docker không mount source; đã build và recreate duy nhất service `backend` theo cùng ba Compose file (`docker-compose.yml`, `.v2.yml`, `.final.yml`). Không đổi frontend, database, runtime hoặc tag model. Sau triển khai `http://127.0.0.1:8000/health` trả `{"status":"ok"}`, frontend `:3000` HTTP 200; chạy ngay trong backend container `tests/test_analysis_view.py`: 9/9.
- Tiếp theo: người dùng có thể kiểm tra Tổng quan tại `http://localhost:3000` trên repository hiện chọn. Sau đó tiếp tục xử lý lỗi thực tế ở Archie, impact và code quality; các regression hiện có đã qua nhưng chưa tuyên bố hoàn thành toàn bộ. Không chạy fine-tuning.
