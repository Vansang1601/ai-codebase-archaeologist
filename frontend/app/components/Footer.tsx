"use client";

import Link from "next/link";
import { useI18n } from "../../lib/i18n";
import Icon from "./Icon";

export default function Footer() {
  const { locale } = useI18n();
  const vi = locale === "vi";
  const year = new Date().getFullYear();

  return (
    <footer className="site-footer" role="contentinfo">
      <div className="wrap site-footer-inner">
        <div className="footer-brand">
          <span className="footer-logo" aria-hidden="true">
            <Icon name="layers" size={16} />
          </span>
          <span className="footer-title">AI Codebase Archaeologist</span>
        </div>

        <nav className="footer-nav" aria-label={vi ? "Điều hướng nhanh" : "Quick navigation"}>
          <Link href="/">{vi ? "Trang chủ" : "Home"}</Link>
          <Link href="/guide">{vi ? "Hướng dẫn" : "Guide"}</Link>
          <Link href="/about">{vi ? "Giới thiệu" : "About"}</Link>
          <Link href="/support">{vi ? "Hỗ trợ" : "Support"}</Link>
        </nav>

        <div className="footer-contact">
          <Icon name="mail" size={14} />
          <strong>{vi ? "Liên hệ:" : "Contact:"}</strong>
          <a href="mailto:support@ai-archaeologist.dev">support@ai-archaeologist.dev</a>
          <span className="footer-sep" aria-hidden="true">·</span>
          <Icon name="phone" size={13} />
          <span>{vi ? "Hỗ trợ kỹ thuật 24/7" : "Technical Support"}</span>
        </div>

        <p className="footer-copy">© {year} AI Codebase Archaeologist</p>
      </div>
    </footer>
  );
}
