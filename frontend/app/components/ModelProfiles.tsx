"use client";

import { useEffect, useState } from "react";
import { api } from "../../lib/api";
import { useI18n } from "../../lib/i18n";
import { messageOf } from "./WorkspaceUI";

export default function ModelProfiles() {
  const { locale } = useI18n();
  const vi = locale === "vi";
  const [profiles, setProfiles] = useState<Awaited<ReturnType<typeof api.llmProfiles>> | null>(null);
  const [health, setHealth] = useState<Awaited<ReturnType<typeof api.llmHealth>> | null>(null);
  const [testing, setTesting] = useState(false);
  const [elapsed, setElapsed] = useState(0);
  const [error, setError] = useState("");
  useEffect(() => {
    let active = true;
    api.llmProfiles().then((data) => { if (active) setProfiles(data); }, (cause) => {
      if (active) setError(messageOf(cause, locale));
    });
    return () => { active = false; };
  }, [locale]);

  async function check() {
    setTesting(true);
    setError("");
    setHealth(null);
    const start = performance.now();
    try {
      setHealth(await api.llmHealth());
      setElapsed(Math.round(performance.now() - start));
    } catch (cause) {
      setError(messageOf(cause, locale));
    } finally {
      setTesting(false);
    }
  }

  const tasks: Record<string, string> = vi ? {
    chat: "Hội thoại", code: "Giải thích mã", overview: "Tổng quan dự án",
  } : { chat: "Chat", code: "Code explanations", overview: "Project overview" };

  return (
    <section id="model-profiles" className="panel profile-card">
      <div className="profile-card-header">
        <h2>{vi ? "Mô hình AI" : "AI models"}</h2>
        <p className="muted">{vi ? "Xem hồ sơ theo tác vụ và kiểm tra mô hình hội thoại đang chạy." : "Review profiles by task and check the active chat model."}</p>
      </div>
      {profiles && (
        <>
          <p>{vi ? "Mô hình mặc định" : "Default model"} · <code>{profiles.default_model || (vi ? "Chưa cấu hình" : "Unconfigured")}</code></p>
          {profiles.profiles.map((profile) => (
            <div key={profile.id} className="profile-info-row">
              <div>
                <strong>{profile.label}</strong>
                <div><code>{profile.model}</code> · {profile.local ? (vi ? "Cục bộ" : "Local") : (vi ? "Từ xa" : "Remote")}</div>
              </div>
              <div className="muted">{profile.tasks.map((task) => tasks[task] ?? task).join(", ") || "—"}</div>
            </div>
          ))}
          <p className="muted">{vi ? "Người vận hành gán hồ sơ bằng LLM_PROFILES và LLM_TASK_PROFILES trên máy chủ." : "The operator assigns profiles through LLM_PROFILES and LLM_TASK_PROFILES on the server."}</p>
        </>
      )}
      <button type="button" className="quiet" onClick={check} disabled={testing}>
        {testing ? (vi ? "Đang kiểm tra…" : "Checking…") : (vi ? "Kiểm tra kết nối mô hình chat" : "Check chat model connection")}
      </button>
      {health && <p role="status">
        {health.available ? (vi ? "Đã tìm thấy mô hình " : "Model found ") + health.model
          : health.reachable ? (vi ? "Máy chủ đang chạy, mô hình chưa có sẵn." : "Server reachable. The model is unavailable.")
          : (vi ? "Chưa kết nối được máy chủ mô hình." : "Could not reach the model server.")} · {elapsed} ms
      </p>}
      {error && <p role="alert" className="upgrade-error">{error}</p>}
    </section>
  );
}
