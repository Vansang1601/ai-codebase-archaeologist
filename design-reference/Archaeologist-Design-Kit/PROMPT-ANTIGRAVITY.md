# ARCHAEOLOGIST — UI/UX REDESIGN V2

## Mục tiêu và nguồn chuẩn
Hãy làm việc trực tiếp trên repository AI Codebase Archaeologist đang mở trong Antigravity. Trước tiên đọc `package.json`, cấu trúc frontend, luồng nhập GitHub/ZIP, job status, theme provider, i18n, auth và trang kết quả. Không khởi tạo project mới, không đổi backend hoặc database nếu không cần. Không tự động commit/push.

Dùng các file theo thứ tự ưu tiên:
- `preview/01-design-reference.png`: ảnh chính xác về phong cách đã duyệt; ưu tiên ảnh này về màu, bố cục, ánh sáng, chất liệu. Đây là mockup tĩnh, không phải website đang hoạt động.
- `code/archaeologist-theme.css`: CSS token và kiểu chữ tái tạo gần đúng ảnh, điều chỉnh vào CSS/Tailwind hiện tại thay vì ghi đè mù quáng.
- `code/PyramidArchitecture.tsx`: component Three.js tham khảo, 6 mesh hình chóp/chóp cụt, vật liệu vật lý, môi trường phản xạ, xoay và tách tầng. Cần kiểm tra tương thích, build và tinh chỉnh trên project thật; chưa được chạy trong project của nhóm.
- `preview/demo.html`: bản demo offline, Canvas chiếu hình học 3D; dùng để hiểu tương tác, không copy làm ứng dụng chính. Tiến trình và dữ liệu trong demo là mô phỏng.
- `preview/02-home-demo.png`, `preview/03-exploded-demo.png`: ảnh trạng thái nguyên khối và tách tầng của demo tương tác, không phải chuẩn chất liệu cuối cùng.

## Thiết kế bắt buộc
Nền kem #F4F0E6, nền giấy #FCFAF4, sage #D4E2CB, mint #BBD4B6, màu chữ #20392A, màu nhấn #315D42, chữ phụ #516459, viền #CBD4C5. Dùng ánh sáng studio nhẹ và bóng tự nhiên; hạn chế gradient trong dashboard, không neon, không nền đen hoàn toàn, không lạm dụng card hoặc pill. Bo góc 6–10px cho nút/card, ô URL 14px. Header gọn, logo thật, giữ trang chủ/hướng dẫn/thư viện, giữ đăng nhập và ngôn ngữ. Dark mode xanh rừng nhẹ, dùng cùng theme store.
Font Inter (khuyến nghị, không khẳng định đây là font chính xác trong ảnh), ưu tiên tích hợp bằng next/font nếu tương thích, subset Latin và Vietnamese, fallback Segoe UI/Arial. Tiêu đề hero 42–78px, weight 700, line-height 1.06; body 17–21px; nav 15–16px; dashboard h1 32–44px, h2 24px, body 17px, code 14px. Giữ EN mặc định, VI tùy chọn; không hardcode bản dịch ngoài cơ chế i18n hiện có.

## Hero
Hai cột 47/53. Trái: tên sản phẩm/tiêu đề "Giải mã dự án cũ theo cách trực quan và dễ hiểu hơn.", mô tả ngắn, tab GitHub URL/ZIP, ô nhập URL rõ ràng, nút Bắt đầu phân tích, nút Xem dự án mẫu. Giữ validation, auth, upload và gọi API thực tế. Không gửi repo khi người dùng chỉ nhập link. Phải giữ branch input nếu app đang có.
Phải: kim tự tháp vuông cao, sáu tầng ghép thành một hình chóp, vật liệu kính acrylic xanh sage/xanh ngọc và một tầng champagne; bệ đá kem, phản xạ môi trường, viền vát, bóng mềm, nền không khung. Không dùng ảnh PNG xoay để giả 3D. Mục tiêu chất liệu sát ảnh tham chiếu; có thể cải thiện mesh, ánh sáng, vật liệu, đế và thêm nhãn trên mặt bằng texture nếu cần, không đánh đổi khả năng đọc.
Sáu tầng từ đỉnh: UI/Frontend, API, Backend Logic, Database & ORM, Configuration & Environment, Testing & CI. Đây là kiến trúc minh họa, không khẳng định mọi repo đều có sáu tầng. Label phải đọc được ở bên ngoài mô hình ngay cả khi xoay; nếu thêm chữ trên mesh, giữ chữ rõ và tránh bị lật.

## Tích hợp trạng thái thật
Dùng component client-side; kiểm tra React/Next/Three đang dùng rồi mới chọn version tương thích. Nếu chưa có Three.js: `npm install three` và `npm install -D @types/three` trong frontend, cập nhật lockfile đúng package manager. Nếu cần dynamic import `ssr:false`, dùng trong client component. Không thêm React Three Fiber nếu direct Three.js đủ dùng.
Component nhận `phase`: idle (chưa nhập), ready (URL hợp lệ), analyzing (job đang chạy thật), complete (job thành công), error (job lỗi). Dán URL hợp lệ chỉ tách nhẹ. Submit thành công bắt đầu tách tầng và xoay; phase phải lấy từ job hiện có, không dùng timer giả, không hardcode số phần trăm. `activeLayer` là tùy chọn, chỉ truyền khi có ánh xạ hợp lý; nếu không có tiến trình tầng, giữ nhãn minh họa độc lập, không báo trạng thái sai. Khi thành công mở đúng repository ID, có thể dùng nút mở kết quả. Lỗi hiển thị retry, không làm mất input; ngăn submit trùng. Có pause, drag, keyboard trái/phải, tách/ghép, prefers-reduced-motion, WebGL fallback, dừng render khi ngoài viewport, giải phóng geometry/material/texture khi unmount. Không 3D ở trang kết quả.

## Dashboard và bảo toàn tính năng
Giữ trang tổng quan 2D, danh sách module, cây thư mục, dependencies, Q&A dẫn chứng file/dòng, chất lượng code, chỉnh sửa code, export ZIP/DOCX, thư viện, chat toàn trang, auth GitHub/Google và các API thực tế nếu đã có. Chỉ cải thiện bố cục, kích thước chữ, khoảng trắng, contrast, responsive, không tự thay dữ liệu thật bằng mock. Không thay đổi secrets, .env thật hoặc tenant isolation.

## Kiểm thử và bàn giao
1. Rà soát file, ghi kế hoạch ngắn và tích hợp từng bước.
2. Kiểm tra `npm run build`, lint/test theo script thực tế, không xóa test để qua build.
3. Kiểm tra dark/light, EN/VI, GitHub URL, ZIP, lỗi mạng, job completion, mở đúng repo, navigation, responsive 360/768/1440px, WebGL fallback và reduced motion.
4. So sánh screenshot trang chủ với ảnh tham chiếu; kiểm tra kim tự tháp không cắt đỉnh/đế, không che input, đủ sáu tầng, có thể xoay và tách/ghép.
5. Báo cáo file thay đổi, dependency/version, lệnh kiểm thử và kết quả thực tế, ảnh sáng/tối và lỗi còn tồn tại. Không tuyên bố hoàn thành nếu chưa kiểm tra.
