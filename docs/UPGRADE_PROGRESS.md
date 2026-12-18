# Nâng cấp Archaeologist · 17/12/2026

## Mốc bắt đầu

- integration/mvp, 656471c, 232 đường dẫn đang thay đổi, 135 kiểm thử đạt ở lượt chuẩn. Bảo toàn thay đổi hiện có.
- Phạm vi gồm giao diện, xác thực, phân tích mã, báo cáo, Archie, chuẩn bị triển khai và kiểm thử.

## Sửa lõi phân tích và xác thực

- Nối worker với bộ phân tích API dùng chung. Test ZIP thật đã khôi phục liên kết import → api_call → backend và impact. Kiểm thử ORM và khóa ghép đạt.
- Tách dựng tổng quan theo snapshot cho xuất trực tiếp, bổ sung biểu đồ và A4. Xác thực email sản xuất cần SMTP, mã xác nhận, cookie HttpOnly và thu hồi phiên khi reset.
- Chưa tìm thấy bộ Archaeologist-Final trong ba vị trí được chỉ định. Bản local được tách khỏi Docker hiện có vì đang có Cloudflare Tunnel.

- Đã nhận E:\Downloads\Archaeologist-Final.zip và xem 32 ảnh sáng/tối theo cặp. Dùng Inter, Archie, logo và hai nền sóng gốc. Đã thử 2 câu trên mỗi cấu hình Base, V2, Final. Chưa kết luận về chất lượng tổng thể.

- Đợt tiếp theo đã mở website bằng Edge trên 127.0.0.1:3100, kết nối PostgreSQL, worker và llama-server. Worker nhận GitHub, ZIP Lớp học, RAR lưu trữ và đoạn mã. Lớp học đạt 13 tệp, 8 tuyến GET, 2 bảng, 1 FK. Final có câu lặp không đạt tiêu chí dẫn chứng. all-minilm trả 384 chiều sau 48,68 giây khởi động nguội, lần lập chỉ mục đầu đã chuyển sang hash. Đường dẫn ZIP mới chưa hiển thị nên tiếp tục từ bản đã giải nén.

## Tiếp tục nghiệm thu & hoàn thiện (sau mốc 09:06 · 17/12/2026)

- **Kiểm thử toàn diện sau các thay đổi 08:47–09:06:**
  - Backend SQLite: **134/134 passed** (`7,23s`).
  - Backend PostgreSQL 16 thật (CSDL tạm cô lập trong `arch-review-656471c:55432`, đã dọn sau chạy): **133/133 passed** (`7,42s`, 1 ca `test_live_upload_pipeline` chỉ chạy SQLite đã được kiểm chứng trực tiếp qua worker thật bên dưới).
  - Parser-worker: **6/6 passed** (`0,74s`). Research tests: **16/16 passed** (`0,65s`). Frontend unit (`chatStream.test.mjs` + `reading.test.mjs`): **8/8 passed**. `tsc --noEmit` đạt `0` lỗi; `next lint` đạt `0` cảnh báo/lỗi; `next build` thành công (`BACKEND_INTERNAL_URL=http://127.0.0.1:8100`).
  - Manifest kiểm duyệt dữ liệu ngoại tuyến (`research/prepare_review_manifest.py`): chạy thành công (`read: 2060`, `projects: 12`, `train: 1585`, `validation: 225`, `test: 193`, `duplicates_or_shared_source: 51`, `secret_review: 6`, `remaining: 17997` tới mục tiêu 20.000 ở giai đoạn 6).
- **Kiểm thử luồng thật & hồi quy giao diện (`scripts/verify_ui.py` trên `127.0.0.1:3100` / `:8100`, giữ nguyên Docker + Cloudflare Tunnel trên `:3000/:8000`):**
  - Upload ZIP chia mảnh (`/api/source-uploads`) → worker hoàn tất trong `1,66s`, trích xuất đúng `2` bảng / `1` FK ERD, `3` luồng E2E có `1` phép tính tĩnh (`static_calculations`), xuất thành công `PDF`, `DOCX`, `Markdown`, điều hướng trực tiếp `cho xem erd -> action=erd`.
  - Playwright `scripts/verify_ui.py` trên **3 kích thước (`1500`, `390`, `1024`) × 2 chủ đề (`dark`, `light`) × toàn bộ trang & 11 tab + Chat + Lịch sử + tải PDF**: **150/150 ảnh chụp, `0` lỗi, `0` tràn ngang trang, tải PDF thật đạt 6/6 cấu hình**.
- **Sửa lỗi đã phát hiện trong lượt tiếp nối:**
  - `backend/app/intelligence.py`: sửa `verify_claim_grounding(..., strict=True)` để khối code trích dẫn nguyên văn trong ```` ``` ```` (có đối chiếu khớp bằng chứng) và số thứ tự danh sách `1.`, `2.` không bị báo sai `grounded=False`, vẫn chặn khối code bịa đặt và câu khẳng định thiếu trích dẫn (đã thêm test hồi quy trong `backend/tests/test_inference_admission.py`).
  - `backend/app/llm/openai_compatible.py`: mở rộng điều kiện gửi `repeat_penalty = 1.14` cho cả `http://host.docker.internal:` (không chỉ `127.0.0.1`/`localhost`).
  - `scripts/start-review.ps1`: nâng `LLM_MAX_TOKENS` từ `256` lên `384` để tránh cắt cụt câu tiếng Việt.
  - `frontend/app/styles/interface.css`: giữ `display: flex; flex-wrap: wrap; gap: 8px 12px` cho `.jewel-hero-stats` ở màn hình mobile `390px` (hết dính chữ giữa các chỉ số).
- **Ghi nhận trung thực còn lại:**
  - Kiểm thử streaming thật với `archaeologist:final-633` trên `:11437` đã hết lặp câu (`TTFT 12,31s`, tổng `19,35s`, `warning=None`), nhưng chất lượng câu trả lời của mô hình `Final-633` vẫn xuất hiện câu thừa chưa gắn `[E#]` / từ chối sớm (`grounded=False`) — thuộc phạm vi đánh giá & tinh chỉnh mô hình ở **Giai đoạn 6** và bộ hồi quy 60 câu Phụ lục B.
  - Không tự commit hoặc push Git theo yêu cầu.

## Đối chiếu & hoàn chỉnh theo tài liệu ĐÁNH GIÁ CHỨC NĂNG (PDF 6 trang · 17/12/2026)

- **Backend & trích xuất bằng chứng:**
  - `backend/app/flow_graph.py`: bổ sung `_extract_view_title()` tách tiêu đề thân thiện từ `<h1>`/`<h2>`/`<title>` của tệp View liên kết (gắn trường `title` vào từng luồng E2E); mở rộng đối khớp lệnh gọi HTTP từ frontend kể cả route không có tiền tố `/api/` (ví dụ `fetch('/borrow')`); định vị chính xác dòng hiển thị dữ liệu trong template (`{{`, `{% for`, `<%=`, `v-for`, `.map(` — ví dụ dòng `13–15` thay vì đầu tệp).
  - `backend/app/static_calculations.py`: nâng cấp `literal_rows()` hỗ trợ danh sách cột `INSERT INTO tbl (c1, c2) VALUES (...)`, nhiều câu `INSERT` trên cùng bảng, tách nhãn mô tả hàng (`label`) và hỗ trợ phép nối giao hoán `ON child.fk = parent.pk` lẫn `ON parent.pk = child.fk` + `ORDER BY`.
  - `backend/tests/test_final_upgrade.py`: thêm ca hồi quy `test_unseen_project_view_title_exact_output_lines_and_non_api_calls` kiểm chứng cả hai chiều `LEFT JOIN`, tiêu đề View, dòng output chính xác và route không có `/api/`.
- **Frontend & đồng bộ trải nghiệm (Trang 1–5):**
  - `frontend/app/components/LearningPanel.tsx`, `frontend/app/repos/[id]/page.tsx`, `frontend/app/components/ChatProvider.tsx`, `frontend/app/components/chat/ChatWidget.tsx`: nâng cấp 5 góc nhìn — Tổng quan có nút CTA `Lần theo một chức năng →` / `Nhờ Archie giải thích`, danh sách việc người dùng làm được kèm tiêu đề View và thẻ `Ví dụ cụ thể`; `Lần theo chức năng` theo 4 bước có dẫn chứng từng dòng, cảnh báo số âm/quá tải và nút lưu 1 bấm vào `Sổ bàn giao` (`api.createNote`); `Lộ trình đọc` (`planReading`) có thanh so sánh trực quan đề xuất hệ thống vs thứ tự tên tệp + liên kết `Tự kiểm tra (tùy chọn)`; `Nếu sửa mã` (`overlaps`) có nút chọn nhanh hàm dùng chung vs handler đơn lẻ, thanh trực quan và danh sách ca kiểm thử biên.
  - `frontend/app/components/ProjectSummary.tsx`: hiển thị tách bạch **tệp đã đọc** (`files_read/files_total`) với **tệp phân tích cú pháp** (`AST đầy đủ` / `phân tích tĩnh` / `chỉ đọc văn bản`) và chi tiết tệp bị bỏ qua/lỗi từ `/coverage`.
  - `frontend/app/library/RepositoryLibrary.tsx`: hiển thị rõ `branch · short_sha` ngay cạnh tên dự án trên từng thẻ Thư viện.
  - `frontend/app/components/RepoPanels.tsx`: hợp nhất lịch sử hội thoại giữa tab `Hội thoại` trong dự án và ngăn kéo nổi Archie từ cùng `/chat-history`.
- **Kiểm chứng toàn bộ sau chỉnh sửa cuối:**
  - Backend SQLite: **135/135 passed** (`6,47s`). Backend PostgreSQL 16 thật (CSDL tạm cô lập): **134/134 passed** (`6,86s`). Parser-worker: **6/6 passed** (`0,37s`). Research: **16/16 passed** (`0,37s`). Frontend unit (`chatStream.test.mjs` + `reading.test.mjs`): **8/8 passed**. `tsc --noEmit` (`0` lỗi), `next lint` (`0` cảnh báo/lỗi), `next build` thành công.
  - **Kiểm tra 01 (Dự án mới chưa dùng khi phát triển — `Thu-vien-sach.zip`, không phải `Lop-hoc.zip`):** upload & worker hoàn tất trong `2,1s`; `/stock` nhận đúng tiêu đề `Số sách còn trong kho`, dòng hiển thị `backend/templates/stock.html:13-15`, công thức `total_copies − COUNT(id)` với 2 dòng (`Clean Code: 3-2=1`, `Design Patterns: 2-3=-1`); `/borrow` nối đúng `frontend/borrow.ts:2` (route không có `/api/`); lưu & tải lại ghi chú `Sổ bàn giao` trong PostgreSQL đạt.
  - **Kiểm tra 02 (ORM FK & Xuất báo cáo trước khi mở Tổng quan):** `extract_erd_from_files` khớp chính xác **22/22 bảng, 27/27 khóa ngoại (100%, 0 dư/thiếu)** với `Base.metadata.tables`; xuất `/export/preview`, `PDF` (`92.388 bytes`, 2 trang, `3.053` ký tự chữ), `DOCX` (`61.071 bytes`), `MD` (`3.911 bytes`) và `summary1p` (đúng `1` trang) **trước khi gọi `/summary`** đều đầy đủ nội dung.
  - **Kiểm tra 03 (Đăng nhập email & xác nhận model AI):** đăng ký + đăng nhập email/mật khẩu trả `HTTP 200` (không lỗi `403`); `/api/llm/health` xác nhận `provider=openai_compatible`, `model=archaeologist:final-633`, `available=true`, `model_available=true`.
  - **Playwright `scripts/verify_ui.py` trên chính dự án mới `Thu-vien-sach.zip` (`1500/390/1024` × `dark/light`):** **150/150 ảnh chụp, `0` lỗi, `0` tràn ngang, tải PDF thật đạt 6/6 cấu hình**. Cụm Docker + Cloudflare Tunnel (`:3000`, `:8000`) được giữ nguyên hoạt động (`HTTP 200`).
  - Không tự commit hoặc push Git theo đúng yêu cầu.

## Nâng cấp bổ sung & Deploy lên Docker + Cloudflare Tunnel (17/12/2026 · 10:02)

- **Logo & Lá cờ ngôn ngữ:**
  - Thiết kế lại `frontend/public/final/logo.svg`, `frontend/app/icon.svg`, `frontend/app/icon.png` và `frontend/app/apple-icon.png` dạng lớp địa tầng xanh ngọc nền trong suốt (loại bỏ hoàn toàn khung vuông đen lệch tông ở chế độ Sáng/Tối và đồng bộ favicon trình duyệt).
  - Khôi phục lá cờ SVG Việt Nam (`VI`) và Vương quốc Anh (`EN`) ngay trong thanh chuyển ngôn ngữ trên `Header.tsx`.
- **Hỗ trợ tệp nén dung lượng lớn (tới 1 GB):**
  - Nâng giới hạn upload chia mảnh lên **1 GB** (`backend/app/uploads.py`, `frontend/app/HomeHero.tsx`), tăng giới hạn mảnh lên `512` (`4 MiB`/mảnh kèm tự thử lại 3 lần), dùng vân tay đầu/cuối tệp (`256 KB × 2`) cho tệp `> 32 MB` để không ngốn RAM trình duyệt (`frontend/lib/api.ts`).
  - `parser-worker/worker/source_archive.py`: lọc bỏ thư mục nặng/rác (`node_modules`, `.git`, `vendor`, `.venv`, `bin`, `obj`, `uploads`, ảnh/âm thanh/video nhị phân) **trước** khi tính hạn mức dung lượng giải nén (`500 MB` mã nguồn sạch, `max_file_bytes = 1 MB`), giữ nguyên kiểm tra bảo mật chống path traversal, symlink và tệp mã hóa.
- **Sửa lỗi phân loại dự án PHP/Web & làm rõ trọng tâm dự án:**
  - `backend/app/main.py` (`snapshot_summary`, `schema_version=3` tự làm mới cache cũ): bổ sung nhận diện đầy đủ `PHP`, `Composer/Laravel/Symfony`, `MySQL/PDO`, `C#`, `Ruby`, `HTML/PHP Views`; rút `entity_names` và tiêu đề View trước khi nhận diện lĩnh vực; mở rộng `domain_corpus` theo tên dự án + đường dẫn tệp + thực thể + route + symbol; thêm hồ sơ `Nền tảng Học Ngoại ngữ` (tiếng Hàn/từ vựng/ngữ pháp/flashcard) và hoàn thiện hồ sơ `Website Thương mại Điện tử`.
  - `backend/app/essential_intel.py`: ghi nhận đúng `tree_sitter_ast` cho `php`, `java`, `csharp`, `go`, `rust`, `ruby`, `kotlin`, `scala`, `swift`, `dart`, `lua` thay vì `source_only`.
  - `parser-worker/worker/parser.py`, `dependencies.py`, `backend/app/static_features.py`, `flow_graph.py`: bóc tách & giải phân giải `require`/`include`/`use` PHP, `import` Java/Go, `using` C#, route Laravel / PHP MVC Controller / trang `.php`.
- **Loại bỏ `Lộ trình đọc` & Nâng cấp sâu `Nếu sửa mã`:**
  - Gỡ `Lộ trình đọc` khỏi thanh điều hướng trên cùng (`Header.tsx`), thanh bên dự án (`repos/[id]/page.tsx`) và `LearningPanel.tsx`.
  - Tạo mới `backend/app/deep_impact.py` tích hợp vào `POST /api/repos/{id}/impact` và nâng cấp `DiscoveryStudio.tsx`: phân tích đầy đủ rủi ro (`Cao/Trung bình/Thấp`) + giải thích cụ thể, hàm/lớp bị chạm tới, điểm gọi từ tệp khác (`path:line` + snippet), tuyến/chức năng chịu tác động, bảng SQL/DB dùng chung (cảnh báo thao tác ghi/sửa/xóa), chuỗi tệp phụ thuộc ngược kèm loại cạnh và danh sách kiểm thử hồi quy cụ thể.
- **Kiểm thử tự động sau nâng cấp:** Backend SQLite **136/136 passed**, Backend PostgreSQL 16 **135/135 passed**, Parser-worker **7/7 passed**, Frontend unit **8/8 passed**, `tsc --noEmit` `0` lỗi, `next lint` `0` cảnh báo/lỗi.

- Tiếp tục trên integration/mvp, 296 đường dẫn đang thay đổi. Ưu tiên đặc tả mới cho khu vực phân tích. Kiểm thử riêng trên SQLite cổng 8100, giữ nguyên dịch vụ cổng 3000.

- P0 · Đã thay token, menu, bỏ quiz, thêm chọn theo cột Unicode, đóng gói đoạn mã, kiểm tra phiên bản và ghi chú. Worker 7/7. Backend 139/140 lần đầu, đã chỉnh lại điều hướng lệnh mở hướng dẫn khi có vùng chọn kiểu cũ, cần chạy lại. Hai ZIP đã có snapshot thử nghiệm.

- P1 · Màn hình Tổng quan, chức năng, kiến trúc, tác động ngược BFS và chất lượng lấy từ API /analysis theo snapshot. Đã thêm ghi chú từ đoạn mã, sửa và xuất Markdown. Backend 140/140 sau sửa, worker 7/7, frontend 8/8, tsc và ESLint qua. Đối chiếu Haneul phát hiện thiếu biến thể servlet có name và tiêu đề dùng chung, đang khắc phục.

- P1–P2 · Phát hiện lỗi ENGINE=InnoDB qua ảnh tablet. Đã sửa tách SQL, kiểm tra trực tiếp 71 bảng/86 FK HaneulKorean, users còn 15 cột. ORM toàn backend đạt 22/27. Ma trận đầu Edge 184 ảnh, 0 lỗi trang, 8 tải PDF. Luồng thực với final-633 đã tải PDF 172418 byte. Lần đầu E2 không liên quan nên giới hạn truy xuất bổ sung theo dependency trước khi thử lại.

- P2 · Bộ Edge sau sửa đạt 184/184 ảnh với 0 lỗi trang và không tràn chiều rộng tài liệu, đủ 8 PDF tóm tắt. HaneulKorean và Lớp học đều đã kiểm tra hai luồng thực sau nhập API, final-633 trả chưa đủ bằng chứng. Kéo chuột, chọn bằng Shift + mũi tên, tạo/sửa/xuất ghi chú, tác động, toàn màn hình và mở cột users.username đều đạt. Thêm kiểm thử wildcard Java và nhập trực tiếp từ trang chủ.

- P2 · Đã nhập ZIP Lớp học từ giao diện Edge, 22/22 chunk có vector 384 chiều local. Tải được báo cáo 3 định dạng và kiểm tra tóm tắt đúng 1 trang A4. Đã sửa tìm đích tác động để ưu tiên định danh AST khi truy xuất theo câu trả về mẫu giao diện thay vì hàm. Đang chạy kiểm thử sau cùng.

- Rerun · Edge nhập trực tiếp HaneulKorean 115385545 byte, worker hoàn thành sau 18 giây. Cả hai dự án mới có vector cho 1010/1010 chunk. Lượt chụp đồng thời với inference gặp timeout ảnh khi RAM trống xuống dưới 200 MB, sẽ kiểm lại tuần tự. PDF đủ 11 trang và bản tóm tắt 1 trang, DOCX và Markdown đã đọc lại.

- Hoàn tất nối tiếp & triển khai Docker (17/12/2026) · Nâng cấp `backend/app/analysis_view.py` + `frontend/app/components/LearningPanel.tsx` hỗ trợ trích xuất có dẫn chứng cho PHP MVC (`SourceCode`: 32 chức năng, 56 route, 199 cạnh, ngôn ngữ PHP/JavaScript/CSS), C# 3 tầng (`DoAnCNPM`: 7 nhóm chức năng BLL→DAL→SQL, 55 cạnh), chuẩn hóa ngôn ngữ đa nền tảng (60+ định dạng) và phân tầng `Frontend UI / Backend & API / Database & ORM`. Kiểm thử đạt: Backend SQLite **148/148**, Backend PostgreSQL 16 **147/147**, Parser-worker **7/7**, Research **16/16**, Frontend **8/8**, `tsc` `0` lỗi, `next lint` `0` cảnh báo. Build & triển khai thành công lên cụm Docker (`:3000/:8000` + PostgreSQL 16 + Cloudflare Tunnel) và chạy tuần tự đạt 100% 3 bộ kiểm thử Edge: `verify_selection.py` (`HaneulKorean.zip` 115 MB + inference thực `archaeologist:final-633` + PDF `144.192 byte`), `verify_reader_actions.py` (chọn chuột/phím, ghi chú Markdown, tác động vùng chọn, toàn màn hình Graph/ERD, bấm cột `users.username`), và `verify_ui.py` (**184/184 ảnh · 0 lỗi · 0 tràn ngang · 8/8 PDF**). Không tự commit hoặc push Git.

- Tiếp nhận đặc tả báo cáo 18/12, giữ 336 đường dẫn thay đổi. Tìm thấy Archaeologist-Demo.zip ở E:/Downloads, giải nén riêng, không thay Docker cổng 3000.

- Pha A · Đã chạy training/train.py, src/build.py, training/qwen.py trong bản sao tạm. 216 cụm, 18 nhãn, 39/44. 18 train và 6 validation Qwen qua kiểm tra. Đã khởi chạy benchmark per-request, không đổi trọng số dịch vụ. Mốc ba ZIP ban đầu 5/4, 13/8, 2/1 tệp và đường dẫn.
