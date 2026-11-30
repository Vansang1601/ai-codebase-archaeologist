"use client";

import Image from "next/image";
import Link from "next/link";
import { useI18n } from "../../lib/i18n";
import Icon, { type IconName } from "./Icon";

interface SocialLinks {
  facebook?: string;
  linkedin?: string;
  youtube?: string;
  x?: string;
}

interface FooterProps {
  email?: string;
  phone?: string;
  github?: string;
  socials?: SocialLinks;
}

const SOCIAL_CHANNELS: { key: keyof SocialLinks; label: string; icon: IconName }[] = [
  { key: "facebook", label: "Facebook", icon: "facebook" },
  { key: "linkedin", label: "LinkedIn", icon: "linkedin" },
  { key: "youtube", label: "YouTube", icon: "youtube" },
  { key: "x", label: "X (Twitter)", icon: "x" },
];

export default function Footer({ email, phone, github, socials }: FooterProps) {
  const { locale } = useI18n();
  const vi = locale === "vi";
  const year = new Date().getFullYear();

  const cleanGithub = github && /^https:\/\/github\.com\//i.test(github) ? github.replace(/\/+$/, "") : "";
  const issueUrl = cleanGithub ? `${cleanGithub}/issues/new` : "";

  const copy = vi
    ? {
        tagline: "Khảo cổ & thấu hiểu mã nguồn dựa trên bằng chứng",
        summary:
          "Nền tảng phân tích tĩnh kho GitHub công khai hoặc tệp .zip theo từng phiên bản commit bất biến (SHA): bóc tách AST, dựng đồ thị phụ thuộc, truy dấu lịch sử tác giả, phát hiện nợ kỹ thuật và hỏi đáp AI kèm trích dẫn dòng mã.",
        badges: ["Phân tích tĩnh an toàn", "Snapshot theo Commit SHA", "AI có dẫn chứng"],
        platformTitle: "Khám phá nền tảng",
        platformLinks: [
          { href: "/#analyze", label: "Phân tích GitHub URL & .zip" },
          { href: "/#about", label: "Chức năng & Quy trình" },
          { href: "/library", label: "Thư viện kho mã đã lưu" },
          { href: "/login", label: "Đăng nhập Workspace" },
          { href: "/profile", label: "Hồ sơ & Phiên làm việc" },
        ],
        docsTitle: "Tài liệu & Thông số",
        docsLinks: [
          { href: "/guide", label: "Sổ tay hướng dẫn 4 bước" },
          { href: "/guide#guide-faq", label: "Câu hỏi thường gặp (FAQ)" },
          { href: "/#support", label: "Trung tâm hỗ trợ kỹ thuật" },
        ],
        healthLabel: "Kiểm tra API Health",
        specs: [
          ["Kiến trúc", "Next.js 15 · FastAPI · PostgreSQL 16"],
          ["Bộ phân tích", "Python AST · JS/TS · Go · Java · Rust"],
          ["Giới hạn quét", "5.000 tệp · 256 KB/tệp · 200 commits"],
          ["Xuất báo cáo", "Mã nguồn sửa (.zip) · Tài liệu (.docx)"],
        ],
        contactTitle: "Liên hệ & Mạng xã hội",
        emailLabel: "Email",
        phoneLabel: "Hotline",
        githubLabel: "Kho mã",
        issueLabel: "Báo lỗi trên GitHub",
        slaLabel: "Phản hồi",
        slaValue: "Trong vòng 24 giờ làm việc",
        notConfigured: "Cấu hình trong .env",
        socialsTitle: "Trang mạng xã hội",
        socialEmpty: "Đang cập nhật",
        securityNote: "Chỉ đọc & phân tích tĩnh (Không thực thi code) · Tự động bỏ qua tệp nhạy cảm (.env, *.key, *.pem)",
        topLabel: "Lên đầu trang",
      }
    : {
        tagline: "Evidence-first repository intelligence",
        summary:
          "Static codebase intelligence for onboarding and project handover: parse AST symbols from public GitHub repos or .zip archives, map dependency graphs, trace commit & contributor history, spot technical debt, and query AI with line-level citations.",
        badges: ["Read-only Static Analysis", "Immutable Commit SHA", "Line-cited AI Q&A"],
        platformTitle: "Platform",
        platformLinks: [
          { href: "/#analyze", label: "Analyze GitHub URL & .zip" },
          { href: "/#about", label: "Capabilities & Workflow" },
          { href: "/library", label: "Repository Library" },
          { href: "/login", label: "Workspace Sign In" },
          { href: "/profile", label: "Profile & Sessions" },
        ],
        docsTitle: "Docs & Specifications",
        docsLinks: [
          { href: "/guide", label: "4-Step User Guide" },
          { href: "/guide#guide-faq", label: "Frequently Asked Questions" },
          { href: "/#support", label: "Technical Support" },
        ],
        healthLabel: "API Health Endpoint",
        specs: [
          ["Architecture", "Next.js 15 · FastAPI · PostgreSQL 16"],
          ["Parsers", "Python AST · JS/TS · Go · Java · Rust"],
          ["Scan Limits", "5,000 files · 256 KB/file · 200 commits"],
          ["Exports", "Edited archive (.zip) · Report (.docx)"],
        ],
        contactTitle: "Contact & Socials",
        emailLabel: "Email",
        phoneLabel: "Hotline",
        githubLabel: "Repository",
        issueLabel: "Open a GitHub Issue",
        slaLabel: "Response",
        slaValue: "Within 24 business hours",
        notConfigured: "Configured via .env",
        socialsTitle: "Social Channels",
        socialEmpty: "Coming soon",
        securityNote: "Read-only static inspection (Zero code execution) · Automatically excludes secrets (.env, *.key, *.pem)",
        topLabel: "Back to top",
      };

  return (
    <footer className="site-footer" role="contentinfo">
      <div className="wrap site-footer-wrap">
        <div className="footer-grid">
          <div className="footer-brand-col">
            <Link href="/" className="footer-brand">
              <span className="footer-logo" aria-hidden="true">
                <Image src="/logo-mark.svg" width={30} height={30} alt="" unoptimized />
              </span>
              <div>
                <span className="footer-title">AI Codebase Archaeologist</span>
                <span className="footer-tagline">{copy.tagline}</span>
              </div>
            </Link>
            <p className="footer-summary">{copy.summary}</p>
            <ul className="footer-pills" aria-label={vi ? "Nguyên tắc cốt lõi" : "Core principles"}>
              {copy.badges.map((badge) => (
                <li key={badge}>
                  <Icon name="shield" size={12} />
                  <span>{badge}</span>
                </li>
              ))}
            </ul>
          </div>

          <div className="footer-col">
            <h2 className="footer-heading">{copy.platformTitle}</h2>
            <nav className="footer-links" aria-label={copy.platformTitle}>
              {copy.platformLinks.map((item) => (
                <Link key={item.href} href={item.href}>
                  {item.label}
                </Link>
              ))}
            </nav>
          </div>

          <div className="footer-col">
            <h2 className="footer-heading">{copy.docsTitle}</h2>
            <nav className="footer-links" aria-label={copy.docsTitle}>
              {copy.docsLinks.map((item) => (
                <Link key={item.href} href={item.href}>
                  {item.label}
                </Link>
              ))}
              <a href="/health" target="_blank" rel="noopener noreferrer">
                {copy.healthLabel} ↗
              </a>
            </nav>
            <dl className="footer-specs">
              {copy.specs.map(([label, val]) => (
                <div key={label}>
                  <dt>{label}</dt>
                  <dd>{val}</dd>
                </div>
              ))}
            </dl>
          </div>

          <div className="footer-col">
            <h2 className="footer-heading">{copy.contactTitle}</h2>
            <dl className="footer-contact-list">
              <div>
                <dt>
                  <Icon name="mail" size={13} />
                  <span>{copy.emailLabel}</span>
                </dt>
                <dd>
                  {email ? <a href={`mailto:${email}`}>{email}</a> : <span className="footer-muted">{copy.notConfigured}</span>}
                </dd>
              </div>
              <div>
                <dt>
                  <Icon name="phone" size={13} />
                  <span>{copy.phoneLabel}</span>
                </dt>
                <dd>
                  {phone ? (
                    <a href={`tel:${phone.replace(/[^+\d]/g, "")}`}>{phone}</a>
                  ) : (
                    <span className="footer-muted">{copy.notConfigured}</span>
                  )}
                </dd>
              </div>
              <div>
                <dt>
                  <Icon name="github" size={13} />
                  <span>{copy.githubLabel}</span>
                </dt>
                <dd className="footer-gh-links">
                  {cleanGithub ? (
                    <>
                      <a href={cleanGithub} target="_blank" rel="noopener noreferrer">
                        GitHub Repo ↗
                      </a>
                      {issueUrl && (
                        <>
                          <span className="footer-sep" aria-hidden="true">·</span>
                          <a href={issueUrl} target="_blank" rel="noopener noreferrer">
                            {copy.issueLabel}
                          </a>
                        </>
                      )}
                    </>
                  ) : (
                    <span className="footer-muted">{copy.notConfigured}</span>
                  )}
                </dd>
              </div>
              <div>
                <dt>
                  <Icon name="clock" size={13} />
                  <span>{copy.slaLabel}</span>
                </dt>
                <dd>{copy.slaValue}</dd>
              </div>
            </dl>

            <div className="footer-socials">
              <span className="footer-socials-label">{copy.socialsTitle}</span>
              <ul className="footer-social-list" aria-label={copy.socialsTitle}>
                {SOCIAL_CHANNELS.map(({ key, label, icon }) => {
                  const href = socials?.[key]?.trim() || "";
                  const safeHref = /^https?:\/\//i.test(href) ? href : "";
                  return (
                    <li key={key}>
                      {safeHref ? (
                        <a
                          href={safeHref}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="footer-social-item active"
                        >
                          <Icon name={icon} size={13} />
                          <span>{label}</span>
                        </a>
                      ) : (
                        <span
                          className="footer-social-item empty"
                          title={`${label}: ${copy.socialEmpty}`}
                          aria-label={`${label} (${copy.socialEmpty})`}
                        >
                          <Icon name={icon} size={13} />
                          <span>{label}</span>
                        </span>
                      )}
                    </li>
                  );
                })}
              </ul>
            </div>
          </div>
        </div>

        <div className="footer-bottom">
          <p className="footer-copy">
            © {year} AI Codebase Archaeologist · <span className="mono">v0.2.0 MVP</span>
          </p>
          <p className="footer-security">{copy.securityNote}</p>
          <button
            type="button"
            className="footer-top-btn"
            onClick={() => window.scrollTo({ top: 0, behavior: "smooth" })}
          >
            <span>{copy.topLabel}</span>
            <span aria-hidden="true">↑</span>
          </button>
        </div>
      </div>
    </footer>
  );
}
