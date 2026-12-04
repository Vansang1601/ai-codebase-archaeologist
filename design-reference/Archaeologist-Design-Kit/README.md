# Bộ thiết kế Archaeologist — Sage & Glass Pyramid

1. Giải nén vào thư mục `design-reference/` của repository đang làm trong Antigravity (không ghi đè file ứng dụng).
2. Mở `preview/01-design-reference.png` để xem ảnh gốc đã duyệt. `preview/demo.html` mở trực tiếp bằng Chrome, không cần server. Demo không gửi URL hoặc ZIP và không phân tích thật.
3. Gửi Antigravity yêu cầu đọc `PROMPT-ANTIGRAVITY.md` và các file trong bộ này, triển khai trên code hiện tại.
4. CSS và TSX là mã tham khảo để tích hợp. Component cần React và Three.js, chưa được build với repository thật. Không coi đây là patch đã test. Kiểu chữ Inter và mã màu được chọn để tái tạo ảnh gần đúng, không phải font/CSS trích xuất từ ảnh.

## Ví dụ tích hợp vào client component hiện hữu

```tsx
import PyramidArchitecture from './PyramidArchitecture';
import './archaeologist-theme.css'; // Nếu app có quy định global CSS, import tại layout thay thế.

// Ánh xạ từ trạng thái thật của app, không tạo luồng API thứ hai:
// <PyramidArchitecture phase={phase} locale={locale} />
```

Giữ toàn bộ form và handler hiện có. Dùng các class `arc-hero`, `arc-hero-inner`, `arc-hero-copy`, `arc-title`, `arc-description`, `arc-source-form`, `arc-button` vào đúng thành phần. Không sử dụng mock URL/job trong production.

Tham khảo vật liệu: https://threejs.org/docs/pages/MeshPhysicalMaterial.html
