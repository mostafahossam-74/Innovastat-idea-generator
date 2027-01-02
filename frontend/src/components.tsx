import { useEffect, useRef, useState } from "react";
import { Item, Pico, STAGES, STAGE_LABEL, STATUS_LABEL } from "./api";

export const Badge = ({ status, labels = STATUS_LABEL }: { status: string; labels?: Record<string, string> }) => (
  <span className={`badge s-${status}`}>{labels[status] ?? status}</span>
);

const STEP: Record<string, number> = {
  generating: 0, failed: 0, pending_coordinator: 1, pending_supervisor: 2, approved: 3, sent: 3,
  changes_requested: 3, accepted: 4, declined: 4,
};

/** Agent draft -> coordinator -> supervisor -> client. */
export const Steps = ({ status, kind }: { status: string; kind: string }) => {
  const at = STEP[status] ?? -1;
  const labels = ["Agent draft", "Coordinator", "Supervisor", kind === "briefing" ? "Sent to clients" : "Client"];
  const done = kind === "briefing" ? status === "sent" : ["accepted", "declined"].includes(status);
  return (
    <div className="steps">
      {labels.map((label, i) => (
        <span key={label} className={`step ${i < at || done ? "done" : ""} ${i === at && !done ? "current" : ""}`}>{label}</span>
      ))}
      {status === "rejected" && <span className="step rejected">Rejected</span>}
    </div>
  );
};

export function PicoTable({ pico }: { pico: Pico }) {
  return (
    <table className="pico">
      <tbody>
        <tr><th>Population</th><td>{pico.population}</td></tr>
        <tr><th>Intervention / exposure</th><td>{pico.intervention_or_exposure}</td></tr>
        <tr><th>Comparison</th><td>{pico.comparison}</td></tr>
        <tr><th>Outcomes</th><td>{pico.outcomes}</td></tr>
      </tbody>
    </table>
  );
}

/** Re-run `fn` every few seconds while `active` (the AI agent is still working). */
export function usePoll(fn: () => void, active: boolean, ms = 3000) {
  const saved = useRef(fn);
  saved.current = fn;
  useEffect(() => {
    if (!active) return;
    const t = setInterval(() => saved.current(), ms);
    return () => clearInterval(t);
  }, [active, ms]);
}

/** Load something on mount; `reload` fetches it again. */
export function useLoad<T = any>(fn: () => Promise<T>, deps: unknown[] = []) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState("");
  const reload = () => fn().then(setData).catch((e) => setError(e.message));
  useEffect(() => { reload(); }, deps);
  return { data, error, reload, setError };
}

export const SourceLink = ({ id, sources = {} }: { id: string; sources?: Record<string, string> }) => {
  const href = sources[id] || (id.startsWith("http") ? id
    : id.startsWith("PMID:") ? `https://pubmed.ncbi.nlm.nih.gov/${id.slice(5)}/`
    : id.startsWith("NCT") ? `https://clinicaltrials.gov/study/${id}` : undefined);
  let label = id;
  if (id.startsWith("http")) { try { label = new URL(id).hostname.replace(/^www\./, ""); } catch { /* keep the id */ } }
  return href ? <a className="src" href={href} target="_blank" rel="noreferrer">{label}</a> : <span className="src">{label}</span>;
};

const SECTIONS: [string, string][] = [
  ["background", "Background"], ["rationale_and_gap", "Rationale and research gap"],
  ["research_question", "Research question"], ["study_design", "Study design"],
  ["population_and_eligibility", "Population and eligibility"],
  ["data_sources_or_search_strategy", "Data sources / search strategy"],
  ["required_from_researcher", "What the researcher needs to provide"], ["outcomes", "Outcomes"],
  ["sample_size_or_power", "Sample size / power"], ["statistical_analysis", "Statistical analysis"],
  ["risk_of_bias_and_quality", "Risk of bias and quality"], ["ethics_and_registration", "Ethics and registration"],
  ["expected_impact", "Expected impact"],
];
export const PROPOSAL_TEXT_SECTIONS = SECTIONS;

const EVIDENCE: [string, string][] = [
  ["current_evidence", "The current evidence"], ["analysis_method", "How the published studies were analysed"],
  ["how_studies_were_analysed", "How the published studies were analysed"],
  ["from_new_publications", "What this month's publications showed"], ["how_gap_was_identified", "How the gap was identified"],
  ["path_to_gap", "From previous studies to the gap"], ["path_from_previous_studies", "From previous studies to the gap"],
  ["how_idea_was_derived", "How this idea was derived"], ["what_this_study_adds", "What this study will add"],
];

/** The evidence behind a gap or a proposal: the synthesis, the reasoning, and each main study appraised. */
export function EvidenceReport({ report: r }: { report: Item }) {
  return (
    <div className="evidence">
      {EVIDENCE.map(([k, label]) => (r[k] ? <div key={k}><h3>{label}</h3><p className="pre">{r[k]}</p></div> : null))}
      {r.key_studies?.length > 0 && (
        <>
          <h3>Main studies</h3>
          {r.key_studies.map((s: Item, i: number) => (
            <div key={i} className="study">
              <strong>{s.url ? <a href={s.url} target="_blank" rel="noreferrer">{s.title || s.source_id}</a> : (s.title || s.source_id)}</strong>
              <div className="small muted">{[s.journal, s.published, s.design].filter(Boolean).join(" · ")}</div>
              <p>{s.summary}</p>
              <dl><dt>Strengths</dt><dd>{s.strengths}</dd><dt>Limitations</dt><dd>{s.limitations}</dd></dl>
            </div>
          ))}
        </>
      )}
      {r.search_errors?.length > 0 && <p className="warn small">The literature search was incomplete: {r.search_errors.join("; ")}</p>}
    </div>
  );
}

export function ProposalBody({ content: c }: { content: Item }) {
  return (
    <div className="proposal">
      {c.evidence_report && (
        <details className="evidence-box" open>
          <summary>Evidence report</summary>
          <EvidenceReport report={c.evidence_report} />
        </details>
      )}
      {c.objectives?.length > 0 && <><h3>Objectives</h3><ul>{c.objectives.map((o: string, i: number) => <li key={i}>{o}</li>)}</ul></>}
      {c.pico && <><h3>PICO</h3><PicoTable pico={c.pico} /></>}
      {SECTIONS.map(([k, label]) => (c[k] ? <div key={k}><h3>{label}</h3><p className="pre">{c[k]}</p></div> : null))}
      {c.timeline?.length > 0 && (
        <>
          <h3>Timeline</h3>
          <table className="list">
            <thead><tr><th>Phase</th><th>Months</th><th>Activities</th></tr></thead>
            <tbody>{c.timeline.map((t: any, i: number) => <tr key={i}><td>{t.phase}</td><td>{t.months}</td><td>{t.activities}</td></tr>)}</tbody>
          </table>
        </>
      )}
      {c.target_journals?.length > 0 && <><h3>Target journals</h3><p>{c.target_journals.join(" · ")}</p></>}
      {c.references?.length > 0 && <><h3>References</h3><ol>{c.references.map((r: string, i: number) => <li key={i}>{r}</li>)}</ol></>}
    </div>
  );
}

export const BRIEFING_SECTIONS: [string, string][] = [
  ["literature", "New studies"], ["guidelines", "Guidelines"], ["news", "News"], ["datasets", "Public datasets"],
];

export function BriefingBody({ b }: { b: Item }) {
  return (
    <>
      <p className="lead pre">{b.summary}</p>
      {BRIEFING_SECTIONS.map(([key, label]) => (b.sections?.[key]?.length ? (
        <div key={key}>
          <h3>{label}</h3>
          {b.sections[key].map((it: any, i: number) => (
            <div key={i} className="update">
              <strong>{it.title}</strong>{it.date && <span className="small muted"> · {it.date}</span>}
              <p>{it.summary}</p>
              {it.appraisal && <p className="appraisal"><em>Appraisal:</em> {it.appraisal}</p>}
              <div>{it.source_ids.map((s: string) => <SourceLink key={s} id={s} sources={b.sources} />)}</div>
            </div>
          ))}
        </div>
      ) : null))}
    </>
  );
}

const SCORE_LABEL: [string, string][] = [["novelty", "Novelty"], ["publishability", "Publishability"], ["strength", "Strength"], ["applicability", "Applicability"]];

/** The four ranking criteria, each out of 10. */
export const Scores = ({ scores, compact }: { scores: Record<string, number>; compact?: boolean }) => (
  <div className={compact ? "scores compact" : "scores"}>
    {SCORE_LABEL.map(([k, label]) => (
      <div key={k} className="score" title={`${label}: ${scores[k]} / 10`}>
        {!compact && <span>{label}</span>}
        <div className="bar"><i style={{ width: `${scores[k] * 10}%` }} /></div>
        <b>{compact ? `${label[0]}${scores[k]}` : scores[k]}</b>
      </div>
    ))}
  </div>
);

/** Project progress along the fixed stages. */
export const StageTrack = ({ stage }: { stage: string }) => {
  const at = STAGES.indexOf(stage);
  return (
    <ol className="track">
      {STAGES.map((s, i) => <li key={s} className={i < at ? "done" : i === at ? "current" : ""}><span>{STAGE_LABEL[s]}</span></li>)}
    </ol>
  );
};

export const Err = ({ children }: { children?: string }) => (children ? <p className="error">{children}</p> : null);
