import type { SourceLocation } from "./api";

const site = { home: "/#analyze", guide: "/guide#guide-steps-heading", library: "/library",
  research: "/research", profile: "/profile", login: "/login" } as const;
const workspace = { code: "code", overview: "overview", features: "features", architecture: "architecture", reading: "reading", dependencies: "dependencies",
  timeline: "timeline", findings: "findings", discovery: "discovery", handoff: "handoff", report: "report",
  erd: "erd", security: "security", ai: "ai" } as const;

export type ChatNavigation =
  | { kind: "source"; repositoryId: string; source: SourceLocation }
  | { kind: "page"; href: string; tab?: keyof typeof workspace; actionTarget?: string; repositoryId?: string };

export function chatNavigation(value: unknown, repoId?: string): ChatNavigation | undefined {
  if (!value || typeof value !== "object") return;
  const action = value as Record<string, unknown>;
  if (action.kind === "source" && repoId && action.repository_id === repoId
      && typeof action.path === "string" && action.path.length > 0 && action.path.length <= 512
      && !action.path.startsWith("/") && !action.path.includes("\\") && !action.path.split("/").includes("..")
      && typeof action.commit_sha === "string" && /^[a-f0-9]{40,64}$/i.test(action.commit_sha)
      && typeof action.line_start === "number" && Number.isSafeInteger(action.line_start) && action.line_start > 0
      && typeof action.line_end === "number" && Number.isSafeInteger(action.line_end)
      && action.line_end >= action.line_start && action.line_end - action.line_start < 200) {
    const comparePath = typeof action.compare_path === "string" && action.compare_path.length > 0 && action.compare_path.length <= 512
      && !action.compare_path.startsWith("/") && !action.compare_path.includes("\\") && !action.compare_path.split("/").includes("..")
      ? action.compare_path
      : undefined;
    return { kind: "source", repositoryId: repoId, source: {
      path: action.path, ...(comparePath ? { compare_path: comparePath } : {}), commit_sha: action.commit_sha, line_start: action.line_start, line_end: action.line_end,
    } };
  }
  if (action.kind !== "page" || typeof action.target !== "string") return;
  if (action.target === "history_back" && repoId) {
    return { kind: "page", actionTarget: "history_back", repositoryId: repoId, href: "/repos/" + encodeURIComponent(repoId) + "?tab=code" };
  }
  if (Object.hasOwn(site, action.target)) {
    return { kind: "page", href: site[action.target as keyof typeof site] };
  }
  if (action.repository_id != null && action.repository_id !== repoId) return;
  if (repoId && Object.hasOwn(workspace, action.target)) {
    const tab = action.target as keyof typeof workspace;
    return { kind: "page", tab, repositoryId: repoId,
      href: "/repos/" + encodeURIComponent(repoId) + "?tab=" + workspace[tab] };
  }
}

// Only a fresh, explicit server command can move the user. Never parse assistant text.
export function automaticNavigation(event: Record<string, unknown>, repoId?: string, sha?: string) {
  if (event.intent !== "website" || event.auto_navigate !== true) return;
  const action = chatNavigation(event.navigation_action, repoId);
  if (action?.kind === "source" && action.source.commit_sha !== sha) return;
  if (action?.kind === "page" && action.href === site.login) return;
  return action;
}

export function selectedLines(before: string, selected: string) {
  if (!selected.trim()) return;
  const first = before.split("\n").length;
  return { line_start: first, line_end: first + selected.replace(/\n$/, "").split("\n").length - 1 };
}
