# Hướng Dẫn Deploy Production (Đa Người Dùng)

Kiến trúc khuyến nghị cho môi trường công khai nhiều người dùng:
- **Frontend:** Vercel (`frontend/`, framework Next.js)
- **Backend API & Worker:** Render hoặc Railway (`backend/Dockerfile` non-root + `parser-worker/Dockerfile`)
- **Database:** Neon PostgreSQL (`sslmode=require`)

---

## 1. Cấu hình Database (Neon)
1. Tạo project PostgreSQL trên Neon, lấy chuỗi `DATABASE_URL` dạng `postgresql+psycopg://...`.
2. Backend tự động khởi tạo bảng và chạy bổ sung cột an toàn trong `lifespan()` khi khởi động.

## 2. Deploy Backend (Render / Railway)
1. Trỏ Root Directory tới `backend/`, chọn Runtime **Docker** (dùng `backend/Dockerfile` non-root + `HEALTHCHECK /health`).
2. Sao chép các biến từ `.env.production.example` vào Environment Variables:
   - `ENVIRONMENT=production`
   - `ALLOW_DEV_LOGIN=false`
   - `AUTH_SECRET=<chuỗi-ngẫu-nhiên-64-ký-tự>`
   - `CORS_ORIGINS=https://your-app.vercel.app`
   - `LLM_PROVIDER=openai_compatible` (hoặc `mock`), `LLM_API_KEY`, `LLM_BASE_URL`, `LLM_MODEL`
   - `RATE_LIMIT_CHAT_PER_DAY=100`, `RATE_LIMIT_REPOS_PER_DAY=20`

## 3. Deploy Frontend (Vercel)
1. Trỏ Root Directory tới `frontend/` (đã có `vercel.json`).
2. Đặt Environment Variable:
   - `NEXT_PUBLIC_API_BASE_URL=https://your-backend.onrender.com`
   - `NEXT_PUBLIC_API_URL=https://your-backend.onrender.com`
3. Tuyệt đối **không** thêm `LLM_API_KEY` vào Vercel.

## 4. Checklist OAuth & Bảo mật
- [ ] Cập nhật GitHub OAuth Callback URL: `https://your-app.vercel.app/api/auth/oauth/github/callback`
- [ ] Cập nhật Google OAuth Redirect URI: `https://your-app.vercel.app/api/auth/oauth/google/callback`
- [ ] Kiểm tra `ALLOW_DEV_LOGIN=false` và `ENVIRONMENT=production` (bật cookie `Secure` + `SameSite=Lax`).
- [ ] Kiểm tra `GET /health` trả về `{"status": "ok"}`.
