# DESIGN TOKENS — AI Codebase Archaeologist

Tài liệu trích xuất chuẩn thiết kế hiện tại từ `frontend/app/globals.css`, `frontend/app/motion.css`, `frontend/app/excavation.css`, `frontend/app/polish.css` và `frontend/app/components/chat/theme.css`.

---

## 1. Bảng màu (Color Palette)

### Chế độ Sáng (`:root` - Light)
| Token | Giá trị | Vai trò |
| :--- | :--- | :--- |
| `--bg` | `#fafbf9` | Nền trang chính |
| `--surface` | `#ffffff` | Nền card / panel |
| `--well` | `#f0f4f1` | Nền vùng phụ / input / tag |
| `--text` | `#0a2018` | Chữ chính (độ tương phản cao) |
| `--muted` | `#3d6354` | Chữ phụ / chú thích |
| `--line` | `#c4dcd0` | Viền mảnh card |
| `--rule` | `#84b39c` | Viền input / focus |
| `--brand` | `#057a55` | Xanh lá công nghệ chủ đạo |
| `--brand-light` | `#34d399` | Xanh ngọc nhấn |
| `--glow` | `#10b981` | Ánh sáng nhấn |
| `--error` / `--error-bg` | `#9b2335` / `#fff1f3` | Trạng thái lỗi |
| `--warning` / `--warning-bg` | `#7a4e08` / `#fff8e1` | Cảnh báo |

### Chế độ Tối (`:root.dark` - Dark)
| Token | Giá trị | Vai trò |
| :--- | :--- | :--- |
| `--bg` | `#080a09` | Nền trang chính |
| `--surface` | `#102319` | Nền card / panel |
| `--well` | `#193326` | Nền vùng phụ |
| `--text` | `#edf6ef` | Chữ chính |
| `--muted` | `#afc7b7` | Chữ phụ |
| `--line` | `#2b4c38` | Viền mảnh card |
| `--brand` | `#457b57` | Xanh lá nền tối |
| `--brand-light` | `#89c19f` | Xanh ngọc sáng |

---

## 2. Typography & Font
- **Font chính:** `Geist` (`/fonts/geist-vietnamese-wght-normal.woff2`, hỗ trợ đầy đủ dấu tiếng Việt), fallback `"Segoe UI", system-ui, sans-serif`.
- **Font code:** `"SFMono-Regular", Consolas, "Liberation Mono", monospace`.
- **Cỡ chữ chuẩn:** `body` `15.5px–16px`, `line-height: 1.6`; `h1` `clamp(54px, 5.8vw, 84px)` (trang chủ) / chuẩn `40px`; `h2` `clamp(24px, 2.4vw, 34px)`; `h3` `19px–20px`; `small` `13px–14px`.

---

## 3. Bo góc, Đổ bóng & Kiểu Chatbox
- **Bo góc:** `--radius: 15px` (card/panel), `99px` (pill button/nav), `6px` (input/button nhỏ), `--chat-radius: 22px` (chatbox).
- **Phong cách Chatbox:**
  - Nút nổi góc dưới phải dùng icon GIF động `/doi-mat-icon.gif` (tĩnh `/doi-mat-icon-still.png` khi `prefers-reduced-motion: reduce`), nhãn **Hỏi AI**.
  - Cửa sổ Chatbox nền glassmorphism (`backdrop-filter: blur(22px)`), viền phát sáng neon tím–xanh–hồng (`#8b5cf6` → `#06b6d4` → `#ec4899`), hỗ trợ 2 chế độ: widget nổi & toàn màn hình split-view.

---

## 4. Hiệu ứng & Animation
- **Chuyển đổi Sáng/Tối (`motion.css` + `lib/theme.ts`):** View Transition 5 dải chéo (`theme-peel`, `820ms cubic-bezier(.35,0,.25,1)`), fallback `.theme-shutters`.
- **Hover & Tương tác:** `0.15s–0.25s` chuyển màu/viền/nâng nhẹ; thẻ tổng quan có `tilt-3d-card` nhẹ khi rê chuột.
- **Khả năng tiếp cận:** Mọi hiệu ứng chuyển động đều có `@media (prefers-reduced-motion: reduce)` tắt animation.
