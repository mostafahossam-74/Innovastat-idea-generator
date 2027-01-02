/**
 * In-browser stand-in for the API, used by the demo build (`npm run build:demo`).
 * It lets the client side of the site be shown without a server: sample data, kept in memory,
 * nothing sent anywhere. Only what a client can reach is implemented.
 */
import type { Item, User } from "./api";

export const DEMO = import.meta.env.VITE_DEMO === "1";

const ago = (days: number) => new Date(Date.now() - days * 864e5).toISOString();
const NOTE = "Sample content to show the format. It is not a real finding.";

const SPECIALTIES = [
  { id: 1, name: "Cardiology", parent_id: null }, { id: 2, name: "Heart failure", parent_id: 1 },
  { id: 3, name: "Interventional cardiology", parent_id: 1 }, { id: 4, name: "Endocrinology", parent_id: null },
  { id: 5, name: "Diabetes", parent_id: 4 }, { id: 6, name: "Oncology", parent_id: null },
];
const PLANS = [
  { id: 1, name: "Monthly", interval: "month", price_cents: 0, currency: "usd" },
  { id: 2, name: "Annual", interval: "year", price_cents: 0, currency: "usd" },
];

const sample = (): User => ({
  id: 1, name: "Dr. Omar Khalil", email: "omar@example.org", role: "client", title: "Consultant cardiologist",
  research_interests: "Heart failure in older adults, remote care", active: true, has_password: true,
  email_notifications: true, last_login_at: ago(0), specialty_ids: [1], specialties: ["Cardiology"],
  report_frequency: "monthly", next_report_at: ago(-19),
  subscription: { status: "active", plan_id: 1, plan: "Monthly", interval: "month", current_period_end: ago(-19),
    cancel_at_period_end: false, by_card: false },
});

const study = (title: string, journal: string, published: string, design: string) => ({
  source_id: "", url: "", title, journal, published, design,
  summary: "Sample summary: what the study did and its main finding, with the key numbers.",
  strengths: "Sample: randomised design, large sample, complete follow-up.",
  limitations: "Sample: few patients in the group of interest; short follow-up.",
});
const evidence = (topic: string) => ({
  current_evidence: NOTE + ` A synthesis of what is established and what is uncertain about ${topic}, across all published studies, with each statement cited.`,
  how_studies_were_analysed: "Which databases were searched, with what terms and dates, how many records were reviewed, and how the studies were compared and appraised.",
  how_gap_was_identified: "Which of this month's publications raised the question, and how the search of all earlier work showed that no study answers it. The gap is a gap in the whole literature, not only in one month's articles.",
  path_from_previous_studies: "Step by step: what each main study settled and what it left open, ending at the unanswered question.",
  how_idea_was_derived: "How this study follows from the gap and why this design was chosen.",
  what_this_study_adds: "What the study will contribute that no existing study provides.",
  key_studies: [study("Sample: landmark randomised trial", "Sample Journal of Medicine", "2021 Aug 27", "Randomised trial, 5,988 patients"),
    study("Sample: multicentre registry cohort", "Sample Heart Journal", "2023 Mar 09", "Cohort, 12,400 patients"),
    study("Sample: systematic review of earlier trials", "Sample Reviews", "2024 Nov 18", "Systematic review, 11 trials")],
});

const proposals: Item[] = [
  {
    id: 1, status: "sent", study_type: "retrospective_cohort", data_source: "client_institution", specialty: "Cardiology",
    sent_at: ago(2), client_comment: "", project_id: null, token: "sample-1",
    title: "Outcomes of SGLT2 inhibitors in adults over 80 with heart failure with preserved ejection fraction: a retrospective cohort study",
    content: {
      evidence_report: evidence("SGLT2 inhibitors in patients over 80"),
      objectives: ["Compare heart-failure admissions at 12 months between patients over 80 who started an SGLT2 inhibitor and those who did not.",
        "Describe kidney function, treatment discontinuation and death from any cause in both groups."],
      pico: { population: "Adults aged 80 or over with heart failure and ejection fraction of 50% or more",
        intervention_or_exposure: "SGLT2 inhibitor started during follow-up", comparison: "Usual care without an SGLT2 inhibitor",
        outcomes: "Heart-failure admission at 12 months; death from any cause; kidney function; treatment stopped for side effects" },
      background: NOTE + " Trials of SGLT2 inhibitors in heart failure with preserved ejection fraction enrolled few patients over 80, so benefit and risk in this group rest on small subgroups.",
      rationale_and_gap: "A cohort from routine care can show what happens in the patients those trials left out.",
      research_question: "In adults aged 80 and over with heart failure with preserved ejection fraction, is starting an SGLT2 inhibitor associated with fewer heart-failure admissions over 12 months than usual care?",
      study_design: "Single-centre retrospective cohort with propensity-score weighting to balance the groups on age, kidney function, diabetes and frailty markers.",
      population_and_eligibility: "All eligible patients seen in the cardiology service over the last five years. Excluded: dialysis, type 1 diabetes, follow-up under 30 days.",
      data_sources_or_search_strategy: "Hospital electronic records: diagnoses, echocardiography, prescriptions, laboratory results and admissions.",
      required_from_researcher: "Access to your hospital's records for about 300 eligible patients seen over the last five years, and approval from your ethics committee. Innovastat prepares the data sheet, the ethics submission and the analysis.",
      outcomes: "Primary: first heart-failure admission within 12 months. Secondary: death from any cause, change in eGFR, discontinuation.",
      sample_size_or_power: "About 300 patients, of whom roughly a third treated, would detect a hazard ratio of 0.6 with 80% power at an assumed 30% event rate.",
      statistical_analysis: "Time-to-event analysis with death as a competing risk; sensitivity analyses for early discontinuation and for unmeasured confounding.",
      risk_of_bias_and_quality: "Confounding by indication is the main risk, addressed by weighting and sensitivity analysis. Reported to the STROBE guideline.",
      ethics_and_registration: "Ethics committee approval with a waiver of consent for anonymised retrospective data.",
      expected_impact: "Evidence for prescribing decisions in a group that guidelines currently cover by extrapolation.",
      timeline: [{ phase: "Protocol and ethics", months: "1-2", activities: "Protocol, data sheet, ethics submission" },
        { phase: "Data extraction", months: "3-5", activities: "Extraction and cleaning" },
        { phase: "Analysis", months: "6-7", activities: "Main and sensitivity analyses" },
        { phase: "Manuscript", months: "8-9", activities: "Drafting, your review, submission" }],
      target_journals: ["A general cardiology journal", "A geriatric medicine journal"], references: [],
    },
  },
  {
    id: 2, status: "sent", study_type: "meta_analysis", data_source: "published_literature", specialty: "Cardiology",
    sent_at: ago(2), client_comment: "", project_id: null, token: "sample-2",
    title: "Remote monitoring after discharge for heart failure: a systematic review and meta-analysis of readmission outcomes",
    content: {
      evidence_report: evidence("remote monitoring after a heart-failure admission"),
      objectives: ["Estimate the effect of structured remote monitoring on readmission within 90 days.", "Compare telephone, app and device-based monitoring."],
      pico: { population: "Adults discharged after an admission for heart failure", intervention_or_exposure: "Structured remote monitoring",
        comparison: "Standard outpatient follow-up", outcomes: "All-cause and heart-failure readmission at 90 days; death; quality of life" },
      background: NOTE + " Trials of remote monitoring disagree, and they differ in what was monitored and how staff responded.",
      rationale_and_gap: "Pooling trials by type of monitoring can show which approach works.",
      research_question: "Does structured remote monitoring after a heart-failure admission reduce readmission within 90 days compared with standard follow-up?",
      study_design: "Systematic review of randomized trials with a random-effects meta-analysis and pre-planned subgroups by monitoring type.",
      population_and_eligibility: "Randomized trials in adults, follow-up of at least 90 days, any language.",
      data_sources_or_search_strategy: "PubMed, Embase, Cochrane CENTRAL and trial registries, from inception to the search date.",
      required_from_researcher: "Nothing beyond your time as lead author: about two hours a week to screen studies and review drafts. Innovastat runs the searches, the data extraction and the statistics.",
      outcomes: "Primary: all-cause readmission at 90 days. Secondary: heart-failure readmission, death, quality of life.",
      sample_size_or_power: "Not applicable to a review; the certainty of each pooled estimate is graded.",
      statistical_analysis: "Random-effects models, heterogeneity by I² and prediction intervals, subgroup analysis and meta-regression.",
      risk_of_bias_and_quality: "Cochrane RoB 2 for each trial and GRADE for each outcome. Reported to the PRISMA guideline.",
      ethics_and_registration: "No ethics approval needed. Protocol registered on PROSPERO before screening.",
      expected_impact: "A clear statement of which monitoring approach reduces readmissions, for services deciding what to fund.",
      timeline: [{ phase: "Protocol", months: "1", activities: "Protocol and registration" }, { phase: "Screening", months: "2-3", activities: "Screening and extraction" },
        { phase: "Analysis", months: "4", activities: "Meta-analysis" }, { phase: "Manuscript", months: "5-6", activities: "Drafting and submission" }],
      target_journals: ["A heart failure journal", "A digital health journal"], references: [],
    },
  },
  {
    id: 3, status: "accepted", study_type: "cross_sectional", data_source: "new_data_collection", specialty: "Cardiology",
    sent_at: ago(100), client_comment: "", project_id: 1, token: "",
    title: "Frailty and anticoagulation choices in atrial fibrillation: a cross-sectional study",
    content: { research_question: NOTE + " Among adults over 75 with atrial fibrillation, is frailty associated with the choice and dose of anticoagulant?",
      study_design: "Cross-sectional study of consecutive clinic patients.",
      required_from_researcher: "About 200 consecutive clinic patients willing to complete a frailty questionnaire." },
  },
];

const upd = (id: number, stage: string, days: number, note: string) => ({ id, stage, note, shared: true, created_at: ago(days), author: "Innovastat" });
const projects: Item[] = [
  { id: 1, title: proposals[2].title, study_type: "cross_sectional", specialty: "Cardiology", stage: "data_collection", target_journal: "",
    updated_at: ago(4), updates: [upd(1, "accepted", 98, "Project registered."), upd(2, "protocol", 84, "Protocol agreed and sent for approval."),
      upd(3, "ethics_approval", 42, "Approved by your ethics committee."), upd(4, "data_collection", 4, "148 of 200 questionnaires completed. On track to close next month.")] },
  { id: 2, title: "Cost-effectiveness of a nurse-led heart failure clinic", study_type: "health_economics", specialty: "Heart failure", stage: "submitted",
    target_journal: "A health economics journal", updated_at: ago(9),
    updates: [upd(5, "analysis", 90, "Model results ready."), upd(6, "manuscript_writing", 40, "Draft shared with you for comments."), upd(7, "submitted", 9, "Manuscript submitted to the target journal.")] },
];

const item = (title: string, summary: string) => ({ title, summary, source_ids: [] as string[], date: ago(20).slice(0, 10),
  appraisal: "A critical appraisal of the evidence: design, size, limitations, and how much weight it deserves." });
const briefings: Item[] = [{
  id: 1, title: "Cardiology, sample briefing", sent_at: ago(12), sources: {},
  summary: NOTE + " Each briefing opens with a short overview: the month's main themes in your specialty, which results are likely to change practice, and where the evidence is still thin enough to be worth studying.",
  sections: {
    literature: [item("Headline of an important trial or cohort", "What was found, in two to four sentences, with effect sizes where the paper reports them, and why it matters to a practising specialist. Each item links to its source."),
      item("Headline of a registered trial update", "A new phase 3 trial registered, a trial completed, or results posted.")],
    guidelines: [item("Title of a new or updated guideline", "Which recommendations changed, how strong the supporting evidence is, and what that leaves open for research.")],
    news: [item("A regulatory decision or safety alert", "Approvals, label changes and alerts that affect your prescribing or your study designs.")],
    datasets: [item("A new data release you could analyse", "New cycles of national surveys, registry releases and open cohorts, with a note on the questions they could answer.")],
  },
}];

let me: User | null = null;
let nextId = 10;

const fail = (msg: string): never => { throw new Error(msg); };
const mine = (p: Item) => ({ ...p, token: undefined });

function answer(p: Item, action: string, comment: string) {
  if (p.status !== "sent") fail("This proposal has already been answered.");
  if (action === "changes" && !comment?.trim()) fail("Please describe the changes you would like.");
  p.client_comment = comment ?? "";
  p.status = action === "accept" ? "accepted" : action === "changes" ? "changes_requested" : "declined";
  if (action === "accept") {
    // On the live site a coordinator registers the project; the demo does it at once so the next step can be seen.
    const id = nextId++;
    projects.unshift({ id, title: p.title, study_type: p.study_type, specialty: p.specialty, stage: "accepted", target_journal: "",
      updated_at: ago(0), updates: [upd(nextId++, "accepted", 0, "Project registered after you accepted the proposal.")] });
    p.project_id = id;
  }
}

export async function demoApi(path: string, opts: { method?: string; body?: any } = {}): Promise<any> {
  await new Promise((r) => setTimeout(r, 120));
  const method = opts.method ?? (opts.body !== undefined ? "POST" : "GET");
  const b = opts.body ?? {};
  const key = `${method} ${path}`;
  let m: RegExpMatchArray | null;

  if (key === "GET /public/signup-options") return { open: true, billing_mode: "manual", specialties: SPECIALTIES, plans: PLANS };
  if (key === "POST /auth/login") { me = sample(); return { token: "demo", user: me }; }
  if (key === "POST /auth/forgot") return { ok: true };
  if (key === "POST /auth/logout") { me = null; return { ok: true }; }
  if (key === "POST /auth/signup") {
    const plan = PLANS.find((p) => p.id === b.plan_id);
    const spec = SPECIALTIES.filter((s) => b.specialty_ids?.includes(s.id));
    me = { ...sample(), id: 2, name: b.name || "New client", email: b.email, title: b.title ?? "", research_interests: b.research_interests ?? "",
      specialty_ids: spec.map((s) => s.id), specialties: spec.map((s) => s.name), report_frequency: b.report_frequency ?? "monthly", next_report_at: null,
      subscription: { status: "incomplete", plan_id: plan?.id ?? null, plan: plan?.name ?? null, interval: plan?.interval ?? null,
        current_period_end: null, cancel_at_period_end: false, by_card: false } };
    return { token: "demo", user: me, checkout_url: null };
  }
  if ((m = path.match(/^\/public\/respond\/(.+)$/))) {
    const p = proposals.find((x) => x.token === m![1] && x.status === "sent") ?? fail("This link is no longer valid. The proposal may already have been answered.");
    if (method === "GET") return { title: p.title, client: sample().name, study_type: p.study_type, data_source: p.data_source, content: p.content };
    answer(p, b.action, b.comment);
    return { ok: true, action: b.action };
  }

  const user = me ?? fail("Please sign in.");
  const sampleAccount = user.id === 1;
  if (key === "GET /me") return user;
  if (key === "PUT /me") { me = { ...user, ...b }; return me; }
  if (key === "POST /me/password") return { ok: true };
  if (key === "GET /notifications") return { unread: 0, items: [] };
  if (key === "GET /projects") return sampleAccount ? projects.map(({ updates, ...p }) => p) : [];
  if ((m = path.match(/^\/projects\/(\d+)$/))) return projects.find((p) => sampleAccount && p.id === Number(m![1])) ?? fail("Project not found.");
  if (key === "GET /my/proposals") return sampleAccount ? proposals.map(mine) : [];
  if (key === "GET /my/briefings") return sampleAccount ? briefings : [];
  if ((m = path.match(/^\/my\/proposals\/(\d+)\/respond$/))) {
    const p = proposals.find((x) => x.id === Number(m![1])) ?? fail("Proposal not found.");
    answer(p, b.action, b.comment);
    return { status: p.status };
  }
  if (key === "POST /billing/checkout") {
    const plan = PLANS.find((p) => p.id === b.plan_id) ?? fail("Choose a plan.");
    me = { ...user, subscription: { ...user.subscription!, status: "incomplete", plan_id: plan.id, plan: plan.name, interval: plan.interval } };
    return { url: null };
  }
  return fail("This part of the site is not included in the demo.");
}
