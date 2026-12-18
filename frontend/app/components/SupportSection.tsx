"use client";

import Link from "next/link";
import { useI18n } from "../../lib/i18n";

const help = {
  vi: [
    ["Tôi cần chuẩn bị mã nguồn thế nào?", "Dán liên kết GitHub vào ô đầu trang. Để gửi tệp ZIP, RAR hoặc dán một đoạn mã, hãy đăng nhập trước. Khi nén dự án, bạn có thể bỏ thư mục chứa thư viện và các tệp đã biên dịch. Đừng gửi khóa truy cập hoặc mật khẩu."],
    ["Vì sao phân tích chưa xong?", "Kiểm tra quyền truy cập kho mã và tên nhánh. Nếu tác vụ đã báo lỗi, mở dự án để xem lý do rồi thử đồng bộ lại."],
    ["Tôi tìm lại dự án ở đâu?", "Mở Thư viện bằng tài khoản đã dùng khi phân tích. Dự án gửi ở chế độ khách có thể không được lưu vào tài khoản."],
    ["Làm sao để Archie trả lời sát đoạn mã hơn?", "Mở tệp, bôi đen đoạn mã và hỏi về tên hàm hoặc biến cụ thể. Nếu Archie báo chưa kết nối, hãy kiểm tra máy chủ của ứng dụng và dịch vụ mô hình."],
  ],
  en: [
    ["How do I import code?", "Paste a GitHub link above. To upload a ZIP or RAR file or paste a snippet, sign in first. Exclude dependencies, build files, keys and passwords."],
    ["Why is analysis taking so long?", "Check the repository permissions and branch name. If analysis failed, open the project to see why and try syncing again."],
    ["Where are my projects?", "Open the library with the same account. Projects submitted as a guest may not appear there."],
    ["How can I get a more precise answer?", "Select a few lines and ask about a specific function or variable. If Archie is unavailable, check the application server and the model service."],
  ],
};

export default function SupportSection({ email, phone, github }: { email?: string; phone?: string; github?: string }) {
  const { locale } = useI18n();
  const vi = locale === "vi";
  const issues = github?.startsWith("https://github.com/") ? github.replace(/\/+$/, "") + "/issues/new" : "";
  return (
    <section className="studio-help" id="support" aria-labelledby="support-heading">
      <div>
        <h2 id="support-heading">{vi ? "Câu hỏi thường gặp" : "Common questions"}</h2>
        <Link href="/guide">{vi ? "Xem hướng dẫn" : "Read the guide"} →</Link>
        {email && <a href={"mailto:" + email}>{email}</a>}
        {phone && <a href={"tel:" + phone}>{phone}</a>}
        {issues && <a href={issues} target="_blank" rel="noopener noreferrer">{vi ? "Báo lỗi trên GitHub" : "Report an issue"}</a>}
      </div>
      <div id="support-help">
        {help[locale].map(([question, answer]) => (
          <details key={question}>
            <summary>{question}</summary>
            <p>{answer}</p>
          </details>
        ))}
      </div>
    </section>
  );
}
