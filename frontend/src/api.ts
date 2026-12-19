export type Role = "admin" | "researcher" | "doctor";
export type Status = "generating" | "failed" | "pending_researcher" | "pending_admin" | "approved" | "rejected";

export interface User {
  id: number; name: string; email: string; role: Role; specialty_id: number | null;
  specialty: string | null; title: string; research_interests: string; active: boolean;
  pending_approval: boolean; has_password: boolean; email_notifications: boolean; last_login_at: string | null;
}
export interface Specialty {
  id: number; name: string; description: string; search_query: string; active: boolean; doctor_count: number;
}
export interface Review {
  id: number; reviewer: string; role: Role; decision: string; comment: string;
  from_status: Status; to_status: Status; created_at: string;
}
export interface Pico { population: string; intervention_or_exposure: string; comparison: string; outcomes: string }
export interface Item {
  type: "digest" | "gap" | "idea" | "proposal"; id: number; status: Status; error: string | null;
  title: string; specialty: string; created_at: string; reviews?: Review[];
  [key: string]: any;
}
export interface Run {
  id: number; specialty_id: number; specialty: string; period: string; status: string; activity: string | null;
  error: string | null; source_errors: string[]; created_at: string; article_count: number;
  digest_status: Status | null; gap_count: number; idea_count: number; approved_ideas: number;
  digest?: Item | null; gaps?: Item[]; articles?: any[];
}

let token: string | null = localStorage.getItem("token");
let onUnauthorized: () => void = () => {};
export const setToken = (t: string | null) => {
  token = t;
  t === null ? localStorage.removeItem("token") : localStorage.setItem("token", t);
};
export const hasToken = () => token !== null;
/** Called when the server says the session is no longer valid (expired, signed out, password reset). */
export const setOnUnauthorized = (fn: () => void) => { onUnauthorized = fn; };

export async function api<T = any>(path: string, opts: { method?: string; body?: unknown } = {}): Promise<T> {
  const res = await fetch(`/api${path}`, {
    method: opts.method ?? (opts.body !== undefined ? "POST" : "GET"),
    headers: { "Content-Type": "application/json", ...(token ? { Authorization: `Bearer ${token}` } : {}) },
    body: opts.body === undefined ? undefined : JSON.stringify(opts.body),
  });
  if (res.status === 401 && token) {
    setToken(null);
    onUnauthorized();
  }
  if (!res.ok) {
    let msg = res.statusText;
    try { msg = (await res.json()).detail ?? msg; } catch { /* not JSON */ }
    throw new Error(typeof msg === "string" ? msg : JSON.stringify(msg));
  }
  return res.json();
}

export const STATUS_LABEL: Record<string, string> = {
  generating: "AI generating", failed: "Generation failed", pending_researcher: "Awaiting researcher",
  pending_admin: "Awaiting admin", approved: "Approved", rejected: "Rejected",
  pending: "Awaiting response", accepted: "Accepted", declined: "Declined",
  delivered: "Proposal delivered", in_preparation: "Proposal in preparation",
  running: "Running", awaiting_review: "In review", completed: "Completed",
};
export const TYPE_LABEL = { digest: "Literature update", gap: "Research gap", idea: "Research idea", proposal: "Proposal" };
export const STUDY_LABEL: Record<string, string> = { original_article: "Original article", meta_analysis: "Meta-analysis" };
