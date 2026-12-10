import type { ResearchResult, Candidate, SplitPreviewResult } from "./research";
const API = process.env.NEXT_PUBLIC_API_BASE_URL ?? "";

export function getToken(): string | null {
  if (typeof window === "undefined") return null;
  const match = document.cookie.match(new RegExp("(^| )session_token=([^;]+)"));
  return match ? match[2] : null;
}

export function setToken(token: string | null) {
  if (typeof window === "undefined") return;
  const secure = window.location.protocol === "https:" ? "; Secure" : "";
  if (token) {
    // Secure session cookie - strictly not stored in localStorage
    document.cookie = `session_token=${token}; path=/; max-age=604800; SameSite=Lax${secure}`;
  } else {
    document.cookie = `session_token=; path=/; max-age=0; expires=Thu, 01 Jan 1970 00:00:00 GMT${secure}`;
  }
}

export function saveRepoShareToken(repoId: string, token: string | null) {
  if (typeof window === "undefined" || !repoId) return;
  try {
    if (token) {
      sessionStorage.setItem(`arch_share_${repoId}`, token);
    } else {
      sessionStorage.removeItem(`arch_share_${repoId}`);
    }
  } catch {}
}

export function getShareTokenForPath(path: string): string | null {
  if (typeof window === "undefined") return null;
  try {
    const params = new URLSearchParams(window.location.search);
    const fromQuery = params.get("share")?.trim();
    const m = path.match(/^\/api\/(?:repos|research\/deep-audit)\/([^/?]+)/);
    const repoId = m?.[1] ? decodeURIComponent(m[1]) : "";
    if (fromQuery) {
      if (repoId) {
        sessionStorage.setItem(`arch_share_${repoId}`, fromQuery);
      }
      return fromQuery;
    }
    if (repoId) {
      return sessionStorage.getItem(`arch_share_${repoId}`);
    }
  } catch {}
  return null;
}

export interface Snapshot {
  id: string;
  commit_sha: string;
  branch?: string | null;
  status?: string;
  file_count: number;
  symbol_count: number;
  dependency_count: number;
  chunk_count: number;
  pr_count?: number;
  created_at?: string;
}

export interface Repo {
  id: string;
  owner: string;
  name: string;
  display_name?: string | null;
  canonical_url: string;
  status: string;
  primary_language?: string | null;
  tags?: string[];
  is_owner?: boolean;
  is_shared_view?: boolean;
  share_enabled?: boolean;
  share_token?: string | null;
  deleted_at?: string | null;
  purge_at?: string | null;
  days_remaining?: number | null;
  created_at?: string;
  active_job?: JobInfo | null;
  snapshot_history?: Snapshot[];
  snapshot?: Snapshot | null;
}

export interface JobInfo {
  id: string;
  repository_id: string;
  requested_ref?: string | null;
  status: "queued" | "running" | "completed" | "failed" | "cancelled";
  phase: string;
  progress: number;
  files_processed?: number;
  files_total?: number;
  current_file?: string | null;
  logs?: string[];
  cancelled_mode?: "keep" | "abort" | null;
  queue_position?: number | null;
  estimated_wait_seconds?: number | null;
  elapsed_seconds?: number;
  snapshot_id?: string | null;
  pr_status?: string | null;
  pr_count?: number;
  skipped_files_json?: string | null;
  error?: string | null;
  created_at: string;
  updated_at: string;
}

export interface CodeFileInfo {
  id: string;
  path: string;
  language: string;
  size_bytes: number;
  line_count: number;
  content_hash: string;
}

export interface FileDetail {
  path: string;
  language: string;
  content: string;
  line_count: number;
  commit_sha: string;
}

export interface EvidenceItem {
  path: string;
  line_start: number;
  line_end: number;
  commit_sha: string;
  github_url: string;
  score: number;
  symbol_name?: string | null;
}

export interface AskResult {
  answer: string;
  grounded: boolean;
  evidence: EvidenceItem[];
  warnings?: string[];
}

export interface CodeEdit { before: string; after: string; content: string; patch: string; validation: string; commit_sha: string; path: string }

export interface SourceLocation {
  path: string;
  commit_sha: string;
  line_start?: number | null;
  line_end?: number | null;
}

export interface TimelineCommit {
  additions: number | null;
  deletions: number | null;
  sha: string;
  short_sha: string;
  author_name: string;
  message: string;
  committed_at: string | null;
}

export interface Contributor {
  name: string;
  commits: number;
  additions: number;
  deletions: number;
  first_commit: string | null;
  last_commit: string | null;
}

export interface SummaryPillar {
  id: string;
  title: string;
  files_read: number;
  files_total: number;
  coverage_pct: number;
  extracted_count: number;
  evidence_count: number;
  highlights: Array<{ label: string; path: string; line: number }>;
  low_coverage_warning: boolean;
  skipped_files: Array<{ path: string; reason: string }>;
}

export interface RepoSummary {
  summary: string;
  analyzed_at?: string | null;
  app_kind?: string;
  app_kind_label?: string;
  what_it_does?: string;
  purpose_source?: string | null;
  kpi?: {
    total_files: number;
    files_read: number;
    symbols: number;
    endpoints: number;
    dependencies: number;
    commits: number;
    contributors: number;
  };
  project_profile?: {
    topic: string;
    purpose: string;
    audience: string;
    problem_solved: string;
  };
  feature_cards?: Array<{ title: string; desc: string; path: string; line: number }>;
  architecture_layers?: Array<{ id: string; label: string; count: number; samples: string[] }>;
  four_pillars?: SummaryPillar[];
  git_timeline?: Array<{ date: string; commits: number }>;
  main_features?: string[];
  domain_capabilities?: Array<{ id: string; title: string; desc?: string; files: string[]; count: number }>;
  ui_pages?: Array<{ route: string; file_path: string }>;
  api_endpoints?: string[];
  previous_work?: Array<{ name: string; commits: number; latest_msg: string }>;
  ai_generated: boolean;
  technologies: string[];
  tech_categories?: {
    frontend?: string[];
    mobile_desktop?: string[];
    backend?: string[];
    database?: string[];
    devops_testing?: string[];
  };
  package_deps?: string[];
  languages: Array<{ name: string; files: number; percent?: number }>;
  directories: Array<{ name: string; files: number }>;
  key_files: string[];
  code_insights?: {
    has_readme: boolean;
    directory_roles: Array<{ name: string; files: number; role: string; sample: string; sub_dirs?: string[] }>;
    run_hints: Array<{ label: string; command: string; file: string }>;
    entrypoints: Array<{ path: string; label: string; language: string }>;
    key_modules: Array<{ path: string; symbols: number; lines: number; top_symbols: string[] }>;
    readme_original?: string | null;
  };
}

export interface DeepAuditResult {
  repository_id: string;
  repo_name: string;
  display_name: string;
  commit_sha: string;
  branch: string;
  health_score: number;
  grade: "A" | "B" | "C" | "D" | string;
  metrics: {
    files: number;
    code_files: number;
    total_lines: number;
    avg_lines_per_file: number;
    symbols: number;
    dependencies: number;
    coupling_density: number;
    test_files: number;
    test_ratio_pct: number;
    doc_files: number;
    has_readme: boolean;
    findings_count: number;
    commits_analyzed: number;
    contributors: number;
  };
  dimensions: Array<{ id: string; label: string; score: number; detail: string }>;
  bus_factor: {
    risk: string;
    contributors: number;
    top_author: string | null;
    top_author_pct: number;
    top_authors: Array<{ name: string; commits: number }>;
  };
  hotspots: Array<{
    path: string;
    language: string;
    lines: number;
    symbols: number;
    fan_in: number;
    fan_out: number;
    risk_score: number;
    risk_level: "high" | "medium" | "low" | string;
  }>;
  god_files: Array<{ path: string; lines: number; symbols: number; fan_in: number; fan_out: number }>;
  circular_dependencies: string[][];
  recommendations: Array<{ priority: string; title: string; detail: string; path?: string | null }>;
}

export interface UIPreviewPage {
  route: string;
  title: string;
  file_path: string;
  language: string;
  purpose?: string;
  headings: string[];
  buttons: string[];
  inputs: string[];
  links: string[];
  api_calls: string[];
  layout_blocks: {
    nav: boolean;
    hero: boolean;
    form: boolean;
    table_or_metrics: boolean;
    visual_or_chart: boolean;
  };
}

export interface UIPreviewData {
  repo_name: string;
  app_type: "web" | "api" | "library" | string;
  app_type_label: string;
  live_html?: string | null;
  live_html_path?: string | null;
  pages: UIPreviewPage[];
}

export interface GraphNode {
  id: string;
  label: string;
  path: string;
}

export interface GraphEdge {
  id: string;
  source: string;
  target: string;
  kind: string;
  evidence_type: string;
  confidence: number;
}

export interface GraphData {
  all_paths: string[];
  snapshot_sha: string;
  nodes: GraphNode[];
  edges: GraphEdge[];
}

export interface ImpactResult {
  target_path: string;
  max_depth: number;
  affected: string[];
  paths: Array<{
    affected_path: string;
    depth: number;
    path: string[];
  }>;
}

export interface UserAccount {
  provider: string;
  provider_account_id: string;
  created_at?: string | null;
}

export interface UserProfile {
  user_id: string;
  email: string;
  name?: string | null;
  avatar_url?: string | null;
  preferred_locale?: string;
  created_at?: string | null;
  tenant_id?: string | null;
  workspace_name?: string | null;
  role?: string;
  accounts?: UserAccount[];
  github_installations_count?: number;
}

export interface AuthSessionInfo {
  id: string;
  issued_at: string;
  expires_at: string;
  user_agent?: string | null;
  ip_address?: string | null;
  is_current: boolean;
}

export interface AuditEvent {
  id: string;
  event: string;
  provider?: string | null;
  success: boolean;
  ip_address?: string | null;
  detail?: string | null;
  created_at: string;
}

export interface FindingItem {
  excerpt: string[];
  commit_sha: string;
  id: string;
  kind: string;
  severity: "info" | "medium" | "high";
  title: string;
  description: string;
  evidence_path?: string | null;
  line_start?: number | null;
  line_end?: number | null;
  meta: Record<string, any>;
}

export interface OnboardingStep {
  step: number;
  role: string;
  path: string;
  line_start: number;
  why_read: string;
  key_symbols: string[];
  fan_in: number;
}

export interface OnboardingEnvVar {
  name: string;
  is_secret: boolean;
  required: boolean;
  default_hint: string;
  references: Array<{ path: string; line: number }>;
}

export interface OnboardingCommand {
  category: string;
  label: string;
  command: string;
  source_path: string;
  line: number;
}

export interface OnboardingPack {
  commit_sha: string;
  reading_steps: OnboardingStep[];
  env_vars: OnboardingEnvVar[];
  commands: OnboardingCommand[];
}

export interface SecurityFindingItem {
  id: string;
  kind: string;
  severity: "critical" | "high" | "medium" | "low";
  cwe: string;
  title: string;
  description: string;
  fix_guide: string;
  path: string;
  line_start: number;
  line_end: number;
  snippet: string;
  is_test: boolean;
}

export interface SecurityAuditPack {
  commit_sha: string;
  security_score: number;
  grade: "A" | "B" | "C" | "D";
  counts: {
    critical: number;
    high: number;
    medium: number;
    low: number;
    total: number;
  };
  findings: SecurityFindingItem[];
}

export interface E2EFlowItem {
  id: string;
  methods: string[];
  route: string;
  norm_route: string;
  verified: "full_stack" | "frontend_api" | "backend_db" | "api_only";
  frontend: {
    path: string;
    line_start: number;
    line_end: number;
    snippet: string;
  } | null;
  backend: {
    path: string;
    handler: string;
    line_start: number;
    line_end: number;
  };
  data_models: Array<{
    name: string;
    path: string;
    line_start: number;
  }>;
}

export interface E2EFlowPack {
  commit_sha: string;
  summary: {
    total_routes: number;
    matched_frontend_calls: number;
    db_linked_routes: number;
    cross_layer_edges_count: number;
  };
  cross_layer_edges: Array<{ source: string; target: string; kind: string }>;
  flows: E2EFlowItem[];
}

export interface AITaskResult {
  task: "onboarding_guide" | "security_explain" | "flow_explain" | "impact_explain";
  answer: string;
  grounded: boolean;
  mode: "trained_llm" | "evidence_fallback";
  model: string;
  grounding?: {
    score: number;
    verified_claims: number;
    total_claims: number;
    claims: Array<{
      text: string;
      citations: number[];
      status: "verified" | "unverified";
      missing: string[];
    }>;
  };
  evidence: Array<{
    path: string;
    line_start: number;
    line_end: number;
    commit_sha: string;
    github_url: string;
  }>;
}

export interface DocsDriftItem {
  id: string;
  kind: "route_missing_in_code" | "file_missing_in_code" | "env_not_in_code" | "undocumented_in_docs";
  severity: "high" | "medium" | "low";
  doc_path: string;
  doc_line: number;
  claim: string;
  code_path?: string;
  code_line?: number;
  detail: string;
}

export interface DocsDriftPack {
  commit_sha: string;
  has_docs: boolean;
  consistency_score: number;
  counts: { total_claims_checked: number; matched: number; drifts: number };
  doc_files: string[];
  drifts: DocsDriftItem[];
  notice: string;
}

export interface SnapshotDiffPack {
  base_sha: string;
  head_sha: string;
  summary: string;
  metrics: {
    files_delta: number;
    symbols_delta: number;
    dependencies_delta: number;
    base_security_score: number;
    head_security_score: number;
    security_score_delta: number;
  };
  files: {
    added: string[];
    removed: string[];
    modified: string[];
    unchanged_count: number;
  };
  routes: {
    added: Array<{ route: string; path: string }>;
    removed: Array<{ route: string; path: string }>;
  };
}

export interface CoveragePack {
  commit_sha: string;
  files_read: number;
  files_total: number;
  skipped_count: number;
  imports: {
    local_resolved: number;
    local_total: number;
    external_packages: number;
    dynamic_unverified: number;
    unresolved_samples: string[];
  };
  routes: {
    total: number;
    matched_frontend: number;
    db_linked: number;
  };
  languages: Array<{ language: string; files: number; ast_mode: string }>;
  limitations: string[];
}

export class ApiError extends Error {
  constructor(public readonly status: number, message: string) {
    super(message);
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const token = getToken();
  const shareTok = getShareTokenForPath(path);
  const res = await fetch(`${API}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...(shareTok ? { "X-Share-Token": shareTok } : {}),
      ...(init?.headers || {})
    },
    cache: "no-store"
  });

  if (!res.ok) {
    let message = `HTTP ${res.status}`;
    try {
      const body = await res.json();
      message = body.detail || message;
    } catch {}
    throw new ApiError(res.status, message);
  }

  return res.json();
}

export const api = {
  repos: (includeTrash = false) =>
    request<Repo[]>(`/api/repos${includeTrash ? "?include_trash=true" : ""}`),

  createRepo: (url: string, branch?: string) =>
    request<Repo>("/api/repos", {
      method: "POST",
      body: JSON.stringify({ url, branch: branch || null })
    }),

  deleteRepo: (id: string) =>
    request<{ status: string; id: string; retention_days?: number }>(`/api/repos/${id}`, {
      method: "DELETE"
    }),

  restoreRepo: (id: string) =>
    request<{ status: string; id: string }>(`/api/repos/${id}/restore`, {
      method: "POST"
    }),

  permanentDeleteRepo: (id: string) =>
    request<{ status: string; id: string }>(`/api/repos/${id}/permanent`, {
      method: "DELETE"
    }),

  emptyTrash: () =>
    request<{ status: string; purged_count: number }>("/api/repos/trash/empty", {
      method: "DELETE"
    }),

  updateRepoTags: (id: string, tags: string[]) =>
    request<{ id: string; tags: string[] }>(`/api/repos/${id}/tags`, {
      method: "PATCH",
      body: JSON.stringify({ tags })
    }),

  resumeRepo: (id: string) =>
    request<JobInfo>(`/api/repos/${id}/resume`, {
      method: "POST"
    }),

  cancelJob: (jobId: string, mode: "keep" | "abort") =>
    request<JobInfo>(`/api/jobs/${jobId}/cancel`, {
      method: "POST",
      body: JSON.stringify({ mode })
    }),

  repo: (id: string) => request<Repo>(`/api/repos/${id}`),

  sync: (id: string, ref?: string) =>
    request<JobInfo>(`/api/repos/${id}/sync`, {
      method: "POST",
      body: JSON.stringify({ ref: ref ?? null })
    }),

  job: (id: string) => request<JobInfo>(`/api/jobs/${id}`),

  async files(id: string, sha: string) {
    const files: CodeFileInfo[] = [];
    const limit = 1000;
    for (;;) {
      const query = new URLSearchParams({commit_sha:sha, limit:String(limit), offset:String(files.length)});
      const page = await request<CodeFileInfo[]>(`/api/repos/${id}/files?${query}`);
      files.push(...page);
      if (page.length < limit) return files;
    }
  },

  file: (id: string, path: string, sha?: string) =>
    request<FileDetail>(`/api/repos/${id}/file?${new URLSearchParams({ path, ...(sha ? { commit_sha: sha } : {}) })}`),

  ask: (
    id: string,
    question: string,
    history?: Array<{ role: "user" | "assistant"; content: string }>
  ) =>
    request<AskResult>(`/api/repos/${id}/questions`, {
      method: "POST",
      body: JSON.stringify({ question, top_k: 5, history: history || [] })
    }),

  inspectSelection: (id: string, data: {path: string; commit_sha: string; line_start: number; line_end: number; instruction: string}) => request<AskResult>(`/api/repos/${id}/inspect-selection`, {method: "POST", body: JSON.stringify(data)}),

  codeEdit: (id: string, data: {path: string; commit_sha: string; line_start: number; line_end: number; instruction?: string; replacement?: string}) => request<CodeEdit>(`/api/repos/${id}/code-edit`, {method: "POST", body: JSON.stringify(data)}),

  timeline: (id: string, limit = 200) => request<TimelineCommit[]>(`/api/repos/${id}/timeline?limit=${limit}`),

  contributors: (id: string) => request<Contributor[]>(`/api/repos/${id}/contributors`),

  branches: (id: string) => request<{ branches: string[]; canonical_url: string }>(`/api/repos/${id}/branches`),

  exportDocx: (id: string) => `${API}/api/repos/${id}/export/report.docx`,

  reportPreview: (id: string, template: string, sections: string[]) =>
    request<{
      filename_base: string;
      repo_name: string;
      template_label: string;
      generated_at: string;
      sections: Array<{ key: string; title: string; paragraphs: string[] }>;
    }>(`/api/repos/${id}/export/preview?${new URLSearchParams({ template, ...(sections.length ? { sections: sections.join(",") } : {}) })}`),

  reportDownloadUrl: (id: string, format: "docx" | "pdf" | "md", template: string, sections: string[]) =>
    `${API}/api/repos/${id}/export/report?${new URLSearchParams({ format, template, ...(sections.length ? { sections: sections.join(",") } : {}) })}`,

  summary: (id: string, lang = "vi", sha?: string) => request<RepoSummary>(`/api/repos/${id}/summary?lang=${encodeURIComponent(lang)}${sha ? "&commit_sha=" + encodeURIComponent(sha) : ""}`),

  async downloadEditedZip(id: string, edits: Record<string, string>, repoName = "project") {
    const token = getToken();
    const res = await fetch(`${API}/api/repos/${id}/export/edited.zip`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
      body: JSON.stringify({ edits }),
    });
    if (!res.ok) {
      let msg = `HTTP ${res.status}`;
      try {
        const body = await res.json();
        msg = body.detail || msg;
      } catch {}
      throw new ApiError(res.status, msg);
    }
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${repoName}-edited.zip`;
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 1500);
  },

  llmStatus: () => request<{ provider?: string; configured: boolean; base_url: string; model: string; masked_key: string }>("/api/llm/status"),

  chatHistory: (projectId: string) =>
    request<{
      project_id: string;
      messages: Array<{
        id: string;
        role: "user" | "assistant";
        intent?: string;
        content: string;
        evidence?: EvidenceItem[];
        created_at?: string | null;
      }>;
    }>(`/api/chat/history/${encodeURIComponent(projectId)}`),

  clearChatHistory: (projectId: string) =>
    request<{ status: string; project_id: string }>(`/api/chat/history/${encodeURIComponent(projectId)}`, {
      method: "DELETE",
    }),

  uploadZipRepo: async (
    file: File | Blob,
    opts?: { filename?: string; projectName?: string; sourceMode?: "zip" | "folder" | "snippet" }
  ): Promise<{ repository_id: string; job_id: string; file_count: number; symbol_count: number; dependency_count?: number }> => {
    const token = getToken();
    const fname = opts?.filename || (file instanceof File ? file.name : "uploaded-project.zip");
    const res = await fetch(`${API}/api/repos/upload-zip`, {
      method: "POST",
      headers: {
        "Content-Type": "application/octet-stream",
        "X-Filename": encodeURIComponent(fname),
        ...(opts?.projectName ? { "X-Project-Name": encodeURIComponent(opts.projectName) } : {}),
        ...(opts?.sourceMode ? { "X-Source-Mode": opts.sourceMode } : {}),
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
      body: file,
    });
    if (!res.ok) {
      let message = `HTTP ${res.status}`;
      try {
        const body = await res.json();
        message = body.detail || message;
      } catch {}
      throw new ApiError(res.status, message);
    }
    return res.json();
  },

  deepAudit: (id: string, lang = "vi") =>
    request<DeepAuditResult>(`/api/research/deep-audit/${encodeURIComponent(id)}?lang=${encodeURIComponent(lang)}`),

  uiPreview: (id: string) => request<UIPreviewData>(`/api/repos/${id}/ui-preview`),

  configureLlm: (data: { base_url: string; api_key: string; model: string; test?: boolean }) =>
    request<{ status: string; configured: boolean; base_url: string; model: string; masked_key: string; reply?: string }>("/api/llm/config", {
      method: "POST",
      body: JSON.stringify(data),
    }),

  graph: (id: string, sha: string, focus = "") => request<GraphData>(`/api/repos/${id}/graph?${new URLSearchParams({ limit: "1000", commit_sha:sha, ...(focus ? { focus } : {}) })}`),

  impact: (id: string, target_path: string, depth = 2, commit_sha?:string) =>
    request<ImpactResult>(`/api/repos/${id}/impact`, {
      method: "POST",
      body: JSON.stringify({ target_path, depth, commit_sha })
    }),

  findings: (id: string) => request<FindingItem[]>(`/api/repos/${id}/findings`),

  authStatus: () => request<{
    auth_configured?: boolean;
    github_oauth_configured?: boolean;
    google_oauth_configured?: boolean;
    github_app_configured?: boolean;
    enabled?: boolean;
    allow_dev_login?: boolean;
    public_origin?: string;
    callback_urls?: { github: string; google: string };
    oauth_diagnostics?: {
      github_client_id_preview?: string;
      google_client_id_preview?: string;
      warnings?: string[];
    };
    required_configs?: string[];
    message?: string;
  }>("/api/auth/status"),

  oauthUrl: (provider: "github" | "google", opts?: { next?: string; mode?: "login" | "link" }) => {
    const origin = typeof window !== "undefined" ? window.location.origin : "";
    const params = new URLSearchParams();
    if (origin) {
      params.set("redirect_uri", `${origin}/api/auth/oauth/${provider}/callback`);
    }
    if (opts?.next) params.set("next", opts.next);
    if (opts?.mode) params.set("mode", opts.mode);
    const qs = params.toString() ? `?${params.toString()}` : "";
    return request<{ url: string; state?: string; redirect_uri?: string }>(`/api/auth/oauth/${provider}/url${qs}`);
  },

  authLoginUrl: `${API}/api/auth/oauth/github/url`,

  login: (email: string, password?: string) =>
    request<{ access_token: string; user: any }>("/api/auth/login", {
      method: "POST",
      body: JSON.stringify(password ? { email, password } : { email })
    }),

  register: (email: string, name?: string, password?: string) =>
    request<{ access_token: string; user: any }>("/api/auth/register", {
      method: "POST",
      body: JSON.stringify(password ? { email, name, password } : { email, name })
    }),

  createMagicLink: (email: string, name?: string) =>
    request<{ login_url: string; expires_in_seconds: number }>("/api/auth/magic-link", {
      method: "POST",
      body: JSON.stringify({ email, name })
    }),

  me: () => request<UserProfile>("/api/auth/me"),

  updateProfile: (data: { name?: string; email?: string; preferred_locale?: string }) =>
    request<{ status: string; user_id: string; name?: string; email?: string; preferred_locale?: string }>("/api/auth/me", {
      method: "PATCH",
      body: JSON.stringify(data),
    }),

  logout: () =>
    request<any>("/api/auth/logout", {
      method: "POST"
    }),

  listSessions: () =>
    request<{ sessions: AuthSessionInfo[] }>("/api/auth/sessions"),

  revokeSession: (sessionId: string) =>
    request<{ status: string; session_id: string }>(`/api/auth/sessions/${sessionId}`, {
      method: "DELETE",
    }),

  auditLog: () =>
    request<{ events: AuditEvent[] }>("/api/auth/audit-log"),

  researchCandidates: (id: string, sha: string, name: string, taskFocus?: "code_and_description" | "multi_task") =>
    request<ResearchResult>(
      `/api/research/${encodeURIComponent(id)}/candidates?${new URLSearchParams({
        commit_sha: sha,
        project_name: name,
        ...(taskFocus ? { task_focus: taskFocus } : {}),
      })}`
    ),
  researchSplitPreview: (rows: Candidate[]) =>
    request<SplitPreviewResult>("/api/research/split-preview", { method: "POST", body: JSON.stringify({ rows }) }),
  enableShare: (id: string, rotate = false) =>
    request<{ repo_id: string; share_enabled: boolean; share_token: string }>(
      `/api/repos/${encodeURIComponent(id)}/share${rotate ? "?rotate=true" : ""}`,
      { method: "POST" }
    ),
  revokeShare: (id: string) =>
    request<{ repo_id: string; share_enabled: boolean }>(`/api/repos/${encodeURIComponent(id)}/share`, {
      method: "DELETE",
    }),
  onboarding: (id: string, lang = "vi", sha?: string) =>
    request<OnboardingPack>(
      `/api/repos/${encodeURIComponent(id)}/onboarding?lang=${encodeURIComponent(lang)}${sha ? "&commit_sha=" + encodeURIComponent(sha) : ""}`
    ),
  securityAudit: (id: string, lang = "vi", sha?: string) =>
    request<SecurityAuditPack>(
      `/api/repos/${encodeURIComponent(id)}/security-audit?lang=${encodeURIComponent(lang)}${sha ? "&commit_sha=" + encodeURIComponent(sha) : ""}`
    ),
  e2eFlows: (id: string, sha?: string) =>
    request<E2EFlowPack>(
      `/api/repos/${encodeURIComponent(id)}/e2e-flows${sha ? "?commit_sha=" + encodeURIComponent(sha) : ""}`
    ),
  aiTask: (
    id: string,
    data: {
      task: "onboarding_guide" | "security_explain" | "flow_explain" | "impact_explain";
      target_path?: string;
      line_start?: number;
      line_end?: number;
      finding_title?: string;
      finding_kind?: string;
      route?: string;
      lang?: string;
      commit_sha?: string;
    }
  ) =>
    request<AITaskResult>(`/api/repos/${encodeURIComponent(id)}/ai-task`, {
      method: "POST",
      body: JSON.stringify(data),
    }),
  docsDrift: (id: string, lang = "vi", sha?: string) =>
    request<DocsDriftPack>(
      `/api/repos/${encodeURIComponent(id)}/docs-drift?lang=${encodeURIComponent(lang)}${sha ? "&commit_sha=" + encodeURIComponent(sha) : ""}`
    ),
  snapshotDiff: (id: string, baseSha?: string, headSha?: string, lang = "vi") =>
    request<SnapshotDiffPack>(
      `/api/repos/${encodeURIComponent(id)}/snapshot-diff?${new URLSearchParams({
        lang,
        ...(baseSha ? { base_sha: baseSha } : {}),
        ...(headSha ? { head_sha: headSha } : {}),
      })}`
    ),
  coverage: (id: string, lang = "vi", sha?: string) =>
    request<CoveragePack>(
      `/api/repos/${encodeURIComponent(id)}/coverage?lang=${encodeURIComponent(lang)}${sha ? "&commit_sha=" + encodeURIComponent(sha) : ""}`
    ),
  erd: (id: string, lang = "vi", sha?: string) =>
    request<ErdPack>(
      `/api/repos/${encodeURIComponent(id)}/erd?lang=${encodeURIComponent(lang)}${sha ? "&commit_sha=" + encodeURIComponent(sha) : ""}`
    ),
  featureEvidence: (id: string, sha: string) =>
    request<{ commit_sha: string; files_scanned: number; truncated: boolean; scope: string; routes: Array<{ path: string; route: string; methods: string[]; handler: string; line_start: number; line_end: number; handler_line_start: number; handler_line_end: number; evidence_type: string; journey?: Array<{ stage: string; path: string; symbol?: string; line?: number; verified: string }> }> }>(`/api/repos/${encodeURIComponent(id)}/feature-evidence?commit_sha=${encodeURIComponent(sha)}`),
  llmHealth: () =>
    request<{ available: boolean; reachable: boolean; provider?: string; model?: string; models?: string[]; model_available?: boolean; error?: string }>("/api/llm/health"),
  listNotes: (id: string) =>
    request<Array<{ id: string; commit_sha: string; path: string; line_start: number; line_end: number; snippet: string; url: string; note: string; created_at?: string | null }>>(`/api/repos/${encodeURIComponent(id)}/notes`),
  createNote: (id: string, data: { commit_sha: string; path: string; line_start: number; line_end: number; note: string }) =>
    request<{ id: string; commit_sha: string; path: string; line_start: number; line_end: number; snippet: string; url: string; note: string; created_at?: string | null }>(`/api/repos/${encodeURIComponent(id)}/notes`, { method: "POST", body: JSON.stringify(data) }),
  deleteNote: (id: string, noteId: string) =>
    request<{ status: string; id: string }>(`/api/repos/${encodeURIComponent(id)}/notes/${encodeURIComponent(noteId)}`, { method: "DELETE" }),
};

export interface ErdColumn {
  name: string;
  type: string;
  is_pk: boolean;
  is_fk: boolean;
  fk_target?: string;
  nullable?: boolean;
}

export interface ErdTable {
  id: string;
  name: string;
  group: "auth" | "core" | "transaction" | "system" | string;
  group_label: string;
  source_kind: string;
  path: string;
  line_start: number;
  columns: ErdColumn[];
  degree: number;
}

export interface ErdRelation {
  id: string;
  from_table: string;
  from_column: string;
  to_table: string;
  to_column: string;
  cardinality: string;
  path: string;
  line_start: number;
}

export interface ErdPack {
  commit_sha: string;
  has_schema: boolean;
  tables: ErdTable[];
  relations: ErdRelation[];
  mermaid: string;
  stats: {
    table_count: number;
    relation_count: number;
    source_kinds: string[];
    isolated_tables: number;
  };
  notice: string;
}

export type FeatureEvidence = Awaited<ReturnType<typeof api.featureEvidence>>;
