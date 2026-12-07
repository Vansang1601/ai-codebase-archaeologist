"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState, type FormEvent } from "react";
import { api, setToken } from "../../lib/api";
import { useI18n } from "../../lib/i18n";
import { BrandMark, messageOf } from "../components/WorkspaceUI";
import Icon from "../components/Icon";

export default function LoginPage() {
  const { locale } = useI18n();
  const vi = locale === "vi";
  const router = useRouter();

  const [mode, setMode] = useState<"login" | "register">("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPw, setShowPw] = useState(false);
  const [name, setName] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [authStatus, setAuthStatus] = useState<{
    github_oauth_configured?: boolean;
    google_oauth_configured?: boolean;
  }>({});

  useEffect(() => {
    const hash = window.location.hash;
    if (hash && hash.includes("session_token=")) {
      const m = hash.match(/session_token=([^&]+)/);
      if (m?.[1]) {
        setToken(m[1]);
        window.history.replaceState(null, "", "/login");
        window.location.assign("/library");
        return;
      }
    }
    const params = new URLSearchParams(window.location.search);
    const errParam = params.get("error");
    if (errParam) {
      if (errParam === "google_invalid_client") {
        setError(
          vi
            ? "Google OAuth báo invalid_client: GOOGLE_CLIENT_ID hoặc GOOGLE_CLIENT_SECRET trong .env không khớp hoặc đã bị thu hồi trên Google Cloud Console."
            : "Google OAuth returned invalid_client: verify GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET in .env."
        );
      } else {
        setError(errParam);
      }
    }
    api.authStatus().then(setAuthStatus).catch(() => {});
  }, [vi]);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    if (busy || !email.trim()) return;
    setBusy(true);
    setError("");
    try {
      const res =
        mode === "register"
          ? await api.register(email.trim(), name.trim() || undefined, password || undefined)
          : await api.login(email.trim(), password || undefined);
      setToken(res.access_token);
      window.location.assign("/library");
    } catch (err) {
      setError(messageOf(err, locale));
      setBusy(false);
    }
  }

  async function oauth(provider: "github" | "google") {
    setBusy(true);
    setError("");
    try {
      const res = await api.oauthUrl(provider);
      window.location.assign(res.url);
    } catch (err) {
      setError(messageOf(err, locale));
      setBusy(false);
    }
  }

  const cards = [
    {
      icon: "code",
      title: vi ? "Phân tích mã nguồn" : "Source Intelligence",
      desc: vi ? "Hiểu cấu trúc, chức năng và luồng xử lý" : "Understand architecture, features & flows",
    },
    {
      icon: "graph",
      title: vi ? "Truy vết phụ thuộc" : "Dependency Graph",
      desc: vi ? "Mối liên hệ & phạm vi tác động" : "Module links & impact radius",
    },
    {
      icon: "audit",
      title: vi ? "Đánh giá chất lượng" : "Quality & Debt",
      desc: vi ? "Phát hiện nợ kỹ thuật và rủi ro" : "Detect complexity, cycles & risks",
    },
    {
      icon: "inspect",
      title: vi ? "Trợ lý AI chuyên sâu" : "Grounded AI",
      desc: vi ? "Hỏi đáp và giải thích có dẫn chứng" : "Evidence-backed code explanations",
    },
  ] as const;

  return (
    <section className="wrap login-page-wrap">
      <div className="login-back-row">
        <Link className="crumb" href="/">
          <Icon name="back" size={15} />
          {vi ? "Trang chủ" : "Home"}
        </Link>
      </div>

      <div className="login-split-shell">
        {/* Left: Full-bleed Light/Dark Codebase Illustration + 4 Capabilities */}
        <div className="login-tech-panel">
          <div className="login-tech-spacer" aria-hidden="true" />

          <div className="login-tech-copy">
            <h1>
              AI Codebase
              <span>Archaeologist</span>
            </h1>
            <p className="login-tech-lead">
              {vi
                ? "Nền tảng phân tích, khám phá và hiểu toàn diện bất kỳ dự án mã nguồn nào từ GitHub."
                : "Evidence-first platform to explore, trace, and understand any unfamiliar GitHub codebase."}
            </p>
            <div className="login-tech-cards">
              {cards.map((c) => (
                <div key={c.title} className="login-tech-card">
                  <span className="login-tech-card-icon">
                    <Icon name={c.icon} size={16} />
                  </span>
                  <strong>{c.title}</strong>
                  <small>{c.desc}</small>
                </div>
              ))}
            </div>
          </div>
        </div>

        {/* Right: Clean Sign In / Register Panel */}
        <div className="login-form-panel">
          <div className="login-form-brand">
            <BrandMark />
            <div>
              <strong>AI Codebase</strong>
              <span>Archaeologist</span>
            </div>
          </div>

          <h2>
            {mode === "login"
              ? vi
                ? "Đăng nhập vào tài khoản"
                : "Sign in to your account"
              : vi
                ? "Tạo tài khoản mới"
                : "Create your account"}
          </h2>
          <p className="muted" style={{ marginBottom: 20 }}>
            {mode === "login"
              ? vi
                ? "Tiếp tục để khám phá, phân tích và quản lý các dự án mã nguồn của bạn."
                : "Continue to explore, analyze, and manage your codebase studies."
              : vi
                ? "Đăng ký không gian làm việc riêng để lưu phân tích và nghiên cứu AI."
                : "Register a private workspace to save repository analyses and AI research."}
          </p>

          <form onSubmit={handleSubmit} className="login-form-fields">
            {mode === "register" && (
              <label>
                <span>{vi ? "Họ và tên" : "Full name"}</span>
                <input
                  type="text"
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  placeholder={vi ? "Nhập tên của bạn" : "Enter your name"}
                  disabled={busy}
                />
              </label>
            )}

            <label>
              <span>Email</span>
              <input
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder={vi ? "Nhập email của bạn" : "Enter your email"}
                disabled={busy}
              />
            </label>

            <label>
              <span>{vi ? "Mật khẩu" : "Password"}</span>
              <div className="login-pw-wrap">
                <input
                  type={showPw ? "text" : "password"}
                  minLength={6}
                  required
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder={vi ? "Nhập mật khẩu (tối thiểu 6 ký tự)" : "Enter password (min 6 chars)"}
                  disabled={busy}
                />
                <button
                  type="button"
                  className="login-pw-toggle"
                  onClick={() => setShowPw((v) => !v)}
                  aria-label={showPw ? "Hide password" : "Show password"}
                >
                  {showPw ? (vi ? "Ẩn" : "Hide") : vi ? "Hiện" : "Show"}
                </button>
              </div>
            </label>

            {error && (
              <p role="alert" className="notice error" style={{ margin: 0 }}>
                {error}
              </p>
            )}

            <button className="primary login-submit-btn" type="submit" disabled={busy}>
              {busy
                ? vi
                  ? "Đang xử lý…"
                  : "Processing…"
                : mode === "login"
                  ? vi
                    ? "Đăng nhập"
                    : "Sign in"
                  : vi
                    ? "Đăng ký tài khoản"
                    : "Create account"}
            </button>
          </form>

          <div className="login-divider">
            <span>{vi ? "Hoặc đăng nhập bằng" : "Or continue with"}</span>
          </div>

          <div className="login-oauth-row">
            <button
              type="button"
              className="quiet login-oauth-btn"
              disabled={busy}
              onClick={() => void oauth("github")}
              title={authStatus.github_oauth_configured ? "GitHub OAuth" : "GitHub OAuth (configure in .env)"}
            >
              <Icon name="github" size={16} />
              <span>{vi ? "Tiếp tục với GitHub" : "Continue with GitHub"}</span>
            </button>
            <button
              type="button"
              className="quiet login-oauth-btn"
              disabled={busy}
              onClick={() => void oauth("google")}
              title={authStatus.google_oauth_configured ? "Google OAuth" : "Google OAuth (configure in .env)"}
            >
              <Icon name="globe" size={16} />
              <span>{vi ? "Tiếp tục với Google" : "Continue with Google"}</span>
            </button>
          </div>

          <p className="login-switch-row">
            {mode === "login" ? (
              <>
                {vi ? "Chưa có tài khoản?" : "Don't have an account?"}{" "}
                <button
                  type="button"
                  className="text-action"
                  onClick={() => {
                    setMode("register");
                    setError("");
                  }}
                >
                  {vi ? "Đăng ký ngay →" : "Sign up now →"}
                </button>
              </>
            ) : (
              <>
                {vi ? "Đã có tài khoản?" : "Already have an account?"}{" "}
                <button
                  type="button"
                  className="text-action"
                  onClick={() => {
                    setMode("login");
                    setError("");
                  }}
                >
                  {vi ? "Đăng nhập →" : "Sign in →"}
                </button>
              </>
            )}
          </p>
        </div>
      </div>
    </section>
  );
}
