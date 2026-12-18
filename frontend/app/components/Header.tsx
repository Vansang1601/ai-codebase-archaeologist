"use client";

import { peelTheme } from "../../lib/theme";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { api, getToken, setToken } from "../../lib/api";
import { useI18n } from "../../lib/i18n";
import Image from "next/image";
import Icon from "./Icon";


export default function Header() {
  const { locale, setLocale, t } = useI18n();
  const path = usePathname();
  const [menu,setMenu]=useState(false);
  const [profile, setProfile] = useState("");
  const [avatar, setAvatar] = useState("");
  const [dark, setDark] = useState(false);
  const [lastRepoId, setLastRepoId] = useState("");
  const switchingTheme = useRef(false);

  useEffect(() => { setDark(document.documentElement.classList.contains("dark")); }, []);
  useEffect(() => {
    let current = true;
    const currentRepoMatch = path.match(/^\/repos\/([^/]+)/);
    if (currentRepoMatch?.[1]) {
      setLastRepoId(currentRepoMatch[1]);
      try { localStorage.setItem("chat_repo", currentRepoMatch[1]); } catch {}
    } else {
      try {
        const stored = localStorage.getItem("chat_repo") || "";
        if (stored) setLastRepoId(stored);
      } catch {}
    }
    const url = new URL(window.location.href);
    const token = url.searchParams.has("token") || url.searchParams.has("access_token");
    if (token || url.searchParams.has("username")) {
      for (const key of ["token", "access_token", "username", "avatar", "name"]) url.searchParams.delete(key);
      window.history.replaceState(window.history.state, "", url);
    }
    if (!getToken()) {
      setProfile("");
      setAvatar("");
      return;
    }
    api.me().then(user => {
      if (current) {
        setProfile(user?.name || user?.email?.split("@")[0] || "");
        setAvatar(user?.avatar_url || "");
      }
    }, () => {
      if (current) {
        setProfile("");
        setAvatar("");
      }
    });
    if (!currentRepoMatch?.[1]) {
      api.repos(false).then(list => {
        if (!current) return;
        const active = list.filter((r) => !r.deleted_at);
        if (!active.length) {
          setLastRepoId("");
          return;
        }
        setLastRepoId((prev) => (prev && active.some((r) => r.id === prev) ? prev : active[0].id));
      }, () => {});
    }
    return () => { current = false; };
  }, [path]);
  async function toggleTheme(event: React.MouseEvent<HTMLButtonElement>) {
    if (switchingTheme.current) return;
    switchingTheme.current = true;
    const rect = event.currentTarget.getBoundingClientRect();
    const origin = { x: rect.left + rect.width / 2, y: rect.top + rect.height / 2 };
    try {
      await peelTheme(() => {
        const nextDark = document.documentElement.classList.toggle("dark");
        setDark(nextDark);
        try { localStorage.setItem("theme", nextDark ? "dark" : "light"); } catch {}
      }, origin);
    } finally {
      switchingTheme.current = false;
    }
  }

  const activeRepoPath = path.match(/^\/repos\/[^/]+/)?.[0] || (lastRepoId ? `/repos/${lastRepoId}` : "");
  const overviewHref = activeRepoPath ? `${activeRepoPath}?tab=overview` : "/#analyze";
  const links: Array<[string, string, "home" | "overview" | "library" | "guide"]> = [
    ["/", t.navHome, "home"],
    [overviewHref, locale === "vi" ? "Dự án" : "Projects", "overview"],
    ["/library", t.navLibrary, "library"],
    ["/guide", t.navGuide, "guide"],
  ];
  const isNavActive = (kind: "home" | "overview" | "library" | "guide") => {
    if (kind === "home") return path === "/";
    if (kind === "overview") return path.startsWith("/repos/");
    if (kind === "library") return path.startsWith("/library") || path.startsWith("/projects");
    if (kind === "guide") return path.startsWith("/guide") || path.startsWith("/docs");
    return false;
  };

  return (
    <header className="mast">
      <a className="sr-only skip" href="#main-content">
        {locale === "vi" ? "Đến nội dung chính" : "Skip to content"}
      </a>
      <div className="wrap mast-inner">
        <Link href="/" className="brand">
          <Image src="/final/logo.svg" alt="" width={35} height={36}/>
          <span>Archaeologist</span>
        </Link>

        <button className="mobile-menu" type="button" aria-label="Menu" aria-expanded={menu} onClick={()=>setMenu(v=>!v)}>☰</button>
        <nav onClick={()=>setMenu(false)} className={menu?"mast-nav expanded":"mast-nav"} aria-label={locale === "vi" ? "Điều hướng chính" : "Main navigation"}>
          {links.map(([href, label, kind]) => (
            <Link
              key={kind}
              href={href}
              aria-current={isNavActive(kind) ? "page" : undefined}
              onClick={() => {
                if (kind === "overview" && path.startsWith("/repos/")) {
                  window.dispatchEvent(new CustomEvent("arch-workspace-tab", { detail: "overview" }));
                }
              }}
            >
              {label}
            </Link>
          ))}
        </nav>

        <div className="account">
          <button
            type="button"
            className="icon-button theme-toggle-btn"
            onClick={toggleTheme}
            aria-pressed={dark}
            title={t.themeToggle}
            aria-label={t.themeToggle}
          >
            <Icon name={dark ? "sun" : "moon"} size={17} />
          </button>
          <div className="lang-switch" role="group" aria-label={locale === "vi" ? "Ngôn ngữ" : "Language"}>
            <button
              type="button"
              className="lang-flag"
              aria-pressed={locale === "vi"}
              onClick={() => setLocale("vi")}
              title="Tiếng Việt"
              aria-label="Tiếng Việt"
            >
              <svg width="18" height="12" viewBox="0 0 24 16" aria-hidden="true" style={{ borderRadius: 2, flexShrink: 0, display: "block" }}>
                <rect width="24" height="16" fill="#DA251D" />
                <polygon points="12,3.2 13.4,7.4 17.8,7.4 14.2,9.9 15.6,14.1 12,11.6 8.4,14.1 9.8,9.9 6.2,7.4 10.6,7.4" fill="#FFCD00" />
              </svg>
              <span>VI</span>
            </button>
            <button
              type="button"
              className="lang-flag"
              aria-pressed={locale === "en"}
              onClick={() => setLocale("en")}
              title="English"
              aria-label="English"
            >
              <svg width="18" height="12" viewBox="0 0 24 16" aria-hidden="true" style={{ borderRadius: 2, flexShrink: 0, display: "block" }}>
                <rect width="24" height="16" fill="#012169" />
                <path d="M0 0L24 16M24 0L0 16" stroke="#FFFFFF" strokeWidth="3.2" />
                <path d="M0 0L24 16M24 0L0 16" stroke="#C8102E" strokeWidth="1.6" />
                <path d="M12 0V16M0 8H24" stroke="#FFFFFF" strokeWidth="4.4" />
                <path d="M12 0V16M0 8H24" stroke="#C8102E" strokeWidth="2.4" />
              </svg>
              <span>EN</span>
            </button>
          </div>
          {profile ? (
            <>
              <Link
                href="/profile"
                className={`account-link account-user ${path === "/profile" ? "active" : ""}`}
                title={profile}
                aria-label={`${t.navProfile}: ${profile}`}
              >
                {avatar ? (
                  <Image src={avatar} width={18} height={18} alt="" className="avatar-img-sm" unoptimized />
                ) : (
                  <Icon name="user" size={14} />
                )}
                <span className="account-name">{profile}</span>
              </Link>
              <button
                className="account-link account-logout"
                title={t.navSignOut}
                onClick={async () => {
                  try {
                    await api.logout();
                  } finally {
                    setToken(null);
                    window.location.assign("/");
                  }
                }}
              >
                <Icon name="logout" size={14} />
                <span className="logout-text">{t.navSignOut}</span>
              </button>
            </>
          ) : (
            <Link className="account-link" href="/login">
              {t.navSignIn}
              <Icon name="upRight" size={14} />
            </Link>
          )}
        </div>
      </div>
    </header>
  );
}
