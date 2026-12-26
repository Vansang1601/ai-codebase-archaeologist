"use client";

import Link from "next/link";
import Image from "next/image";
import { useEffect, useState, type FormEvent } from "react";
import { api, setToken } from "../../lib/api";
import { useI18n } from "../../lib/i18n";
import { messageOf } from "../components/WorkspaceUI";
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
  if(code.includes("access_denied")) return vi?"Bạn đã hủy hoặc chưa cấp quyền đăng nhập.":"Sign-in was cancelled or not authorized.";
  if(code.endsWith("_state")) return vi?"Phiên đã hết hạn. Vui lòng đăng nhập lại.":"Session expired. Please sign in again.";
  return vi?"Chưa thể đăng nhập bằng dịch vụ này. Hãy thử lại hoặc dùng email.":"This sign-in method is unavailable. Retry or use email.";
}

export default function LoginPage() {
  const { locale } = useI18n();
  const vi = locale === "vi";


  const [mode, setMode] = useState<"login" | "register">("login");
  const [forgot,setForgot] = useState(false);
  const [code,setCode] = useState("");
  const [sent,setSent] = useState(false);
  const [notice,setNotice] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPw, setShowPw] = useState(false);
  const [name, setName] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [authStatus, setAuthStatus] = useState<{
    email_verification?:boolean; smtp_ready?:boolean;
    github_oauth_configured?: boolean;
    google_oauth_configured?: boolean;
    public_origin?: string;
    callback_urls?: { github: string; google: string };
    oauth_diagnostics?: {
      registered_origins?: string[];
      origin_mismatch?: boolean;
      warnings?: string[];
    };
  }>({});
  const [oauthSetupGuide, setOauthSetupGuide] = useState<"github" | "google" | null>(null);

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

    }
    api.authStatus().then(setAuthStatus).catch(() => setError(vi?"Không kết nối được dịch vụ tài khoản.":"Account service unavailable."));
  }, [vi]);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    if (busy || !email.trim()) return;
    setBusy(true);
    setError("");
    try {
      if(needsCode && !sent) {
        await api.emailCode(email.trim(),forgot?"reset":"register");
        setSent(true);
        setNotice(vi?"Nếu địa chỉ đủ điều kiện, hãy nhập mã vừa gửi qua email.":"If eligible, enter the code sent to your email.");
        setBusy(false);
        return;
      }
      if(forgot) {
        await api.resetPassword(email.trim(),code,password);
        setForgot(false);setSent(false);setCode("");setPassword("");setBusy(false);
        setNotice(vi?"Đã đổi mật khẩu. Hãy đăng nhập lại.":"Password updated. Please sign in.");
        return;
      }
      const res =
        mode === "register"
          ? await api.register(email.trim(), name.trim() || undefined, password || undefined,code)
          : await api.login(email.trim(), password || undefined);
      if (res.access_token) setToken(res.access_token);
      window.location.assign(safeNextDestination(new URLSearchParams(window.location.search).get("next")));
    } catch (err) {
      setError(messageOf(err, locale));
      setBusy(false);
    }
  }

  const providers = (["github","google"] as const).filter(id => authStatus[id === "github" ? "github_oauth_configured" : "google_oauth_configured"] === true);
  async function oauth(provider:"github"|"google") {
    if (busy || !providers.includes(provider)) return;
    if (authStatus.oauth_diagnostics?.origin_mismatch) {
      setOauthSetupGuide(provider);
      setError("");
      return;
    }
    setBusy(true);
    setError("");
    setOauthSetupGuide(null);
    try {
      const next = safeNextDestination(new URLSearchParams(window.location.search).get("next"));
      const response = await api.oauthUrl(provider,{next});
      window.location.assign(response.url);
    } catch {
      setError(describeOAuthError("unavailable",vi));
      setBusy(false);
    }
  }
  const login = mode === "login";
  const needsCode=forgot || (!login && authStatus.email_verification);
  const submitLabel = forgot ? (vi?"Đặt lại mật khẩu":"Reset password") : login ? (vi?"Đăng nhập":"Sign in") : (vi?"Tạo tài khoản":"Create account");
  return (
    <section className="stage auth-stage">
      <div className="auth">
        <aside className="welcome">
          <Image src="/final/Archie.webp" className="archie" unoptimized width={305} height={222} alt="Archie"/>
          <h2>AI Codebase Archaeologist</h2>
          <p>{vi?"Theo dõi luồng xử lý, hỏi về từng đoạn mã và mở lại các dự án của bạn.":"Trace a feature, ask about selected code and return to saved projects."}</p>
          <Link href="/guide">{vi?"Xem hướng dẫn":"View guide"} <Icon name="arrow" size={16}/></Link>
        </aside>
        <div className="login studio-credentials">
          <h1>{submitLabel}</h1>
          {notice && <p role="status">{notice}</p>}<p>{forgot?(vi?"Xác nhận địa chỉ email của tài khoản.":"Verify your account email."):login?(vi?"Tiếp tục với không gian làm việc của bạn.":"Continue to your workspace."):(vi?"Tạo thư viện riêng để lưu và đọc lại mã nguồn.":"Save your work in a private project library.")}</p>
          {providers.length>0 && <div className="studio-oauth">{providers.map(id=>
            <button key={id} disabled={busy} onClick={()=>void oauth(id)} type="button"><Icon name={id==="github"?"github":"globe"} size={17}/>{id==="github"?"GitHub":"Google"}</button>)}</div>}
          {oauthSetupGuide && (
            <div role="status" className="notice" style={{ marginTop: 12, padding: 12, fontSize: 13, lineHeight: 1.55 }}>
              <strong>
                {vi
                  ? `Cần đồng bộ Callback URL cho ${oauthSetupGuide === "github" ? "GitHub" : "Google"} OAuth:`
                  : `Callback URL mismatch for ${oauthSetupGuide === "github" ? "GitHub" : "Google"} OAuth:`}
              </strong>
              <p style={{ margin: "6px 0" }}>
                {vi
                  ? `Trình duyệt đang chạy tại ${typeof window !== "undefined" ? window.location.origin : authStatus.public_origin || ""}, nhưng OAuth App đang khai báo cho ${(authStatus.oauth_diagnostics?.registered_origins || []).join(", ") || "địa chỉ khác"}. Để tránh lỗi Invalid Redirect URI:`
                  : `Current origin is ${typeof window !== "undefined" ? window.location.origin : authStatus.public_origin || ""}, while configured OAuth expects ${(authStatus.oauth_diagnostics?.registered_origins || []).join(", ") || "another origin"}.`}
              </p>
              {oauthSetupGuide === "github" ? (
                <ul style={{ margin: "4px 0 6px 18px", padding: 0 }}>
                  <li>{vi ? "GitHub Developer Settings → OAuth Apps → trường Authorization callback URL:" : "GitHub Developer Settings → OAuth Apps → Authorization callback URL:"} <code>{authStatus.callback_urls?.github || `${typeof window !== "undefined" ? window.location.origin : ""}/api/auth/oauth/github/callback`}</code></li>
                  <li>{vi ? "Sau khi cập nhật trên GitHub, thêm origin này vào OAUTH_REGISTERED_ORIGINS trong .env." : "Then add this origin to OAUTH_REGISTERED_ORIGINS in .env."}</li>
                </ul>
              ) : (
                <ul style={{ margin: "4px 0 6px 18px", padding: 0 }}>
                  <li>{vi ? "Google Cloud Console → Authorized JavaScript origins:" : "Google Cloud Console → Authorized JavaScript origins:"} <code>{typeof window !== "undefined" ? window.location.origin : authStatus.public_origin || ""}</code></li>
                  <li>{vi ? "Authorized redirect URIs:" : "Authorized redirect URIs:"} <code>{authStatus.callback_urls?.google || `${typeof window !== "undefined" ? window.location.origin : ""}/api/auth/oauth/google/callback`}</code></li>
                </ul>
              )}
              <small className="muted">
                {vi ? "Bạn vẫn có thể đăng ký và đăng nhập bằng Email/Mật khẩu ngay bên dưới." : "You can still register and sign in with Email/Password below."}
              </small>
            </div>
          )}
          <form onSubmit={handleSubmit}>
            {!login && <label>{vi?"Họ và tên":"Full name"}<input autoComplete="name" value={name} onChange={e=>setName(e.target.value)} disabled={busy}/></label>}
            <label>Email<input type="email" required autoComplete="email" placeholder="you@example.com" value={email} onChange={e=>{setEmail(e.target.value);setSent(false);setCode("");}} disabled={busy}/></label>
            {needsCode && sent && <label>{vi?"Mã xác nhận":"Verification code"}<input autoComplete="one-time-code" inputMode="numeric" pattern="[0-9]{8}" required value={code} onChange={e=>setCode(e.target.value)}/></label>}
            {(!needsCode || sent) && <><label htmlFor="studio-password">{vi?"Mật khẩu":"Password"}</label>
            <div className="studio-password">
              <input id="studio-password" type={showPw?"text":"password"} required minLength={login&&!forgot?undefined:12} maxLength={256} autoComplete={login&&!forgot?"current-password":"new-password"} placeholder={login&&!forgot?(vi?"Nhập mật khẩu":"Enter password"):(vi?"Ít nhất 12 ký tự":"At least 12 characters")} value={password} onChange={e=>setPassword(e.target.value)} disabled={busy}/>
              <button type="button" aria-pressed={showPw} onClick={()=>setShowPw(v=>!v)}>{showPw?(vi?"Ẩn":"Hide"):(vi?"Hiện":"Show")}</button>
            </div></>}
            {error && <div role="alert" className="studio-warning">{error}</div>}
            <button className="studio-submit" disabled={busy} type="submit">{busy?(vi?"Đang xử lý…":"Working…"):needsCode&&!sent?(vi?"Gửi mã xác nhận":"Send code"):submitLabel}<Icon name="arrow" size={16}/></button>
          </form>
          {login && <button className="quiet" onClick={()=>{setForgot(!forgot);setPassword("");setNotice("");setCode("");setSent(false);setError("");}}>{forgot?(vi?"Về đăng nhập":"Back to sign in"):(vi?"Quên mật khẩu?":"Forgot password?")}</button>}
          {sent && <button className="quiet" onClick={()=>{setSent(false);setCode("");setNotice("");}}>{vi?"Yêu cầu mã mới":"Request a new code"}</button>}

          <div className="studio-switch">{login?(vi?"Chưa có tài khoản?":"New here?"):(vi?"Đã có tài khoản?":"Already registered?")}{" "}
            <button disabled={busy} type="button" onClick={()=>{setSent(false);setForgot(false);setNotice("");setCode("");setMode(login?"register":"login");setError("");setPassword("");setShowPw(false);}}>
              {login?(vi?"Đăng ký":"Sign up"):(vi?"Đăng nhập":"Sign in")}
            </button>
          </div>
        </div>
      </div>
    </section>
  );
}
