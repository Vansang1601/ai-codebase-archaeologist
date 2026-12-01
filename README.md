# AI Codebase Archaeologist

Ứng dụng web phân tích mã nguồn dựa trên bằng chứng (**Evidence-first**), giúp lập trình viên nhanh chóng nắm bắt một kho mã Git chưa từng tiếp xúc hoặc dự án kế thừa từ người đi trước.
Hệ thống hỗ trợ phân tích kho GitHub công khai hoặc tệp nén `.zip`, lưu snapshot bất biến theo commit SHA, trích xuất ký hiệu mã/quan hệ phụ thuộc, lập chỉ mục theo ngữ cảnh, hỏi đáp AI có trích dẫn dòng mã, theo dõi lịch sử Git/tác giả, tính toán phạm vi ảnh hưởng khi sửa code, phát hiện nợ kỹ thuật, chỉnh sửa thử mã nguồn và xuất báo cáo `.docx` / `.zip`.

## Nguyên lý cốt lõi

- **Khép kín theo bằng chứng (Fail closed on evidence).** Không tìm thấy bằng chứng khớp => `grounded=false`.
- **Snapshot bất biến.** Mọi bản ghi tệp, đoạn mã (chunk) và bằng chứng đều gắn chặt với một `commit SHA`.
- **Không thực thi mã nguồn được phân tích.** Worker chỉ đọc mã nguồn tĩnh và siêu dữ liệu Git trong vùng cô lập.
- **Tập trung kho GitHub công khai & tệp `.zip` ở bản MVP.** Hỗ trợ kho riêng tư qua GitHub App được định hướng ở các mốc mở rộng kèm cách ly quyền truy cập.
- **Kiến trúc tinh gọn.** PostgreSQL kiêm hàng đợi tác vụ (job queue) cho MVP; có thể bổ sung Redis khi lưu lượng tăng cao.
- **Truy xuất lai (Hybrid retrieval).** Kết hợp điểm từ khóa (lexical) + vector băm tất định; LLM là tùy chọn và chỉ tổng hợp dựa trên bằng chứng đã truy xuất.

## Kiến trúc hệ thống

```text
Trình duyệt (Next.js)
      |
      v
FastAPI backend -----------------------> PostgreSQL
      |                                      ^
      | tạo tác vụ phân tích                 |
      v                                      |
Hàng đợi PostgreSQL  ---> parser-worker -----+
                              |
                              +-> git clone an toàn / giải nén .zip
                              +-> quét & lọc tệp
                              +-> phân tích AST / ký hiệu mã
                              +-> dựng đồ thị phụ thuộc
                              +-> chia chunk + vector tất định
                              +-> ánh xạ lịch sử Git & Pull Request
                              +-> phát hiện nợ kỹ thuật
```

## Khởi chạy nhanh với Docker

Với lần cài đặt đầu tiên, hãy sao chép `.env.example` thành `.env` và đặt giá trị `AUTH_SECRET` để API có thể cấp phiên đăng nhập. Có thể tạo chuỗi ngẫu nhiên bằng lệnh:
`python -c "import secrets; print(secrets.token_urlsafe(48))"`
Khi cập nhật dự án đang chạy, hãy giữ nguyên tệp `.env` hiện tại.

### Triển khai tự động 1-Click
- **Linux / macOS / VPS:** `./deploy.sh` (hoặc `./deploy.sh --prod` cho môi trường production có Caddy HTTPS)
- **Windows PowerShell:** `.\deploy.ps1` (hoặc `.\deploy.ps1 -Prod`)

Hoặc chạy thủ công bằng Docker Compose:
```bash
docker compose up -d --build
```

Xem hướng dẫn triển khai production chi tiết từng bước (SSL, tên miền, OAuth redirect URLs, sao lưu dữ liệu) tại [DEPLOYMENT.md](DEPLOYMENT.md).

Trang chủ mở ra biểu mẫu phân tích kho mã (nhập URL GitHub hoặc tải lên `.zip` và tùy chọn nhánh). Mục **Giới thiệu** (`/#about`) phía dưới giải thích các tính năng chính, trang `/guide` cung cấp sổ tay hướng dẫn chi tiết và FAQ, còn `/library` (sau khi đăng nhập) liệt kê các kho mã trong workspace của bạn.

Thiết lập `SUPPORT_EMAIL`, `SUPPORT_PHONE` và `SUPPORT_GITHUB` (URL kho mã dùng cho liên kết báo lỗi) trong tệp `.env` ở thư mục gốc để hiển thị thông tin liên hệ tại khu vực **Hỗ trợ** (`/#support`) và ở **Footer** (các đường dẫn mạng xã hội `SOCIAL_FACEBOOK`, `SOCIAL_LINKEDIN`, `SOCIAL_YOUTUBE`, `SOCIAL_X` cũng có thể cấu hình tùy chọn tại đây). Áp dụng thay đổi biến môi trường bằng lệnh `docker compose up -d frontend`.

Sau khi khởi chạy, truy cập:

- **Giao diện Web:** http://localhost:3000
- **Tài liệu API (Swagger):** http://localhost:8000/docs
- **Kiểm tra sức khỏe API:** http://localhost:8000/health

Dán một đường dẫn GitHub công khai như `https://github.com/pallets/flask` (hoặc tải tệp `.zip`) rồi nhấn **Phân tích**.

## Phát triển cục bộ (không qua Docker)

### Backend

```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

### Worker

```bash
cd parser-worker
python -m venv .venv
# kích hoạt môi trường ảo .venv
pip install -r requirements.txt
python -m worker.main
```

### Frontend

```bash
cd frontend
npm install
npm run dev
```

## Những tính năng đã triển khai

- Kiểm tra tính hợp lệ và chuẩn hóa đường dẫn kho GitHub (chỉ cho phép HTTPS), kèm nhập dự án qua tệp `.zip`.
- Hàng đợi tác vụ phân tích bất đồng bộ lưu trên PostgreSQL, tự động dò nhánh khả dụng khi nhánh mặc định trống.
- Lệnh `git clone` an toàn không nội suy shell, có giới hạn thời gian, dung lượng và số lượng tệp.
- Bộ lọc tệp thông minh (loại bỏ tệp nhị phân, thư mục build, vendor, tệp chứa bí mật `.env`/`*.key`/`*.pem`, tệp quá lớn và symlink).
- Phân tích cú pháp AST đầy đủ cho Python và trích xuất ký hiệu/import cơ bản cho JS/TS/Go/Java/Rust.
- Quản lý phiên bản theo commit cho tệp, ký hiệu mã, phụ thuộc, chunk và bằng chứng.
- Vector băm tất định (deterministic hashed vectors) phục vụ truy xuất ngữ nghĩa offline.
- Truy xuất lai kết hợp điểm từ khóa + vector.
- Tổng hợp kiến trúc & hỏi đáp AI qua endpoint tương thích OpenAI (có thể cấu hình trực tiếp LLM API trên Chatbox hoặc `.env`).
- Trình duyệt mã nguồn theo cây thư mục kèm liên kết trích dẫn chính xác từng dòng trên GitHub.
- Dòng thời gian commit theo ngày và thống kê đóng góp theo từng tác giả.
- API đồ thị phụ thuộc trực quan và phân tích phạm vi ảnh hưởng ngược (bounded reverse-dependency impact).
- Phát hiện nợ kỹ thuật: tệp/hàm quá lớn, phụ thuộc chồng chéo cao (high coupling) và vòng phụ thuộc (cycles).
- Xưởng sửa mã nguồn (tạo diff xem trước, hỗ trợ AI gợi ý sửa, tải bản vá hoặc gói `.zip` / báo cáo `.docx`).
- Bộ benchmark mẫu và script đánh giá nhanh chất lượng truy xuất.

## Phạm vi dự kiến mở rộng (chưa tuyên bố hoàn thiện ở MVP)

- Luồng OAuth / GitHub App đầy đủ cho kho mã riêng tư (private repository).
- Đồ thị lời gọi hàm ngữ nghĩa (semantic call graph) đầy đủ cho tất cả ngôn ngữ lập trình.
- Thực thi build/test mã nguồn chưa tin cậy trong sandbox riêng biệt.
- Phân quyền đa người thuê (multi-tenant authorization) quy mô production lớn.
- Chỉ mục vector pgvector ANN tối ưu cho các kho mã cực lớn.
- Đảm bảo giải thích *nguyên nhân* thay đổi khi lịch sử Git/PR gốc không chứa lý do.

Đây là các cột mốc mở rộng tiếp theo trong lộ trình phát triển, không phải hạn chế ẩn.

## Nhánh làm việc của nhóm

- `feat/frontend-product-ui`
- `feat/backend-repo-api`
- `feat/parser-rag-graph`

Xem [docs/TEAM_WORKFLOW.md](docs/TEAM_WORKFLOW.md) để biết thứ tự merge và tiêu chuẩn hoàn thành (Definition of Done).
