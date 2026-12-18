"use client";

import Link from "next/link";
import { useI18n } from "../../lib/i18n";
import Icon, { type IconName } from "../components/Icon";

type InputMethod = {
  icon: IconName;
  badge: string;
  title: string;
  body: string;
  tip: string;
};

type StepItem = {
  num: string;
  icon: IconName;
  title: string;
  where: string;
  body: string;
  result: string;
};

type ToolItem = {
  icon: IconName;
  title: string;
  location: string;
  purpose: string;
};

export default function GuidePage() {
  const { locale } = useI18n();
  const vi = locale === "vi";

  const inputs: InputMethod[] = vi
    ? [
        {
          icon: "github",
          badge: "Khuyên dùng cho repo Git",
          title: "Liên kết GitHub (URL + Nhánh)",
          body: "Dán đường dẫn kho mã công khai và tùy chọn tên nhánh (mặc định là nhánh chính). Hệ thống tự clone, đọc lịch sử commit và quét toàn bộ mã nguồn.",
          tip: "Có đầy đủ lịch sử Git, danh sách commit theo tệp và nhận diện tác giả.",
        },
        {
          icon: "folder",
          badge: "Tối đa 1 GB · Tự lọc rác",
          title: "Tải tệp nén .ZIP / .RAR hoặc thư mục dự án",
          body: "Hỗ trợ tải dự án cục bộ dung lượng lớn (tới 1 GB). Hệ thống tự chia nhỏ gói tải lên và loại bỏ trước node_modules, .git, vendor, ảnh/video nặng trước khi phân tích.",
          tip: "Đăng nhập để tải tệp; giữ nguyên toàn bộ mã nguồn thật (Java, PHP, Python, JS/TS, C#, SQL…).",
        },
        {
          icon: "code",
          badge: "Nhanh trong vài giây",
          title: "Dán trực tiếp một đoạn mã nguồn",
          body: "Phù hợp khi bạn chỉ có 1 tệp hoặc 1 hàm ngắn cần giải thích luồng xử lý, kiểm tra rủi ro hoặc hỏi trợ lý AI Archie ngay lập tức.",
          tip: "Chọn đúng ngôn ngữ hoặc tên tệp để hệ thống nhận diện cú pháp chính xác.",
        },
      ]
    : [
        {
          icon: "github",
          badge: "Best for Git repos",
          title: "GitHub URL + Branch",
          body: "Paste any public repository URL and optionally pick a branch. Archaeologist clones it, indexes full source files, and reads commit history.",
          tip: "Unlocks Git commit history per file and contributor timeline.",
        },
        {
          icon: "folder",
          badge: "Up to 1 GB · Smart filter",
          title: "Upload .ZIP / .RAR archive",
          body: "Upload local projects up to 1 GB via chunked streaming. Build folders and media (node_modules, .git, vendor, videos) are filtered before indexing.",
          tip: "Sign in to upload archives; keeps real backend, frontend, and SQL code intact.",
        },
        {
          icon: "code",
          badge: "Instant check",
          title: "Paste a code snippet",
          body: "Paste a single file or function to inspect logic, trace calls, or ask Archie right away without creating a full archive.",
          tip: "Include a filename or extension for accurate syntax analysis.",
        },
      ];

  const steps: StepItem[] = vi
    ? [
        {
          num: "01",
          icon: "repository",
          title: "Nạp mã nguồn và chờ lập chỉ mục",
          where: "Trang chủ (/#analyze)",
          body: "Chọn 1 trong 3 nguồn đầu vào (GitHub, tệp ZIP/RAR tới 1 GB hoặc dán mã), sau đó bấm Phân tích. Hệ thống tự bóc tách tệp, hàm, lớp, tuyến API, truy vấn SQL và bảng dữ liệu.",
          result: "Mở thẳng vào không gian làm việc của dự án ngay khi quét xong.",
        },
        {
          num: "02",
          icon: "overview",
          title: "Đọc rõ dự án làm gì trong 30 giây",
          where: "Tổng quan & Phân tích chức năng",
          body: "Xem tên hệ thống, lĩnh vực ứng dụng (bán hàng, học ngoại ngữ, quản trị…), công nghệ sử dụng và danh sách chức năng thực tế kèm thao tác con. Bấm mở rộng từng chức năng hoặc Mở rộng tất cả để đối chiếu mã nguồn.",
          result: "Hiểu rõ nghiệp vụ thật kể cả khi dự án hoàn toàn không có tệp README.",
        },
        {
          num: "03",
          icon: "inspect",
          title: "Kiểm tra tác động, dữ liệu và chất lượng mã",
          where: "Phân tích tác động · ERD · Chất lượng mã · Mã nguồn",
          body: "Trước khi chỉnh sửa, vào Phân tích tác động để xem tệp nào đang gọi tới tệp bạn định sửa, hàm/lớp nào bị chạm tới và bảng SQL liên quan. Xem sơ đồ bảng ở ERD, kiểm tra lỗi tiềm ẩn & đối chiếu Docs vs Code ở Chất lượng mã.",
          result: "Tránh sửa nhầm gây hỏng tính năng khác và có ngay checklist cần kiểm thử.",
        },
        {
          num: "04",
          icon: "file",
          title: "Ghi chú dẫn chứng, hỏi AI Archie & Xuất báo cáo",
          where: "Ghi chú · AI Archie · Xuất báo cáo",
          body: "Lưu các đoạn mã quan trọng vào Ghi chú, mở trợ lý AI Archie (nút tròn góc phải dưới hoặc nút Hỏi AI Archie) để hỏi sâu theo dẫn chứng [E1], [E2], rồi bấm Xuất báo cáo để tải cùng lúc cả 3 định dạng PDF, DOCX và Markdown.",
          result: "Sẵn sàng thuyết trình, nộp báo cáo đồ án hoặc bàn giao lại cho đồng đội.",
        },
      ]
    : [
        {
          num: "01",
          icon: "repository",
          title: "Import source code & index",
          where: "Home (/#analyze)",
          body: "Pick GitHub URL, ZIP/RAR upload (up to 1 GB), or a code snippet and start analysis. The static engine extracts files, functions, classes, routes, and database tables.",
          result: "Opens the project workspace automatically once indexing completes.",
        },
        {
          num: "02",
          icon: "overview",
          title: "Understand the project in 30 seconds",
          where: "Overview & Features",
          body: "Review the application domain, concrete feature list with sub-actions, user/admin roles, and tech stack. Expand one or all features simultaneously to see exact source files.",
          result: "Clear functional breakdown even when the repository has no README.",
        },
        {
          num: "03",
          icon: "inspect",
          title: "Inspect change impact, database & quality",
          where: "If I Edit · ERD · Code Quality · Source",
          body: "Before touching code, check If I Edit for risk score, affected functions/classes, downstream callers, shared SQL tables, and a test checklist. Inspect schema relations in ERD and Docs Drift in Code Quality.",
          result: "Prevent regressions and verify documentation against actual source code.",
        },
        {
          num: "04",
          icon: "file",
          title: "Save notes, ask Archie & export reports",
          where: "Code Notes · Archie AI · Export Report",
          body: "Bookmark exact line ranges in Code Notes, chat with Archie (floating button or Ask Archie button) with clickable [E1]/[E2] citations, and export PDF, DOCX, and Markdown together in one click.",
          result: "Ready for project defense, technical reports, or team handoff.",
        },
      ];

  const tools: ToolItem[] = [
    ["overview","Tổng quan","Overview","Xem mục đích, phiên bản và các thống kê. Nhấn vào đường dẫn để kiểm tra nguồn của từng nhận định.","Review the purpose, revision, statistics and their source references."],
    ["layers","Phân tích chức năng","Features","Tìm theo tên hoặc route. Mở Chi tiết để đối chiếu đầu vào, xử lý và dữ liệu.","Search by name or route, then inspect inputs, handlers and queries."],
    ["graph","Kiến trúc hệ thống","Architecture","Mở từng loại quan hệ để lần theo lời gọi giữa các thành phần.","Expand each relation type to inspect calls between components."],
    ["code","Trình đọc mã nguồn","Source reader","Bôi đen mã và chọn Hỏi Archie. Nhập câu hỏi rồi nhấn Enter để gửi, Shift+Enter để xuống dòng.","Select code, choose Ask Archie and write your question. Enter sends it. Shift+Enter adds a line."],
    ["graph","Sơ đồ phụ thuộc","Dependencies","Tìm tệp, chọn loại liên kết và mở tệp từ nút đang chọn.","Locate files, filter edges and open the selected source."],
    ["layers","Cơ sở dữ liệu (ERD)","Database (ERD)","Lọc theo bảng hoặc cột. Chọn tên cột có dẫn chứng để mở khai báo.","Search tables and columns. Select a column with a source reference to open its declaration."],
    ["inspect","Phân tích tác động","Impact","Chọn Tác động khi bôi mã hoặc chọn tệp và hàm trong màn hình này. Kiểm tra từng đường phụ thuộc.","Select code and choose Impact, or pick a file and function here. Verify the dependency paths."],
    ["shield","Chất lượng mã","Code quality","Lọc theo mức độ, loại và ngôn ngữ. So sánh chỉ số với ngưỡng và kiểm tra mã trước khi thay đổi.","Filter findings by severity, type or language and inspect the supporting evidence."],
    ["file","Ghi chú","Notes","Chọn Ghi chú khi bôi mã. Tìm, sửa và xuất các ghi chú của phiên bản hiện tại ở đây.","Select code to add notes. Search, edit and export them for the current revision."],
    ["file","Xuất báo cáo","Reports","Chọn nội dung, kiểm tra bản xem trước và tải PDF, DOCX hoặc Markdown.","Choose sections, preview the report and download PDF, DOCX or Markdown."],
  ].map(([icon,title,en,purpose,description],i)=>({
    icon:icon as IconName, title:(i+1)+". "+(vi?title:en),purpose:vi?purpose:description,
    location:(vi?["Khám phá dự án","Mã nguồn","Phân tích nâng cao","Tài liệu"]:["Explore","Source","Advanced","Documents"])[i<3?0:i<6?1:i<8?2:3]
  }));

  const faqs: Array<[string, string]> = vi
    ? [
        [
          "1. Hệ thống có chạy mã nguồn của tôi không? Tệp mật khẩu có bị lộ không?",
          "Hoàn toàn KHÔNG. Codebase Archaeologist chỉ phân tích tĩnh (đọc cấu trúc tệp, cú pháp AST, truy vấn SQL và biểu tượng). Mã nguồn không bao giờ được thực thi, và các tệp nhạy cảm như .env, *.pem, *.key, credentials.json sẽ tự động bị bỏ qua.",
        ],
        [
          "2. Tệp ZIP/RAR dự án của tôi nặng trên 50 MB – 100 MB có tải lên được không?",
          "Có. Hệ thống hỗ trợ tải tệp nén lên tới 1 GB bằng cơ chế chia mảnh tự động và tự thử lại nếu mạng chập chờn. Trước khi phân tích, worker tự động loại bỏ các thư mục thư viện/rác (node_modules, .git, vendor, target, ảnh/video) để tập trung đọc đúng mã nguồn thật của dự án.",
        ],
        [
          "3. Nếu dự án hoàn toàn không có tệp README.md thì hệ thống phân tích kiểu gì?",
          "Khi không có README, hệ thống tự đọc các tệp cấu hình (package.json, pom.xml, composer.json, pyproject.toml), đường dẫn controller/servlet/route, truy vấn SQL/model và tên tệp giao diện để tự suy luận lĩnh vực, nhóm chức năng thực tế và mô tả rõ ràng bằng tiếng Việt.",
        ],
        [
          "4. Làm sao biết câu trả lời của AI Archie là đúng, không bị bịa?",
          "Mọi kết luận của Archie đều gắn nhãn nguồn rõ ràng (AI · có dẫn chứng hoặc AI · chưa đủ bằng chứng) kèm thẻ [E1], [E2] ghi rõ tên tệp và số dòng. Chỉ cần bấm vào thẻ [E1] là hệ thống mở ngay đúng dòng code thật để bạn tự kiểm chứng.",
        ],
        [
          "5. Làm sao xuất cùng lúc cả 3 định dạng báo cáo PDF, Word (DOCX) và Markdown?",
          "Trong trang dự án, bấm nút «Xuất báo cáo» ở góc trên bên phải → chọn mẫu báo cáo & các mục nội dung (chuẩn 11 mục) → ở mục 3 «Chọn định dạng tải xuống», tích chọn các định dạng mong muốn hoặc bấm «Chọn cả 3 định dạng» rồi bấm tải xuống.",
        ],
        [
          "6. «Ghi chú» dùng để làm gì và khác gì «Chia sẻ nhóm»?",
          "«Ghi chú» là sổ tay giúp bạn lưu lại những đoạn code quan trọng kèm nhận xét cá nhân và xuất thành tài liệu Markdown để ôn tập hoặc nộp báo cáo. Còn «Chia sẻ nhóm» tạo liên kết chỉ-đọc để bạn gửi trực tiếp kết quả phân tích dự án cho đồng đội hoặc giảng viên xem nhanh.",
        ],
      ]
    : [
        [
          "1. Does Archaeologist execute my code or read secret files?",
          "Never. All analysis is strictly static (AST parsing, symbol indexing, SQL/route extraction). Code is never executed and sensitive files (.env, *.pem, *.key, credentials.json) are automatically skipped.",
        ],
        [
          "2. Can I upload large ZIP/RAR projects over 50–100 MB?",
          "Yes. Archives up to 1 GB are supported via chunked uploads with automatic retries. Build caches and media folders (node_modules, .git, vendor, target, videos) are filtered before indexing.",
        ],
        [
          "3. What if a project has no README.md?",
          "When README is absent, Archaeologist analyzes manifests (package.json, pom.xml, pyproject.toml), backend routes/servlets, SQL schemas, and UI views to produce a concrete functional breakdown.",
        ],
        [
          "4. How do I verify Archie AI's answers?",
          "Every answer shows a provenance badge and clickable [E1]/[E2] citation chips pointing to the exact file path and line range so you can verify claims directly in the code reader.",
        ],
        [
          "5. Can I download PDF, DOCX, and Markdown reports at the same time?",
          "Yes. Click «Export report» in the top-right bar, customize the 11 report sections, then check multiple formats (or click «Select all 3 formats») to download them sequentially.",
        ],
        [
          "6. What is «Code Notes & Evidence» for vs «Share»?",
          "«Code Notes & Evidence» lets you save line-verified bookmarks and explanations into an exportable Markdown notebook, while «Share» creates a read-only link for teammates or reviewers.",
        ],
      ];

  return (
    <article className="wrap resource-page guide-page" style={{ display: "grid", gap: 36 }}>
      {/* Hero & Quick Anchor Navigation */}
      <header className="resource-head" style={{ marginBottom: 0 }}>
        <span className="jewel-tech-pill" style={{ display: "inline-flex", alignItems: "center", gap: 6, marginBottom: 12 }}>
          <Icon name="repository" size={14} />
          <span>{vi ? "Cẩm nang chi tiết · Cập nhật mới nhất" : "Complete User Guide · Up to date"}</span>
        </span>
        <h1>{vi ? "Hướng dẫn sử dụng Codebase Archaeologist" : "How to Use Codebase Archaeologist"}</h1>
        <p style={{ maxWidth: "74ch" }}>
          {vi
            ? "Hướng dẫn từng bước cách nạp dự án (GitHub, tệp ZIP/RAR tới 1 GB hoặc đoạn mã), đọc hiểu toàn bộ chức năng, kiểm tra rủi ro trước khi sửa code, hỏi AI Archie có dẫn chứng và xuất báo cáo PDF · DOCX · Markdown."
            : "Step-by-step guide to importing repositories, understanding features, checking edit impact, asking Archie AI with line citations, and exporting PDF, DOCX & Markdown reports."}
        </p>

        <div style={{ display: "flex", flexWrap: "wrap", gap: 12, marginTop: 20 }}>
          <Link href="/#analyze" className="jewel-cta-btn jewel-scan-cta" style={{ padding: "11px 22px", fontSize: 15 }}>
            <span>{vi ? "Bắt đầu quét dự án ngay" : "Analyze a project now"}</span>
            <Icon name="arrow" size={16} />
          </Link>
          <Link href="/library" className="jewel-ghost-btn" style={{ padding: "11px 20px", fontSize: 14.5 }}>
            <Icon name="folder" size={16} />
            <span>{vi ? "Mở Thư viện dự án" : "Open Library"}</span>
          </Link>
        </div>

        <nav
          aria-label={vi ? "Mục lục trang hướng dẫn" : "Guide sections"}
          style={{ display: "flex", flexWrap: "wrap", gap: 8, marginTop: 20, paddingTop: 16, borderTop: "1px solid var(--line)" }}
        >
          <a href="#guide-inputs" className="jewel-tech-pill" style={{ textDecoration: "none" }}>
            {vi ? "① 3 cách nạp mã nguồn" : "① 3 ways to import"}
          </a>
          <a href="#guide-steps" className="jewel-tech-pill" style={{ textDecoration: "none" }}>
            {vi ? "② Quy trình 4 bước" : "② 4-step workflow"}
          </a>
          <a href="#guide-tools" className="jewel-tech-pill" style={{ textDecoration: "none" }}>
            {vi ? "③ Chi tiết 10 công cụ trong dự án" : "③ All 10 workspace tools"}
          </a>
          <a href="#guide-faq" className="jewel-tech-pill" style={{ textDecoration: "none" }}>
            {vi ? "④ Câu hỏi thường gặp" : "④ FAQ"}
          </a>
        </nav>
      </header>

      {/* Section 1: 3 Ways to Import */}
      <section id="guide-inputs" aria-labelledby="guide-inputs-heading">
        <h2 id="guide-inputs-heading" style={{ marginBottom: 6 }}>
          {vi ? "1. Ba cách đưa mã nguồn vào phân tích" : "1. Three ways to import source code"}
        </h2>
        <p className="muted" style={{ margin: "0 0 18px", fontSize: 15.5 }}>
          {vi
            ? "Chọn đúng phương thức phù hợp với nguồn mã bạn đang có ở Trang chủ."
            : "Pick the import mode that matches your project on the Home page."}
        </p>
        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(min(100%, 300px), 1fr))", gap: 16 }}>
          {inputs.map((item) => (
            <article key={item.title} className="info-card" style={{ display: "grid", gap: 10, alignContent: "start" }}>
              <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 10 }}>
                <span className="workflow-icon">
                  <Icon name={item.icon} size={20} />
                </span>
                <span className="jewel-tech-pill">{item.badge}</span>
              </div>
              <h3 style={{ margin: "2px 0 0", fontSize: 17 }}>{item.title}</h3>
              <p style={{ margin: 0, lineHeight: 1.65 }}>{item.body}</p>
              <div
                style={{
                  marginTop: 4,
                  padding: "8px 10px",
                  borderRadius: 9,
                  background: "var(--raised)",
                  border: "1px solid var(--line)",
                  fontSize: 13.5,
                  color: "var(--fg)",
                }}
              >
                <strong>{vi ? "Lưu ý: " : "Tip: "}</strong>
                {item.tip}
              </div>
            </article>
          ))}
        </div>
      </section>

      {/* Section 2: 4-Step Workflow */}
      <section id="guide-steps" aria-labelledby="guide-steps-heading">
        <h2 id="guide-steps-heading" style={{ marginBottom: 6 }}>
          {vi ? "2. Quy trình 4 bước đọc hiểu dự án từ con số 0" : "2. Four-step workflow from zero to clarity"}
        </h2>
        <p className="muted" style={{ margin: "0 0 18px", fontSize: 15.5 }}>
          {vi
            ? "Đi theo đúng 4 bước này giúp bạn nắm trọn kiến trúc, chức năng và rủi ro chỉ trong vài phút."
            : "Follow these four steps to master an unfamiliar project in minutes."}
        </p>
        <div className="studio-guide-steps" style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(min(100%, 260px), 1fr))", gap: 16 }}>
          {steps.map((s) => (
            <article key={s.num} className="workflow-card" style={{ minHeight: "auto", display: "grid", gap: 10, alignContent: "start" }}>
              <div className="workflow-card-top">
                <span className="workflow-num">{s.num}</span>
                <span className="workflow-icon">
                  <Icon name={s.icon} size={20} />
                </span>
              </div>
              <h3 style={{ margin: 0, fontSize: 17 }}>{s.title}</h3>
              <span className="jewel-tech-pill" style={{ width: "fit-content", fontSize: 12.5 }}>{s.where}</span>
              <p style={{ margin: 0, lineHeight: 1.65 }}>{s.body}</p>
              <p style={{ margin: "4px 0 0", paddingTop: 10, borderTop: "1px dashed var(--line)", fontSize: 13.5, color: "var(--accent)", fontWeight: 600 }}>
                → {s.result}
              </p>
            </article>
          ))}
        </div>
      </section>

      {/* Section 3: Detailed Tool-by-Tool Directory */}
      <section id="guide-tools" aria-labelledby="guide-tools-heading">
        <h2 id="guide-tools-heading" style={{ marginBottom: 6 }}>
          {vi ? "3. Chi tiết công dụng từng mục trong Không gian dự án" : "3. Detailed guide to every workspace tool"}
        </h2>
        <p className="muted" style={{ margin: "0 0 18px", fontSize: 15.5 }}>
          {vi
            ? "Trên điện thoại, vuốt thanh điều hướng dự án sang ngang để xem đủ các mục."
            : "On mobile, swipe the project navigation bar horizontally to reveal all tools."}
        </p>
        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(min(100%, 340px), 1fr))", gap: 16 }}>
          {tools.map((t) => (
            <article key={t.title} className="info-card" style={{ display: "grid", gap: 10, alignContent: "start" }}>
              <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 10 }}>
                <span className="workflow-icon">
                  <Icon name={t.icon} size={20} />
                </span>
                <span className="jewel-tech-pill">{t.location}</span>
              </div>
              <h3 style={{ margin: "2px 0 0", fontSize: 17.5 }}>{t.title}</h3>
              <p>{t.purpose}</p>
            </article>
          ))}
        </div>
      </section>

      {/* Section 4: Practical FAQ */}
      <section id="guide-faq" aria-labelledby="guide-faq-heading">
        <h2 id="guide-faq-heading" style={{ marginBottom: 16 }}>
          {vi ? "4. Câu hỏi thường gặp khi sử dụng thực tế" : "4. Practical Frequently Asked Questions"}
        </h2>
        <div className="faq" style={{ display: "grid", gap: 12 }}>
          {faqs.map(([question, answer], idx) => (
            <details
              key={question}
              open={idx === 0}
              className="jewel-card"
              style={{ padding: "18px 22px" }}
            >
              <summary style={{ cursor: "pointer", fontSize: 16.5, fontWeight: 700, color: "var(--fg)" }}>
                {question}
              </summary>
              <p style={{ margin: "12px 0 0", fontSize: 15, lineHeight: 1.7, color: "var(--sub)" }}>
                {answer}
              </p>
            </details>
          ))}
        </div>
      </section>
    </article>
  );
}
