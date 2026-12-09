"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState, type FormEvent } from "react";
import { api, setToken } from "../../lib/api";
import { useI18n } from "../../lib/i18n";
import { BrandMark, messageOf } from "../components/WorkspaceUI";
import Icon from "../components/Icon";

function safeNextDestination(raw: string | null): string {
  if (!raw) return "/library";
  const p = raw.trim();
  if (!p.startsWith("/") || p.startsWith("//") || p.includes("\\") || p.split("?")[0].includes(":")) {
    return "/library";
  }
  return p;
}

function describeOAuthError(code: string, vi: boolean): string {
  const c = code.trim().toLowerCase();
  if (c.includes("redirect_uri_mismatch")) {
    return vi
      ? "Lỗi redirect_uri_mismatch: Callback URL trên GitHub OAuth App / Google Cloud Console chưa khớp với địa chỉ web đang mở. Hãy sao chép đúng Callback URL bên dưới và dán vào cấu hình OAuth."
      : "redirect_uri_mismatch: The Callback URL registered in GitHub OAuth / Google Cloud Console does not match the current site origin. Copy the exact Callback URL below.";
  }
  if (c === "google_invalid_client") {
    return vi
      ? "Google OAuth báo invalid_client: GOOGLE_CLIENT_ID hoặc GOOGLE_CLIENT_SECRET trong .env không khớp hoặc đã bị thu hồi trên Google Cloud Console."
      : "Google OAuth returned invalid_client: verify GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET in .env.";
  }
  if (c === "github_incorrect_client_credentials") {
    return vi
      ? "GitHub OAuth báo sai thông tin ứng dụng: kiểm tra lại GITHUB_CLIENT_ID và GITHUB_CLIENT_SECRET trong .env (sau khi sửa nhớ chạy docker compose up -d --force-recreate backend)."
      : "GitHub OAuth rejected credentials: verify GITHUB_CLIENT_ID and GITHUB_CLIENT_SECRET in .env and restart backend.";
  }
  if (c.includes("access_denied")) {
    return vi
      ? "Bạn đã hủy đăng nhập hoặc Google OAuth Consent Screen đang ở chế độ Testing (chưa thêm email thành viên vào danh sách Test users hoặc chưa bấm Publish App)."
      : "Sign-in was cancelled, or Google OAuth Consent Screen is still in Testing mode without this email listed under Test users.";
  }
  if (c === "invalid_state" || c === "expired_state") {
    return vi
      ? "Phiên xác thực OAuth đã hết hạn hoặc không hợp lệ. Vui lòng bấm đăng nhập lại."
      : "The OAuth session state expired or was invalid. Please try signing in again.";
  }
  if (c === "github_bad_verification_code" || c === "google_invalid_grant") {
    return vi
      ? "Mã xác thực một lần từ nhà cung cấp đã hết hạn hoặc đã dùng. Hãy bấm thử đăng nhập lại."
      : "The one-time OAuth authorization code expired or was already used. Please try again.";
  }
  if (c === "github_not_configured" || c === "google_not_configured") {
    return vi
      ? "Chưa cấu hình khóa OAuth trong tệp .env cục bộ. Mở hướng dẫn bên dưới để cấu hình bằng 1 lệnh cho thành viên."
      : "OAuth keys are not configured in local .env yet. Expand the setup checklist below.";
  }
  if (c === "email_domain_not_allowed") {
    return vi
      ? "Tên miền email của bạn chưa nằm trong danh sách ALLOWED_EMAIL_DOMAINS của hệ thống."
      : "Your email domain is not allowed by ALLOWED_EMAIL_DOMAINS.";
  }
  if (c === "account_already_linked") {
    return vi
      ? "Tài khoản GitHub/Google này đã được liên kết với một tài khoản khác."
      : "This GitHub/Google account is already linked to another user.";
  }
  if (c === "no_email") {
    return vi
      ? "Không lấy được địa chỉ email từ nhà cung cấp OAuth. Hãy kiểm tra quyền email trên GitHub/Google."
      : "Could not read an email address from the OAuth provider.";
  }
  return vi ? `Đăng nhập OAuth thất bại (${code}). Hãy thử lại hoặc kiểm tra cấu hình .env.` : `OAuth sign-in failed (${code}).`;
}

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
  const [showOAuthHelp, setShowOAuthHelp] = useState(false);
  const [copiedKey, setCopiedKey] = useState("");
  const [authStatus, setAuthStatus] = useState<{
    github_oauth_configured?: boolean;
    google_oauth_configured?: boolean;
    public_origin?: string;
    callback_urls?: { github: string; google: string };
  }>({});

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const nextDest = safeNextDestination(params.get("next"));
    const hash = window.location.hash;
    if (hash && hash.includes("session_token=")) {
      const m = hash.match(/session_token=([^&]+)/);
      if (m?.[1]) {
        setToken(m[1]);
        window.history.replaceState(null, "", "/login");
        window.location.assign(nextDest);
        return;
      }
    }
    const errParam = params.get("error");
    if (errParam) {
      setError(describeOAuthError(errParam, vi));
      setShowOAuthHelp(true);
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
    const configured =
      provider === "github" ? authStatus.github_oauth_configured : authStatus.google_oauth_configured;
    if (configured === false) {
      setError(describeOAuthError(`${provider}_not_configured`, vi));
      setShowOAuthHelp(true);
      return;
    }
    setBusy(true);
    setError("");
    try {
      const res = await api.oauthUrl(provider);
      window.location.assign(res.url);
    } catch (err) {
      const msg = messageOf(err, locale);
      setError(msg);
      setShowOAuthHelp(true);
      setBusy(false);
    }
  }

  function copyText(key: string, text: string) {
    navigator.clipboard.writeText(text).catch(() => {});
    setCopiedKey(key);
    setTimeout(() => setCopiedKey(""), 2000);
  }

  const currentOrigin =
    (typeof window !== "undefined" ? window.location.origin : "") ||
    authStatus.public_origin ||
    "http://localhost:3000";
  const githubCallback = `${currentOrigin}/api/auth/oauth/github/callback`;
  const googleCallback = `${currentOrigin}/api/auth/oauth/google/callback`;
  const oauthMissing =
    authStatus.github_oauth_configured === false || authStatus.google_oauth_configured === false;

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
              title={
                authStatus.github_oauth_configured === false
                  ? vi
                    ? "GitHub OAuth chưa cấu hình trong .env"
                    : "GitHub OAuth not configured in .env"
                  : "GitHub OAuth"
              }
            >
              <Icon name="github" size={16} />
              <span>{vi ? "Tiếp tục với GitHub" : "Continue with GitHub"}</span>
            </button>
            <button
              type="button"
              className="quiet login-oauth-btn"
              disabled={busy}
              onClick={() => void oauth("google")}
              title={
                authStatus.google_oauth_configured === false
                  ? vi
                    ? "Google OAuth chưa cấu hình trong .env"
                    : "Google OAuth not configured in .env"
                  : "Google OAuth"
              }
            >
              <Icon name="globe" size={16} />
              <span>{vi ? "Tiếp tục với Google" : "Continue with Google"}</span>
            </button>
          </div>

          {(oauthMissing || showOAuthHelp) && (
            <div
              className="notice"
              style={{
                marginTop: 12,
                padding: "12px 14px",
                fontSize: "0.86rem",
                lineHeight: 1.5,
                display: "flex",
                flexDirection: "column",
                gap: 8,
              }}
            >
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8 }}>
                <strong>
                  {vi ? "Cấu hình OAuth GitHub & Google (cho thành viên)" : "GitHub & Google OAuth Setup"}
                </strong>
                <button
                  type="button"
                  className="text-action"
                  onClick={() => setShowOAuthHelp((v) => !v)}
                  style={{ fontSize: "0.82rem" }}
                >
                  {showOAuthHelp ? (vi ? "Thu gọn" : "Hide") : vi ? "Xem Callback URL" : "Show Callback URLs"}
                </button>
              </div>
              {showOAuthHelp && (
                <>
                  <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
                    <div>
                      <span className="muted" style={{ display: "block", fontSize: "0.8rem" }}>
                        GitHub Callback URL:
                      </span>
                      <div style={{ display: "flex", gap: 6, alignItems: "center", marginTop: 2 }}>
                        <code style={{ fontSize: "0.78rem", wordBreak: "break-all", flex: 1 }}>
                          {githubCallback}
                        </code>
                        <button
                          type="button"
                          className="quiet"
                          style={{ padding: "3px 8px", fontSize: "0.76rem" }}
                          onClick={() => copyText("gh", githubCallback)}
                        >
                          {copiedKey === "gh" ? (vi ? "Đã chép" : "Copied") : vi ? "Chép" : "Copy"}
                        </button>
                      </div>
                    </div>
                    <div>
                      <span className="muted" style={{ display: "block", fontSize: "0.8rem" }}>
                        Google Authorized Redirect URI:
                      </span>
                      <div style={{ display: "flex", gap: 6, alignItems: "center", marginTop: 2 }}>
                        <code style={{ fontSize: "0.78rem", wordBreak: "break-all", flex: 1 }}>
                          {googleCallback}
                        </code>
                        <button
                          type="button"
                          className="quiet"
                          style={{ padding: "3px 8px", fontSize: "0.76rem" }}
                          onClick={() => copyText("gg", googleCallback)}
                        >
                          {copiedKey === "gg" ? (vi ? "Đã chép" : "Copied") : vi ? "Chép" : "Copy"}
                        </button>
                      </div>
                    </div>
                  </div>
                  <p className="muted" style={{ margin: 0, fontSize: "0.8rem" }}>
                    {vi ? (
                      <>
                        Chạy <code>python scripts/configure_oauth.py</code> để điền khóa vào <code>.env</code>, sau đó
                        chạy <code>docker compose up -d --force-recreate backend</code>. Với Google OAuth, nhớ thêm
                        email thành viên vào <strong>Test users</strong> hoặc bấm <strong>Publish App</strong> trong
                        Google Cloud Console.
                      </>
                    ) : (
                      <>
                        Run <code>python scripts/configure_oauth.py</code> to write credentials to <code>.env</code>,
                        then restart backend. For Google OAuth, add team emails under <strong>Test users</strong> or
                        publish the OAuth consent screen.
                      </>
                    )}
                  </p>
                </>
              )}
            </div>
          )}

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
