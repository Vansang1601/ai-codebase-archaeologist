# Hướng dẫn cấu hình Đăng nhập GitHub & Google (OAuth) cho Cả Nhóm

Tài liệu này giúp trưởng nhóm thiết lập OAuth chuẩn một lần duy nhất và giúp **mọi thành viên khi clone repo về máy đều đăng nhập được bằng GitHub và Google**.

> **Nguyên tắc bảo mật:** Tuyệt đối **không commit tệp `.env`** hay Client Secret lên GitHub (GitHub Push Protection sẽ chặn và lộ khóa bảo mật). Trưởng nhóm chia sẻ cặp `Client ID / Client Secret` cho thành viên qua kênh nội bộ (Zalo, Discord, 1Password...), hoặc mỗi thành viên có thể tự tạo ứng dụng OAuth riêng cho `localhost:3000`.

---

## 1. Cấu hình trên GitHub (GitHub OAuth App)

1. Mở [GitHub Developer Settings → OAuth Apps](https://github.com/settings/developers) → chọn **New OAuth App** (hoặc mở OAuth App có sẵn của nhóm).
2. Điền chính xác các trường:
   - **Application name:** `AI Codebase Archaeologist`
   - **Homepage URL:** `http://localhost:3000`
   - **Authorization callback URL:**
     ```text
     http://localhost:3000/api/auth/oauth/github/callback
     ```
3. Nhấn **Register application**, sao chép **Client ID** và tạo mới **Client Secret** (`Generate a new client secret`).
4. **Quyền cho thành viên:** GitHub OAuth App mặc định cho phép **mọi tài khoản GitHub** đăng nhập mà không cần duyệt danh sách thành viên.

---

## 2. Cấu hình trên Google Cloud Console (Google OAuth 2.0)

1. Mở [Google Cloud Console → APIs & Services → Credentials](https://console.cloud.google.com/apis/credentials).
2. Vào **OAuth consent screen** (hoặc **Google Auth Platform → Audience**):
   - Chọn **User Type: External**.
   - **QUAN TRỌNG ĐỂ THÀNH VIÊN ĐĂNG NHẬP ĐƯỢC:**
     - Nếu trạng thái đang là **Testing**: vào mục **Test users → + Add users** và thêm **đầy đủ email Gmail của tất cả thành viên trong nhóm** (nếu thiếu, thành viên sẽ gặp lỗi `403: access_denied`).
     - Hoặc nhấn **Publish App** (In production) để bất kỳ tài khoản Gmail nào cũng đăng nhập được (chỉ dùng scope cơ bản `openid email profile`, không cần quy trình duyệt phức tạp).
3. Vào **Credentials → + Create Credentials → OAuth client ID** → chọn **Web application**:
   - **Authorized JavaScript origins:**
     ```text
     http://localhost:3000
     ```
   - **Authorized redirect URIs:** *(phải khớp từng ký tự, không có dấu `/` thừa ở cuối)*
     ```text
     http://localhost:3000/api/auth/oauth/google/callback
     ```
4. Nhấn **Save**, sao chép **Client ID** (có đuôi `.apps.googleusercontent.com`) và **Client Secret**.

> **Lưu ý về lỗi `400: redirect_uri_mismatch` / GitHub `The redirect_uri is not associated with this application`:**
> Lỗi này xảy ra khi URL trên thanh địa chỉ trình duyệt khác với URL đã khai báo trong Google/GitHub.
> - Nếu chạy bản local RAM 8 GB tại **`http://127.0.0.1:3100`**: khai báo Homepage URL = `http://127.0.0.1:3100`, GitHub Authorization callback URL = `http://127.0.0.1:3100/api/auth/oauth/github/callback`, Google Authorized redirect URI = `http://127.0.0.1:3100/api/auth/oauth/google/callback`, và đặt `OAUTH_REGISTERED_ORIGINS=http://127.0.0.1:3100` (hoặc `PUBLIC_URL=http://127.0.0.1:3100`) trong `.env`.
> - Nếu chạy bản Docker tại **`http://localhost:3000`**, giữ nguyên `http://localhost:3000/api/auth/oauth/...`. (GitHub OAuth App chỉ cho phép **1** callback URL cho mỗi App ID.)

---

## 3. Thành viên cài đặt nhanh trên máy (1 lệnh)

Sau khi `git clone` về máy:

```powershell
# Cách 1: Chế độ hỏi đáp từng bước (ẩn mật khẩu khi nhập)
python scripts/configure_oauth.py

# Cách 2: Truyền trực tiếp qua tham số dòng lệnh
python scripts/configure_oauth.py `
  --github-id "YOUR_GITHUB_CLIENT_ID" `
  --github-secret "YOUR_GITHUB_CLIENT_SECRET" `
  --google-id "YOUR_GOOGLE_CLIENT_ID.apps.googleusercontent.com" `
  --google-secret "YOUR_GOOGLE_CLIENT_SECRET" `
  --public-url "http://localhost:3000"
```

Khởi động lại backend để nhận cấu hình mới:

```powershell
docker compose up -d --build
# Hoặc nếu đã build rồi:
docker compose up -d --force-recreate backend
```

---

## 4. Kiểm tra tự động tình trạng OAuth

Chạy lệnh bác sĩ hệ thống (không in lộ secret):

```powershell
python scripts/doctor.py
```

Hoặc kiểm tra nhanh trạng thái OAuth của backend đang chạy:

```powershell
python scripts/configure_oauth.py --check
```

Khi thấy cả `GitHub OAuth: OK`, `Google OAuth: OK` và `Live API: OK (github=True, google=True)`, mở `http://localhost:3000/login` và đăng nhập bằng **Tiếp tục với GitHub** hoặc **Tiếp tục với Google**.
