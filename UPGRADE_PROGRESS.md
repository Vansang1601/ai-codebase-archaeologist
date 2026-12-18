# Tiến độ nâng cấp Archaeologist

## Trạng thái bàn giao

| Giai đoạn | Trạng thái |
|---|---|
| 1. Kiểm tra và sửa lỗi | Đã sửa và kiểm chứng các luồng chính qua API. Còn hạng mục chưa nghiệm thu. |
| 2. Giao diện | Đã nâng cấp các bố cục chính. Kiểm tra trực quan sáng/tối và kích thước màn hình chưa hoàn tất. |
| 3. Chức năng | Đã nâng cấp View, tổng quan, độ phủ, báo cáo và tìm tệp. Các nhóm còn lại có mức kiểm chứng ghi bên dưới. |
| 4. Archie và LLM | Đã tích hợp mascot, chat, lịch sử và cấu hình nhiều hồ sơ. Đã chạy inference mô hình Final hiện có. Còn bộ hồi quy 60 câu và các năng lực chưa nghiệm thu. |
| 5. Kiểm thử và khởi chạy | Next.js đang phục vụ tại http://127.0.0.1:3001. FastAPI tại 8002. Kiểm tra trực tiếp dừng khi Computer Use nhận phím Escape. |
| 6. Huấn luyện | Hoãn đến sau nghiệm thu website. Không chạy chuẩn bị dữ liệu, QLoRA hoặc xuất adapter trong đợt này. |

## Kết quả thực tế

- Next.js production build thành công. `node --test tests/chatStream.test.mjs` đạt 5/5. Backend `python -m pytest -q` đạt 123/123 với SQLite cô lập. Parser `python -m pytest -q` đạt 6/6.
- Luồng xác thực, gửi dữ liệu theo phần, tạo tác vụ, trích xuất, lập chỉ mục, lấy View và đọc tệp chạy trên backend/parser thật. Fixture 8 View độc lập được lập chỉ mục từ ZIP và RAR nén WinRAR mức 5. 8/8 tệp mở được qua API cho mỗi định dạng, bao gồm hai `index.html` độc lập. 8/8 liên kết trỏ đúng hàm theo AST trên mỗi định dạng. Đợt đo trực tiếp ZIP 1,078 giây, RAR 1,312 giây từ tiếp nhận đến đọc xong ca nhỏ. Không dùng các số này làm chuẩn hiệu năng cho kho lớn.
- PDF được đọc lại bằng pypdf, DOCX bằng python-docx và Markdown bằng UTF-8. Cả ba có tiêu đề tiếng Việt. PDF trả `application/pdf` với font Unicode nhúng.
- FastAPI xác minh mô hình `archaeologist:final-633`. Một lượt streaming có nguồn `backend/main.py:30–34`, thời gian tới đoạn đầu 9,125 giây, tổng 45,579 giây. Trình kiểm tra căn cứ trả `grounded=false` cho câu trả lời đó, vì vậy nội dung chưa đạt nghiệm thu chất lượng AI. Lệnh tiếng Anh mở hướng dẫn trả thao tác thật từ danh mục. Lịch sử có session đúng phiên bản và truy vấn phiên bản khác trả rỗng.
- GitHub, kiểm tra Docker/PostgreSQL, các kích thước màn hình, 60 tình huống hội thoại và nghiệm thu mọi nút chưa chạy đủ. Docker CLI tìm thấy nhưng daemon chưa mở. Preview dùng SQLite riêng trong `.venv/upgrade-preview.sqlite3`. CSDL và mô hình cũ được bảo toàn.
- Các log kiểm thử nằm trong `.venv/upgrade-*.log`. Kiểm thử fixture HTTP trong `.venv/upgrade_e2e.py`. Tài khoản kiểm thử thuộc preview cục bộ.

## Chạy lại và hoàn tác

- Build frontend bằng `npm run build`, đặt `BACKEND_INTERNAL_URL` trỏ về backend trước khi build. Chạy `npm run start -- --hostname 127.0.0.1 --port 3001` cho preview. Chạy `python -m uvicorn app.main:app` từ `backend` và `python -m worker.main` từ `parser-worker` với cùng `DATABASE_URL`. Dùng các cấu hình Docker Compose hiện có khi Docker sẵn sàng.
- Repo có thay đổi chưa commit từ trước. Dùng `git diff` đối chiếu từng tệp trong bảng dưới trước khi hoàn tác để giữ công việc sẵn có.
- Mascot tại `frontend/public/archaeologist-ui/archie-cloud.webp`, tạo bằng ImageGen tích hợp. Prompt lưu bên dưới để tái tạo.

  > Create Archie, a polished original 3D mascot isolated on a true transparent alpha background, square image. Friendly code research robot with a distinctly fluffy three-lobed cloud-shaped white ceramic head, a dark navy face panel and two softly glowing teal eyes, a tiny friendly smile, compact white and mint-teal body with rounded joints. Raise the viewer-right robot hand in a clear friendly wave. Full character from cloud head to feet, approximately 88% of the canvas, centered, clean silhouette readable at 40 pixels, pleasing for both white and deep navy UI. Soft studio lighting, no background, no ground shadow outside character, no words, no letters, no logo, no extra objects.

## Bảng triển khai theo nhóm

| Nhóm | Thay đổi và tình trạng | Tệp và bằng chứng |
|---|---|---|
| G01 | Đã đối chiếu cây làm việc Git và chạy build nền. Chưa chụp bản trước sửa hoặc kiểm kê từng nút. | `git status --short`, `git diff --check`, `upgrade-front-before.log` |
| G02 | Thiết kế lại banner, surface, điều hướng đang chọn, chế độ màu và bố cục trình đọc hai khung. | `HomeHero.tsx`, `workspace-upgrade.css`, `layout.tsx`. Build đạt. Kiểm tra trình duyệt chưa xong. |
| G03 | Đổi nhãn luồng, trình đọc, nhập và xuất. Cập nhật tiếng Việt/Anh cho các thành phần đã chỉnh. | `HomeHero.tsx`, `guide/page.tsx`, `repos/[id]/page.tsx`. Chưa rà toàn bộ chuỗi. |
| G04 | Giữ GitHub, dán mã và ZIP, thêm RAR nén, bỏ chọn thư mục trên trang nhập. Giữ API tương thích dữ liệu cũ. | `uploads.py`, `source_archive.py`, `pipeline.py`. ZIP/RAR thật, tiếp tục upload và cách ly tenant qua API. |
| G05 | Giữ đường dẫn gốc, chỉ bỏ lớp bọc khớp tên archive. Nhận diện nhiều ngôn ngữ, hiển thị độ phủ theo cách parser hỗ trợ. | `scanner.py`, `essential_intel.py`, `SourceViews.tsx`. Còn rà monorepo, Unicode và tỷ lệ lỗi toàn bộ trường hợp. |
| G06 | Tổng quan tĩnh ưu tiên tuyến và View có bằng chứng cho dự án có các tuyến GET/HEAD, vai trò chưa có bằng chứng được ghi rõ. | `static_features.py`, `main.py`, `test_view_inventory.py`. Còn đối chiếu README lỗi thời và nhiều framework. |
| G07 | Kiểm kê View theo đường dẫn, nối hàm xử lý có bằng chứng, hỗ trợ ba chế độ và mở đúng dòng trong trình đọc. | `FeatureEvidencePanel.tsx`, `SourceViews.tsx`, `test_view_inventory.py`. 8/8 API cho mỗi ZIP/RAR. Còn kiểm tra thao tác cuộn/phóng to/chọn mã trên trình duyệt. |
| G08 | Ghép tuyến với mã xử lý và tháo nhãn IDE khỏi đường mở bằng chứng. Quan hệ suy ra từ helper có nhãn riêng. | `static_features.py`, `FeatureEvidencePanel.tsx`. API e2e-flows hoạt động. Chưa đối chiếu tất cả bước, nhánh lỗi và nút. |
| G09 | Dùng tiếp bản đồ kiến trúc/phụ thuộc và dữ liệu import hiện có. | `DependencyMap.tsx`, `worker/dependencies.py`. Còn kiểm tra chuỗi hai chiều và sơ đồ lớn. |
| G10 | Giữ API map và ERD theo nguồn thật. Kiểm thử SQL khai báo khóa ngoại, khóa tự tham chiếu và tệp thiếu schema. | `erd_extractor.py`, `test_erd_sql_evidence.py`. API ERD chạy, chưa nghiệm thu mọi thao tác sơ đồ. |
| G11 | Thêm Ctrl/⌘+K vào tìm tệp; giữ các màn hình tìm kiếm, chẩn đoán và phát hiện chất lượng. | `RepoPanels.tsx`, `EssentialToolkitPanel.tsx`. Chưa xác minh đủ tìm tự nhiên, log và đánh dấu phát hiện. |
| G12 | Dùng tiếp các API so sánh/tác động của dự án. | `change_planner.py`, `essential_intel.py`. Chưa kiểm thử phiên bản tải lên, đổi tên và liên kết hai phía. |
| G13 | Giữ luồng đề xuất ca kiểm thử, checklist và ghi chú phát hành hiện có. | `essential_intel.py`, `EssentialToolkitPanel.tsx`. Chưa kiểm thử quy trình quản lý kết quả chạy ca. |
| G14 | Giữ thư viện và bản nháp tài liệu hiện có. | `RepositoryLibrary.tsx`, `EssentialToolkitPanel.tsx`. Chưa hoàn thiện ghim, đọc tiếp và tiến độ theo vai trò. |
| G15 | PDF mặc định; tải có xác thực, theo commit, báo lỗi; nhúng font Unicode cho PDF; đọc lại ba tệp. | `ReportExportModal.tsx`, `api.ts`, `report_builder.py`, `backend/Dockerfile`. Còn kiểm chứng hộp chọn hai chủ đề và sơ đồ đầy đủ trong báo cáo. |
| G16 | Giữ kiểm tra quyền và ghi chú bằng chứng theo phiên bản hiện có. | `access_policy.py`, `hardening.py`, `main.py`. Còn nghiệm thu đủ ba vai trò, cảnh báo mã đổi và chất lượng qua hai mốc. |
| G17 | Archie robot mây với ảnh alpha 480×480, chớp mắt/vẫy, tìm lịch sử không dấu, Markdown và tô màu mã, sao chép, dừng và tạo lại. | `ArchieMascot.tsx`, `ChatWindow.tsx`, `ChatWidget.tsx`, `MessageBubble.tsx`. Còn kéo độ rộng và kiểm tra tương tác trình duyệt. |
| G18 | Giữ xử lý ngữ cảnh và phân giải ý định đang có; kiểm tra một lệnh mở hướng dẫn và một câu giải thích mã. | `contextual_intent.py`, `chat_router.py`. Chưa chạy bộ 60 tình huống Phụ lục B. |
| G19 | Cách ly lịch sử theo tài khoản/dự án/phiên bản/hội thoại; kiểm tra streaming trả vị trí dòng từ đúng snapshot. | `chat_router.py`, `models.py`, `ChatProvider.tsx`, `ChatWidget.tsx`. Chưa kiểm tra cập nhật chỉ mục, đổi embedding hoặc chất lượng truy xuất trên tập độc lập. |
| G20 | Giữ bộ hành động điều hướng có danh sách cho phép. Các bài test frontend kiểm tra hành động hợp lệ và khóa phiên bản. | `website_agent.py`, `chatNavigation.ts`, `chatStream.test.mjs`. Mở hướng dẫn qua API đạt. Còn kiểm tra tất cả thao tác và Function Calling gốc. |
| G21 | Hồ sơ OpenAI-compatible theo tác vụ hội thoại, mã, tổng quan; trạng thái mô hình và nút kiểm tra trong Hồ sơ. | `config.py`, `llm/registry.py`, `ModelProfiles.tsx`, `.env.example`. Final chạy cục bộ. Còn đổi embedding, dashboard lịch sử kiểm tra và xác minh nhà cung cấp từ xa. |
| G22 | Hoãn theo yêu cầu. Giữ đủ đặc tả 20.000 mẫu train sạch, validation và test độc lập. | Mục huấn luyện bên dưới. |
| G23 | Đã nạp và gọi suy luận mô hình có sẵn ở giai đoạn 4. Các bước huấn luyện, lưu và đánh giá ứng viên thuộc giai đoạn 6. | Final-633 hiện có, `upgrade-chat-smoke.log`. Giai đoạn 6 chờ người dùng. |
| G24 | Build và các bộ test có số liệu. Site và API cục bộ phục vụ HTTP 200. Docker daemon không mở và Computer Use dừng theo phím Escape. | `upgrade-build-final.log`, `upgrade-back-verified.log`, `upgrade-parser-final.log`, `upgrade-front-unit.log`, `upgrade-website.log`. |

Tổng 72 tiêu chí. **2 đạt đầy đủ theo bằng chứng hiện có**, 47 kiểm chứng một phần hoặc còn yêu cầu chưa đạt, 17 chưa chạy đủ để kết luận, 6 hoãn đến giai đoạn 6.

## Tiêu chí nghiệm thu

### G01 · Rà soát toàn hệ thống  
- [ ] G01.1 — Chạy bản gốc, chụp trạng thái trước sửa và tái hiện góp ý giảng viên. **Kiểm chứng một phần**
- [ ] G01.2 — Kiểm kê từng màn hình, nút, API, tác vụ nền, parser, CSDL và pipeline AI. **Kiểm chứng một phần**
- [x] G01.3 — Đối chiếu thay đổi Git, giữ công việc đang có, nêu chức năng giữ, sửa, gộp, bỏ và lý do. **Đã kiểm chứng**

### G02 · Thiết kế toàn bộ giao diện  
- [ ] G02.1 — Kiểm tra trang chủ, dự án, trình đọc, sơ đồ, báo cáo, quản trị, cấu hình và nghiên cứu ở cả hai chủ đề. **Kiểm chứng một phần**
- [ ] G02.2 — Kiểm tra desktop, tablet, điện thoại, bàn phím và thu gọn thanh bên. **Kiểm chứng một phần**
- [ ] G02.3 — Đổi sáng tối rồi tải lại, kiểm tra màu chữ, khối mã, biểu đồ, popup và trạng thái đang chọn. **Kiểm chứng một phần**

### G03 · Tên chức năng, banner và ngôn ngữ  
- [ ] G03.1 — Trang “Quản trị” phải cho biết quản trị hệ thống, tài khoản, dự án hay mô hình nào. **Kiểm chứng một phần**
- [ ] G03.2 — Bật Việt/Anh, kiểm tra cả tooltip, lỗi, hướng dẫn và nút xuất. **Kiểm chứng một phần**
- [ ] G03.3 — Ẩn liên kết trống, loại thao tác trùng, hướng dẫn rõ điều kiện của mục chưa dùng được. **Kiểm chứng một phần**

### G04 · Nhập mã và quản lý tác vụ  
- [ ] G04.1 — Thử GitHub, ZIP, RAR có nén và dán mã. Không còn nhập thư mục. **Kiểm chứng một phần**
- [ ] G04.2 — Kiểm tra tệp lỗi, mã hóa, đường dẫn trùng, quá giới hạn và thiếu bộ giải nén. **Kiểm chứng một phần**
- [ ] G04.3 — Hủy, thử lại, tải lại trang, đối chiếu tiến độ và kết quả phiên trước. **Kiểm chứng một phần**

### G05 · Ngôn ngữ, framework và cây tệp  
- [ ] G05.1 — Thử nhiều framework, monorepo, đường dẫn dấu tiếng Việt và tên trùng. **Kiểm chứng một phần**
- [ ] G05.2 — Cây tệp phản ánh đường dẫn gốc, giữ thư mục models chứa mã và template nằm trong backend. **Kiểm chứng một phần**
- [ ] G05.3 — Công bố chính xác mức hỗ trợ của từng ngôn ngữ cùng số tệp đã đọc, bỏ qua, lỗi. **Kiểm chứng một phần**

### G06 · Mục đích, nghiệp vụ và thành phần  
- [ ] G06.1 — So mô tả với mã trong dự án có, thiếu hoặc có README lỗi thời. **Kiểm chứng một phần**
- [ ] G06.2 — Đối chiếu mục đích, tác nhân, luồng, thành phần, điểm chạy với nguồn có thể mở. **Kiểm chứng một phần**
- [ ] G06.3 — Thử API thuần và kho chỉ có chức năng đọc, tránh tự thêm màn hình hoặc thao tác ghi. **Kiểm chứng một phần**

### G07 · Trình xem mã và lỗi 8 View  
- [x] G07.1 — Mở riêng 8/8 View trong mẫu và kiểm tra đúng hai index.html. **Đã kiểm chứng qua API**
- [ ] G07.2 — Thử Giao diện, Xử lý, Xem cả hai và trường hợp một View có nhiều hàm. **Kiểm chứng một phần**
- [ ] G07.3 — Cuộn, mở nhiều tab, sao chép, quay lại, chọn đoạn dài và bật chat, kiểm tra vị trí đọc. **Kiểm chứng một phần**

### G08 · Chức năng và luồng xử lý  
- [ ] G08.1 — Theo một thao tác từ màn hình đến hàm, dữ liệu và phản hồi. **Kiểm chứng một phần**
- [ ] G08.2 — Nhấn từng nút sơ đồ để mở đúng phiên bản, tệp và số dòng trong web. **Kiểm chứng một phần**
- [ ] G08.3 — Thử nhánh lỗi, thiếu liên kết và quan hệ suy luận. Không còn bước mở IDE. **Kiểm chứng một phần**

### G09 · Kiến trúc và phụ thuộc  
- [ ] G09.1 — Phân biệt quan hệ import, lời gọi, trao đổi dữ liệu và liên kết suy ra. **Kiểm chứng một phần**
- [ ] G09.2 — Xem cả hai chiều của quan hệ và làm nổi chuỗi liên quan. **Chưa chạy đủ**
- [ ] G09.3 — Thử vòng phụ thuộc, thành phần độc lập và chế độ danh sách khi sơ đồ lớn. **Chưa chạy đủ**

### G10 · Bản đồ API và ERD  
- [ ] G10.1 — Từ một endpoint xem phương thức, nơi gọi, tham số, hàm xử lý và nơi đọc ghi. **Kiểm chứng một phần**
- [ ] G10.2 — Chọn bảng để theo khóa ngoại, mở model, schema hoặc migration thực. **Kiểm chứng một phần**
- [ ] G10.3 — Thử bảng đứng riêng, tự tham chiếu, hai khóa ngoại cùng đích và thiếu schema. **Kiểm chứng một phần**

### G11 · Tìm kiếm, chẩn đoán lỗi và chất lượng  
- [ ] G11.1 — Tìm tên hàm, đường dẫn và mô tả nghiệp vụ, kiểm tra Ctrl/Cmd+K. **Kiểm chứng một phần**
- [ ] G11.2 — Đối chiếu log đã lọc dữ liệu riêng với tệp và dòng, tách giả thuyết khỏi lỗi xác nhận. **Chưa chạy đủ**
- [ ] G11.3 — Xem hàm dài, mã trùng và vòng phụ thuộc. Lọc, ghi chú, đánh dấu đã kiểm tra. **Kiểm chứng một phần**

### G12 · Thay đổi và tác động  
- [ ] G12.1 — So hai commit hoặc hai phiên bản tải lên, kể cả đổi tên, xóa và thay đổi API. **Chưa chạy đủ**
- [ ] G12.2 — Chọn một cột hoặc hàm để xem tác động trực tiếp, gián tiếp và chưa chắc chắn. **Chưa chạy đủ**
- [ ] G12.3 — Mở chính xác hai phía của bản so sánh, kiểm tra trường hợp không có lịch sử Git. **Chưa chạy đủ**

### G13 · Kiểm thử và phát hành  
- [ ] G13.1 — Sinh ca thường, biên, lỗi từ thay đổi và ghép với test sẵn có. **Chưa chạy đủ**
- [ ] G13.2 — Ghi riêng ca đề xuất, đã chạy, đạt, trượt và bị chặn. Không ghi đề xuất là đã chạy. **Chưa chạy đủ**
- [ ] G13.3 — Tạo bản nháp ghi chú phát hành, biến cấu hình, migration và checklist còn thiếu. **Chưa chạy đủ**

### G14 · Thư viện, bàn giao và tài liệu  
- [ ] G14.1 — Tìm, ghim và đọc tiếp ở đúng dự án, tài khoản và phiên bản. **Chưa chạy đủ**
- [ ] G14.2 — Cung cấp lộ trình khác nhau cho lập trình viên, QA và BA, lưu tiến độ. **Chưa chạy đủ**
- [ ] G14.3 — Tạo bản nháp README, hướng dẫn chạy, API và bàn giao, giữ tài liệu gốc. **Chưa chạy đủ**

### G15 · Xuất báo cáo và tải tệp  
- [ ] G15.1 — Mở hộp xuất từ menu và Archie, kiểm tra PDF mặc định, màu và dấu chọn sáng tối. **Kiểm chứng một phần**
- [ ] G15.2 — Chọn nội dung, xem trước và tải thật PDF, DOCX, Markdown có dấu tiếng Việt. **Kiểm chứng một phần**
- [ ] G15.3 — Mở cả ba tệp, kiểm tra sơ đồ, đường dẫn, trang và thông báo khi API trả lỗi. **Kiểm chứng một phần**

### G16 · Cộng tác và quản trị  
- [ ] G16.1 — Kiểm tra các vai trò quản trị, thành viên và người chỉ xem theo quyền thực. **Kiểm chứng một phần**
- [ ] G16.2 — Ghi chú gắn tệp, dòng, phiên bản, cảnh báo khi mã đổi và giới hạn người đọc. **Kiểm chứng một phần**
- [ ] G16.3 — So sánh chất lượng giữa hai mốc, hiển thị mẫu số và chi tiết thay vì điểm tùy ý. **Chưa chạy đủ**

### G17 · Thiết kế chatbox Archie  
- [ ] G17.1 — Thay ảnh cũ bằng robot mây xanh ngọc, thử trạng thái chờ, trả lời, lỗi và giảm chuyển động. **Kiểm chứng một phần**
- [ ] G17.2 — Thu nhỏ, kéo rộng, toàn màn hình, quay lại trình đọc, kiểm tra vùng chọn và bản nháp. **Kiểm chứng một phần**
- [ ] G17.3 — Tìm lịch sử không dấu, dừng, thử lại, sao chép, mở trích dẫn và kiểm tra cách ly hội thoại. **Kiểm chứng một phần**

### G18 · Hiểu tiếng Việt và hội thoại  
- [ ] G18.1 — Chấm câu ngắn, viết tắt, không dấu, sai chính tả, Việt–Anh theo từng nhóm. **Chưa chạy đủ**
- [ ] G18.2 — Thử cùng câu trong nhiều ngữ cảnh, câu nối tiếp, sửa ý, đại từ và phủ định. **Chưa chạy đủ**
- [ ] G18.3 — Đo hỏi lại đúng lúc, không đoán khi “đk”, “tk” hoặc “cái đó” có nhiều đích hợp lý. **Chưa chạy đủ**

### G19 · Hỏi mã nguồn và truy xuất  
- [ ] G19.1 — Bôi đen rồi hỏi, kiểm tra đúng đoạn, hàm và phiên bản, bỏ chọn được. **Kiểm chứng một phần**
- [ ] G19.2 — Tìm chéo tệp, truy xuất bằng từ khóa và ngữ nghĩa, xác minh bằng chứng. **Kiểm chứng một phần**
- [ ] G19.3 — Thay đổi tệp, cập nhật chỉ mục, kiểm tra trích dẫn cũ và ranh giới giữa hai dự án. **Kiểm chứng một phần**

### G20 · Điều khiển website qua chat  
- [ ] G20.1 — Kiểm kê mọi chức năng, thử mở trang, chuyển chủ đề, tìm hàm, xem cả hai, mở ERD, cấu hình, báo cáo. **Kiểm chứng một phần**
- [ ] G20.2 — Đối chiếu hành động thật, không bấm hai lần, không làm trái phủ định hoặc vượt quyền. **Kiểm chứng một phần**
- [ ] G20.3 — Ngắt LLM, kiểm tra trợ giúp và điều hướng cục bộ, trạng thái lỗi và khôi phục. **Chưa chạy đủ**

### G21 · Cấu hình nhiều LLM  
- [ ] G21.1 — Kiểm tra hồ sơ local và kết nối có quyền sử dụng, giới hạn tham số và kiểm tra từng năng lực. **Kiểm chứng một phần**
- [ ] G21.2 — Đổi mô hình theo tác vụ, đổi embedding và xác minh phiên bản chỉ mục. **Kiểm chứng một phần**
- [ ] G21.3 — Thử timeout, sai khóa, model chưa nạp, mất kết nối, không gửi mã ra ngoài khi chưa được phép. **Kiểm chứng một phần**

### G22 · Dữ liệu huấn luyện  
- [ ] G22.1 — Thống kê nguồn được phép, nhóm, ngôn ngữ, trùng lặp và mẫu bị loại. **Hoãn giai đoạn 6**
- [ ] G22.2 — Kiểm tra mục tiêu 20.000 mẫu train hợp lệ, validation và test riêng theo họ dự án. **Hoãn giai đoạn 6**
- [ ] G22.3 — Đối chiếu nhãn, câu trả lời, đường dẫn và tính đa dạng. Không dùng bảng chấm để train. **Hoãn giai đoạn 6**

### G23 · Train, triển khai thử và đánh giá AI  
- [ ] G23.1 — Đo mô hình ban đầu, kiểm tra tài nguyên, chạy thử và xác minh lưu, nạp lại checkpoint. **Hoãn giai đoạn 6**
- [ ] G23.2 — Khi đủ điều kiện, train thật, theo dõi số mẫu, loss, tài nguyên và khả năng tiếp tục. **Hoãn giai đoạn 6**
- [ ] G23.3 — So sánh trước sau trên tập giữ riêng, thử qua API và UI, giữ khả năng quay về bản cũ. **Hoãn giai đoạn 6**

### G24 · Tích hợp, hiệu năng và bàn giao  
- [ ] G24.1 — Build, kiểm tra kiểu, lint, test backend, frontend, tích hợp và trình duyệt theo stack thực. **Kiểm chứng một phần**
- [ ] G24.2 — Đo thời gian phân tích, bộ nhớ, phản hồi API, tải lại, mất mạng, quyền truy cập và dữ liệu cá nhân. **Kiểm chứng một phần**
- [ ] G24.3 — Đối chiếu toàn bộ 24 nhóm, báo tệp sửa, kết quả thật, lỗi còn lại, cách chạy và hoàn tác. **Kiểm chứng một phần**

## Yêu cầu huấn luyện dành cho giai đoạn 6

## 10. Huấn luyện thật, có thể tái lập và so sánh

**Phân biệt ba việc** — Bộ phân loại ý định giúp chọn thao tác. Truy xuất cung cấp kiến thức mới của dự án. Tinh chỉnh LLM dạy cách dùng bằng chứng, hiểu ngôn ngữ tự nhiên, giải thích và chọn công cụ. Đếm 20.000 dòng JSONL hoặc huấn luyện phân loại không đồng nghĩa đã tinh chỉnh mô hình sinh.

### 10.1. Kiểm kê và đo ban đầu

- Tìm pipeline thật, script, định dạng dữ liệu, mã mô hình gốc, tokenizer, template hội thoại, adapter, checkpoint, nhật ký và báo cáo trước đó. Kiểm tra riêng Qwen2.5-Coder-7B, bản final-633, dữ liệu ý định và qwen_candidates.jsonl.gz nếu tồn tại. Xem đây là manh mối cần kiểm chứng. Kiểm tra tương thích giữa mô hình train và bản dùng để suy luận. Không dùng nhầm tệp suy luận đã lượng tử hóa làm checkpoint train.
- Kiểm tra GPU, VRAM thực trống, RAM, dung lượng, hệ điều hành, CUDA nếu có, thư viện và thời gian chạy thử. Không mặc định 7B sẽ vừa máy. Chọn cấu hình theo phép đo. Không tải trọng số lớn, thuê GPU hoặc truyền mã ra ngoài khi chưa được cho phép.
- Đo mô hình đang chạy trên các dự án kiểm định tách biệt. Đo tiếp với truy xuất và công cụ được cải tiến, rồi mới so với adapter mới trên cùng điều kiện. Nếu lỗi do không tìm thấy tệp hoặc LLM không chạy, sửa nguyên nhân đó trước.

### 10.2. Mục tiêu 20.000 mẫu **train hợp lệ sau khi làm sạch**

| Nhóm chính, mỗi mẫu chỉ đếm một lần | Số mẫu train |
|---|---:|
| Mục đích, đối tượng và tổng quan nhiều loại dự án | 4.000 |
| Giải thích từng đoạn, hàm, tệp và câu hỏi tiếp nối | 4.000 |
| Nhận diện chức năng, quy tắc và vai trò nghiệp vụ | 3.000 |
| Lần theo luồng, tìm nguyên nhân lỗi, quan hệ gọi và tác động | 2.500 |
| Kiến trúc, phụ thuộc và thành phần quan trọng | 1.500 |
| Cơ sở dữ liệu, truy vấn và ERD | 1.500 |
| Hướng dẫn sử dụng website và xử lý tình huống không khả dụng | 1.500 |
| Điều hướng, tham số công cụ, từ chối thao tác sai hoặc hỏi lại | 1.000 |
| Duyệt thay đổi, đề xuất cải tiến và sinh ca kiểm thử | 1.000 |
| **Tổng** | **20.000** |

- Dành thêm dữ liệu độc lập cho validation và test ngoài 20.000 mẫu train. Nếu chỉ có 20.000 mẫu tổng, báo số thực từng tập và phần còn thiếu. Một hội thoại nhiều lượt tính một mẫu. Khi định dạng train, chỉ tính loss trên phần đáp án trợ lý và lời gọi công cụ cần học. Kiểm tra tokenizer trên tiếng Việt và đánh dấu các mẫu bị cắt mất đáp án hoặc nguồn. Không nhân bản cho đủ số.
- Phân bổ chéo giữa các nhóm. Mục tiêu khởi điểm ít nhất 30% có câu ngắn hoặc viết tắt, 20% không dấu/sai chính tả/trộn Anh–Việt, 25% nhiều lượt, 15% có mơ hồ, phủ định, thiếu bằng chứng hoặc thiếu quyền. Các cờ có thể trùng. Bảo đảm có cả câu dài và câu hỏi kỹ thuật khó. Đo và công bố tỷ lệ thực.
- Đa dạng dự án và ngôn ngữ. Có ứng dụng nhiều tầng, View trong backend, SPA, API thuần, CLI, thư viện, monorepo, thiếu README, README sai, tệp trùng tên, quan hệ động và dự án không có Git. Tạo cặp đối chứng cùng câu khác ngữ cảnh, cùng ý khác câu, khác một từ làm đổi hành động. Cố ý có ví dụ **không nên gọi công cụ**.
- Chỉ dùng nguồn được phép. Lọc khóa, dữ liệu cá nhân và mã không được dùng để train. Mỗi mẫu giữ mã mẫu, nguồn/quyền sử dụng, họ dự án, phiên bản, ngôn ngữ, nhóm, hội thoại, trạng thái màn hình, đoạn trích có dòng, ý định, đối tượng, hành động mong đợi hoặc rỗng, lý do cần hỏi lại và đáp án chuẩn. Tách nhãn khỏi nội dung đầu vào. Dùng đúng định dạng công cụ của mô hình.
- Chia theo họ dự án, phiên bản liên quan và nhóm câu diễn đạt trước khi tạo biến thể. Loại trùng chính xác và gần trùng giữa các tập. Kiểm tra nguồn, đường dẫn, dòng, đối số và đáp án bằng chương trình khi có thể. Duyệt thủ công mẫu phân tầng và các trường hợp mơ hồ. Không cho dữ liệu dự thảo hoặc câu trả lời AI chưa xác minh vào train một cách tự động.
- Các ví dụ công khai trong tài liệu và hai phụ lục dùng cho hồi quy khi phát triển. Không dùng chúng để chứng minh khả năng tổng quát. Tập test cuối phải chưa từng được dùng để sửa prompt, chọn cấu hình hoặc tạo dữ liệu train.

### 10.3. Chạy huấn luyện và đưa vào sử dụng

1. Kiểm tra dữ liệu và chạy thử vài chục mẫu để kiểm tra định dạng, phần token tính loss, lưu/nạp adapter, dung lượng và tốc độ. Không báo lần chạy thử là train đủ.
2. Nếu tài nguyên phù hợp, thực hiện fine-tune có giám sát với LoRA hoặc QLoRA theo pipeline tương thích. Chọn độ dài chuỗi, batch, tích lũy gradient, tốc độ học, số epoch và tham số adapter từ kết quả thử. Ghi seed, môi trường, phiên bản mã, mã băm dữ liệu và cấu hình. Kiểm tra khả năng tiếp tục từ checkpoint.
3. Theo dõi tiến độ thật, số mẫu đã dùng, bước, loss train/validation, chỉ số theo tác vụ, VRAM, thời gian và lỗi. Lưu checkpoint riêng, dừng sớm khi cần. Chọn bản tốt trên validation, không chọn chỉ theo loss train. Giữ nguyên mô hình đang phục vụ.
4. Nếu máy không đủ tài nguyên, giữ bản ổn định, xuất cấu hình và lệnh chạy/tiếp tục đã kiểm tra ở mức thực hiện được. Nêu rõ thiếu gì, số mẫu đã xử lý và phần chưa chạy. Không tự thay mục tiêu bằng mô hình nhỏ hơn rồi báo đã train mô hình gốc.
5. Nạp adapter ứng viên vào môi trường thử, kiểm tra đầu ra thực qua API và chatbox, so với bản gốc trên tập giữ riêng. Nếu chuyển đổi hoặc lượng tử hóa, đo lại sau chuyển đổi. Chỉ đề xuất chọn mặc định khi tốt hơn về mục tiêu chính, không suy giảm nghiêm trọng ở tác vụ khác và có thể quay lại bản cũ.
6. Giao diện nghiên cứu có tab Dữ liệu, Lần chạy, Đánh giá và Phiên bản mô hình. Tách “Tạo dữ liệu”, “Kiểm tra”, “Bắt đầu train”, “Dừng”, “Tiếp tục”, “Dùng thử” và “Đặt làm mặc định”. Hiện rõ số mẫu, trạng thái, lỗi và điều kiện còn thiếu. Nút train phải gọi tiến trình thật, không chỉ chạy bộ đếm.

