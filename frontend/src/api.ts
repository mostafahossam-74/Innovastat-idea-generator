export type Role = "admin" | "coordinator" | "supervisor" | "client";

export interface Subscription {
  status: "incomplete" | "active" | "past_due" | "canceled"; plan_id: number | null; plan: string | null;
  interval: string | null; current_period_end: string | null; cancel_at_period_end: boolean; by_card: boolean;
}
export interface User {
  id: number; name: string; email: string; role: Role; title: string; research_interests: string; active: boolean;
  has_password: boolean; email_notifications: boolean; last_login_at: string | null;
  // clients only
  specialty_ids?: number[]; specialties?: string[]; report_frequency?: string; next_report_at?: string | null;
  subscription?: Subscription | null;
}
export interface Specialty {
  id: number; name: string; full_name: string; parent_id: number | null; description: string; search_query: string;
  guideline_sources: string; datasets: string; coordinator_id: number | null; coordinator: string | null;
  active: boolean; clients: number;
}
export interface Plan {
  id: number; name: string; interval: string; price_cents: number; currency: string; stripe_price_id: string; active: boolean;
}
export interface Pico { population: string; intervention_or_exposure: string; comparison: string; outcomes: string }
/** Briefings, proposals, ideas, runs and projects, as the API returns them. */
export type Item = Record<string, any>;

import { DEMO, demoApi } from "./demo";

// Storage can be unavailable (private mode, embedded pages); the session then lasts until the page closes.
const store = { get: () => { try { return localStorage.getItem("token"); } catch { return null; } },
  set: (t: string | null) => { try { t === null ? localStorage.removeItem("token") : localStorage.setItem("token", t); } catch { /* keep in memory */ } } };
let token: string | null = DEMO ? null : store.get();
let onUnauthorized: () => void = () => {};
export const setToken = (t: string | null) => {
  token = t;
  if (!DEMO) store.set(t);
};
export const hasToken = () => token !== null;
/** Called when the server says the session is no longer valid (expired, signed out, password reset). */
export const setOnUnauthorized = (fn: () => void) => { onUnauthorized = fn; };

export async function api<T = any>(path: string, opts: { method?: string; body?: unknown } = {}): Promise<T> {
  if (DEMO) return demoApi(path, opts);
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
  generating: "Agent writing", failed: "Generation failed", pending_coordinator: "With coordinator",
  pending_supervisor: "With supervisor", approved: "Approved, in next report", sent: "Sent to client",
  accepted: "Accepted by client", declined: "Declined", changes_requested: "Client asked for changes",
  rejected: "Rejected", running: "Agent working", ready: "Ready", done: "Done",
  active: "Active", incomplete: "Not started", past_due: "Payment overdue", canceled: "Ended",
};
/** How a client sees the status of a proposal sent to them. */
export const CLIENT_STATUS: Record<string, string> = {
  sent: "Waiting for your answer", accepted: "You accepted", declined: "You declined", changes_requested: "Changes requested",
};
/** Same keys as backend/app/studies.py. */
export const STUDY_LABEL: Record<string, string> = {
  meta_analysis: "Systematic review and meta-analysis",
  systematic_review: "Systematic review",
  scoping_review: "Scoping review",
  narrative_review: "Narrative review",
  retrospective_cohort: "Retrospective cohort",
  prospective_cohort: "Prospective cohort",
  case_control: "Case-control study",
  cross_sectional: "Cross-sectional study",
  survey: "Survey study",
  case_report: "Case report",
  case_series: "Case series",
  secondary_data_analysis: "Public dataset or registry analysis",
  randomized_trial: "Randomized trial",
  non_randomized_trial: "Non-randomized or pilot trial",
  diagnostic_accuracy: "Diagnostic accuracy study",
  prediction_model: "Prediction model study",
  health_economics: "Health economic evaluation",
  qualitative: "Qualitative study",
  mixed_methods: "Mixed-methods study",
  quality_improvement: "Quality improvement or audit",
  other: "Other",
};
export const DATA_LABEL: Record<string, string> = {
  published_literature: "Published literature",
  client_institution: "Existing records at the researcher's institution",
  new_data_collection: "New data the researcher collects",
  public_dataset: "Public dataset or registry",
  mixed: "A mix of sources",
};
export const FREQUENCY_LABEL: Record<string, string> = { biweekly: "Every 2 weeks", monthly: "Every month", bimonthly: "Every 2 months" };
export const ROLE_LABEL: Record<string, string> = { admin: "Administrator", coordinator: "Project coordinator", supervisor: "Supervisor", client: "Client" };
export const STAGE_LABEL: Record<string, string> = {
  accepted: "Accepted", protocol: "Protocol", ethics_approval: "Ethics approval", data_collection: "Data collection",
  analysis: "Analysis", manuscript_writing: "Manuscript writing", submitted: "Submitted", under_review: "Under review",
  published: "Published",
};
export const STAGES = Object.keys(STAGE_LABEL);

export const date = (iso?: string | null) => (iso ? new Date(iso).toLocaleDateString(undefined, { year: "numeric", month: "short", day: "numeric" }) : "");
export const price = (p: { price_cents: number; currency: string; interval: string }) =>
  p.price_cents > 0 ? `${(p.price_cents / 100).toLocaleString(undefined, { style: "currency", currency: p.currency.toUpperCase() })} / ${p.interval}` : `Billed per ${p.interval}`;
