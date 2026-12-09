"use client";

import Link from "next/link";
import { useI18n } from "../../lib/i18n";
import Icon, { type IconName } from "../components/Icon";

export default function GuidePage() {
  const { locale } = useI18n();
  const vi = locale === "vi";

  const steps: Array<{ num: string; icon: IconName; title: string; body: string }> = vi
    ? [
        {
          num: "01",
          icon: "repository",
          title: "Đưa mã nguồn vào hệ thống (4 cách linh hoạt)",
          body: "Tại Trang chủ, bạn có thể dán đường dẫn GitHub, tải lên tệp .zip, chọn nguyên thư mục dự án trên máy tính (hệ thống tự lọc bỏ node_modules, .git, .env) hoặc dán trực tiếp một đoạn code để phân tích ngay.",
        },
        {
          num: "02",
          icon: "overview",
          title: "Đọc hiểu dự án trong 30 giây tại Tổng quan",
          body: "Hệ thống tự động tóm tắt dự án làm về gì bằng tiếng Việt, công nghệ đang dùng, bản đồ cấu trúc thư mục, điểm vào chính và gợi ý cách chạy — hoạt động chi tiết kể cả khi kho mã không hề có tệp README.",
        },
        {
          num: "03",
          icon: "layers",
          title: "Đi từ Chức năng đến đúng từng dòng mã nguồn",
          body: "Bấm vào cột Nguồn bằng chứng hoặc sơ đồ Luồng thực thi 3 bước (Điểm vào → Xử lý → Dữ liệu) để xem ngay mã nguồn có đánh số dòng và nhảy thẳng vào IDE 3 cột đọc, chỉnh sửa hoặc tải bản đã sửa dạng .zip.",
        },
        {
          num: "04",
          icon: "sparkles",
          title: "Giám định AI, Chấm điểm kiến trúc & Xuất báo cáo",
          body: "Dùng Hỏi đáp & Giám định AI ngay trong dự án để soi bảo mật và rủi ro sửa đổi, dùng Trung tâm Nghiên cứu AI để chấm điểm kiến trúc (0–100) / so sánh nhiều kho mã, và xuất báo cáo kỹ thuật .docx / PDF.",
        },
      ]
    : [
        {
          num: "01",
          icon: "repository",
          title: "Provide your source code (4 input modes)",
          body: "Paste a GitHub URL, upload a .zip archive, pick a local folder from your computer (auto-excluding node_modules, .git, .env), or paste a code snippet directly.",
        },
        {
          num: "02",
          icon: "overview",
          title: "Understand any codebase in 30 seconds",
          body: "Get a clear overview of project purpose, tech stack, folder roles, key modules, and setup hints — even when the repository has no README.",
        },
        {
          num: "03",
          icon: "layers",
          title: "Jump from Features straight to code lines",
          body: "Click any evidence source or 3-step execution flow node (Entry → Process → Data) to preview line-numbered code or edit in the 3-column IDE.",
        },
        {
          num: "04",
          icon: "sparkles",
          title: "Deep AI Audit, Architecture Score & Reports",
          body: "Ask evidence-cited AI questions inside a project, run deep 0–100 architecture scoring & cross-repo benchmarks in AI Research, and export .docx reports.",
        },
      ];

  const modules: Array<{ icon: IconName; title: string; where: string; body: string }> = vi
    ? [
        {
          icon: "overview",
          title: "Tổng quan dự án",
          where: "Trong từng dự án",
          body: "Cho biết ngay dự án làm gì, dùng công nghệ gì, cấu trúc thư mục nào đảm nhận vai trò gì, các chức năng chính phát hiện được và luồng thực thi 3 bước có dẫn chứng.",
        },
        {
          icon: "layers",
          title: "Chức năng & Dẫn chứng mã",
          where: "Trong từng dự án",
          body: "Ánh xạ từng nhóm chức năng nghiệp vụ, màn hình giao diện, API endpoint và module lõi sang đúng tệp & dòng mã — kèm trình xem mã đánh số dòng trực tiếp ở cột phải.",
        },
        {
          icon: "code",
          title: "Mã nguồn, Đồ thị & Lịch sử",
          where: "Trong từng dự án",
          body: "Không gian IDE 3 cột (Cây thư mục | Đọc & sửa mã | Lịch sử Commit), kết hợp Đồ thị phụ thuộc giữa các tệp, Thống kê đóng góp tác giả và xuất tệp .zip sau chỉnh sửa.",
        },
        {
          icon: "inspect",
          title: "Hỏi đáp & Giám định AI",
          where: "Trong từng dự án",
          body: "Đặt câu hỏi chuyên sâu trên đúng 1 dự án đang mở (Giải phẫu kiến trúc, Giám định an ninh, Phạm vi ảnh hưởng Blast Radius, Nợ kỹ thuật) và kiểm chứng từng dẫn chứng [E1], [E2].",
        },
        {
          icon: "audit",
          title: "Trung tâm Nghiên cứu AI",
          where: "Trên thanh menu chính",
          body: "Công cụ nghiên cứu cấp hệ thống: (1) Chấm điểm Sức khỏe Kiến trúc 0–100, phát hiện vòng lặp phụ thuộc, tệp phình to (God Files), điểm nóng rủi ro & Bus Factor; (2) So sánh định lượng nhiều dự án; (3) Tạo bộ dữ liệu huấn luyện QLoRA.",
        },
        {
          icon: "folder",
          title: "Thư viện kho mã",
          where: "Trên thanh menu chính",
          body: "Quản lý tập trung tất cả dự án bạn đã phân tích (từ GitHub, .zip, thư mục máy hay đoạn mã), lọc theo ngôn ngữ, gắn nhãn, theo dõi hàng đợi và khôi phục từ Thùng rác.",
        },
      ]
    : [
        {
          icon: "overview",
          title: "Project Overview",
          where: "Inside a project",
          body: "Summarizes project purpose, stack, folder roles (even without README), discovered features, and clickable 3-step execution flows.",
        },
        {
          icon: "layers",
          title: "Features & Code Evidence",
          where: "Inside a project",
          body: "Maps business features, UI pages, API routes, and core modules directly to source files with a live line-numbered code preview pane.",
        },
        {
          icon: "code",
          title: "Code, Dependency Graph & History",
          where: "Inside a project",
          body: "3-column IDE (File Tree | Code Reader/Editor | Commit History) plus Dependency Graph, Contributor stats, and edited .zip export.",
        },
        {
          icon: "inspect",
          title: "AI Q&A & Code Inspector",
          where: "Inside a project",
          body: "Ask deep questions on the active repository (architecture, security, blast radius, tech debt) with clickable [E1]/[E2] line citations.",
        },
        {
          icon: "audit",
          title: "AI Research Center",
          where: "Top navigation bar",
          body: "System-level engineering research: (1) 0–100 Architecture Health Audit (hotspots, import cycles, god files, bus factor); (2) Cross-repo benchmarking; (3) QLoRA JSONL dataset workbench.",
        },
        {
          icon: "folder",
          title: "Repository Library",
          where: "Top navigation bar",
          body: "Manage all indexed projects (GitHub, .zip, local folder, pasted snippets), filter by language/tags, and recover deleted items from Trash.",
        },
      ];

  const faqs: Array<[string, string]> = vi
    ? [
        [
          "Hệ thống có chạy mã nguồn dự án của tôi không? Có an toàn không?",
          "Không. Toàn bộ kho mã được phân tích tĩnh hoàn toàn (đọc cú pháp AST, bóc tách biểu tượng, dựng đồ thị import). Hệ thống không bao giờ thực thi code và tự động loại bỏ các tệp nhạy cảm như .env, *.pem, *.key, credentials.json.",
        ],
        [
          "Nếu dự án không có tệp README.md thì hệ thống đọc bằng cách nào?",
          "Khi thiếu README, hệ thống tự động đọc tệp cấu hình (package.json, pyproject.toml, Dockerfile, docker-compose), ánh xạ vai trò từng thư mục, tìm các điểm vào (main.py, page.tsx, app.py), các hàm/lớp trọng tâm và màn hình/API để tổng hợp bức tranh hoàn chỉnh bằng tiếng Việt.",
        ],
        [
          "Mục 'Nghiên cứu AI' trên thanh menu khác gì với 'Hỏi đáp & Giám định AI' bên trong dự án?",
          "'Hỏi đáp & Giám định AI' trong dự án dùng để hỏi đáp nhanh và kiểm tra sâu trên đúng 1 dự án bạn đang xem. Còn 'Nghiên cứu AI' trên thanh menu là trung tâm đánh giá định lượng toàn diện: chấm điểm sức khỏe kiến trúc 0–100, tìm vòng lặp phụ thuộc & điểm nóng rủi ro, so sánh nhiều dự án cạnh nhau và chuẩn bị dữ liệu tinh chỉnh LLM (QLoRA).",
        ],
        [
          "Làm sao để kiểm chứng kết luận của AI không bị sai lệch?",
          "Mọi chức năng, điểm nóng rủi ro và câu trả lời AI đều gắn đường dẫn tệp và số dòng cụ thể. Bạn chỉ cần bấm trực tiếp vào tên tệp hoặc nút 'Xem mã ↗' để đối chiếu ngay mã nguồn thật trong IDE.",
        ],
      ]
    : [
        [
          "Does Archaeologist execute my code?",
          "Never. All analysis is purely static (AST parsing, import graph resolution, and text indexing), and sensitive files (.env, *.pem, *.key, credentials.json) are excluded automatically.",
        ],
        [
          "What happens if a project has no README.md?",
          "The engine automatically analyzes manifests (package.json, pyproject.toml, Dockerfile), folder roles, entrypoints, top symbol modules, UI screens, and API endpoints to build a complete project profile.",
        ],
        [
          "How is top-bar 'AI Research' different from 'AI Q&A & Inspector' inside a project?",
          "Project-level 'AI Q&A & Inspector' answers targeted questions about the single repo you are viewing. Top-bar 'AI Research' provides deep 0–100 architecture health scoring, cross-repo comparison benchmarks, and QLoRA fine-tuning dataset preparation.",
        ],
        [
          "How can I verify every finding?",
          "Every feature, hotspot, and AI answer links straight to its source file and line range — click any citation to inspect the exact code in the IDE.",
        ],
      ];

  return (
    <article className="wrap resource-page guide-page" style={{ display: "grid", gap: 34 }}>
      {/* Clean Hero Header — No clutter search or redundant pills */}
      <header className="resource-head" style={{ marginBottom: 0 }}>
        <h1>{vi ? "Hướng dẫn sử dụng Codebase Archaeologist" : "How to Use Codebase Archaeologist"}</h1>
        <p>
          {vi
            ? "Chỉ cần 4 bước đơn giản để biến bất kỳ kho mã nguồn nào thành bản đồ kiến trúc, danh sách chức năng có bằng chứng dòng code và báo cáo kiểm toán AI rõ ràng."
            : "Four straightforward steps to turn any unfamiliar codebase into a visual architecture map, evidence-backed feature catalog, and deep AI audit."}
        </p>
        <div style={{ display: "flex", flexWrap: "wrap", gap: 12, marginTop: 22 }}>
          <Link href="/#analyze" className="jewel-cta-btn jewel-scan-cta" style={{ padding: "11px 22px", fontSize: 15.5 }}>
            <span>{vi ? "Bắt đầu quét dự án ngay" : "Analyze a project now"}</span>
            <Icon name="arrow" size={16} />
          </Link>
          <Link href="/library" className="jewel-ghost-btn" style={{ padding: "11px 20px", fontSize: 15 }}>
            <Icon name="folder" size={16} />
            <span>{vi ? "Mở Thư viện dự án" : "Open Library"}</span>
          </Link>
        </div>
      </header>

      {/* Section 1: 4 Clear Visual Steps */}
      <section aria-labelledby="guide-steps-heading">
        <h2 id="guide-steps-heading" style={{ marginBottom: 18 }}>
          {vi ? "4 bước đọc hiểu dự án chỉ trong vài phút" : "4 steps to master a codebase"}
        </h2>
        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(270px, 1fr))", gap: 18 }}>
          {steps.map((s) => (
            <article key={s.num} className="workflow-card" style={{ minHeight: "auto" }}>
              <div className="workflow-card-top">
                <span className="workflow-num">{s.num}</span>
                <span className="workflow-icon">
                  <Icon name={s.icon} size={20} />
                </span>
              </div>
              <h3>{s.title}</h3>
              <p>{s.body}</p>
            </article>
          ))}
        </div>
      </section>

      {/* Section 2: Clear Explanation of Every Platform Area */}
      <section aria-labelledby="guide-modules-heading">
        <h2 id="guide-modules-heading" style={{ marginBottom: 6 }}>
          {vi ? "Công dụng của từng khu vực trong hệ thống" : "What each area does"}
        </h2>
        <p className="muted" style={{ margin: "0 0 20px", fontSize: 16 }}>
          {vi
            ? "Mỗi màn hình phục vụ một mục tiêu rõ ràng, giúp bạn không bị lẫn giữa tra cứu 1 dự án và nghiên cứu chuyên sâu."
            : "Each workspace screen serves a distinct engineering purpose."}
        </p>
        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(320px, 1fr))", gap: 18 }}>
          {modules.map((m) => (
            <article key={m.title} className="info-card" style={{ display: "grid", gap: 10, alignContent: "start" }}>
              <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 10 }}>
                <span className="workflow-icon">
                  <Icon name={m.icon} size={20} />
                </span>
                <span className="jewel-tech-pill">{m.where}</span>
              </div>
              <h3 style={{ margin: "4px 0 0" }}>{m.title}</h3>
              <p style={{ margin: 0 }}>{m.body}</p>
            </article>
          ))}
        </div>
      </section>

      {/* Section 3: Concise FAQ */}
      <section aria-labelledby="guide-faq-heading">
        <h2 id="guide-faq-heading" style={{ marginBottom: 18 }}>
          {vi ? "Câu hỏi thường gặp" : "Frequently Asked Questions"}
        </h2>
        <div className="faq" style={{ display: "grid", gap: 12 }}>
          {faqs.map(([question, answer], idx) => (
            <details
              key={question}
              open={idx === 0}
              className="jewel-card"
              style={{ padding: "18px 24px" }}
            >
              <summary style={{ cursor: "pointer", fontSize: 17, fontWeight: 700, color: "var(--text)" }}>
                {question}
              </summary>
              <p style={{ margin: "12px 0 0", fontSize: 15.5, lineHeight: 1.7, color: "var(--muted)" }}>
                {answer}
              </p>
            </details>
          ))}
        </div>
      </section>
    </article>
  );
}
