import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api, Item, User } from "../api";
import { Badge, Err, EvidenceReport, SourceLink, useLoad, usePoll } from "../components";
import { IdeaRow } from "./Ideas";

const SOURCE_LABEL: Record<string, string> = { pubmed: "PubMed", clinicaltrials: "ClinicalTrials.gov", prospero: "PROSPERO", web: "Web" };

export default function RunDetail({ me }: { me: User }) {
  const { id } = useParams();
  const { data: run, reload, error } = useLoad<Item>(() => api(`/runs/${id}`), [id]);
  const [tab, setTab] = useState("ideas");
  const [earlier, setEarlier] = useState(false);
  const [err, setErr] = useState("");
  usePoll(reload, run?.status === "running" || !!run?.ideas?.some((i: Item) => i.proposal_status === "generating"));
  if (!run) return <Err>{error}</Err>;
  const canAct = me.role !== "supervisor";
  const retry = async () => {
    setErr("");
    try { await api(`/runs/${id}/retry`, { method: "POST" }); reload(); } catch (e: any) { setErr(e.message); }
  };
  return (
    <>
      <p className="small"><Link to="/">← Dashboard</Link></p>
      <h1>{run.specialty} · {run.period} <Badge status={run.status} /></h1>
      {run.activity && <p className="activity">{run.activity}…</p>}
      {run.error && <p className="error">{run.error} {run.status === "failed" && canAct && <button className="link" onClick={retry}>Retry</button>}</p>}
      <Err>{err}</Err>
      {run.source_errors?.length > 0 && <p className="warn">Some sources could not be searched: {run.source_errors.join("; ")}</p>}
      <div className="kpis">
        <div className="kpi"><b>{run.article_count}</b><span>records found</span></div>
        {run.briefing_id && <Link className="kpi accent" to={`/briefings/${run.briefing_id}`}><b><Badge status={run.briefing_status} /></b><span>news and guidelines briefing</span></Link>}
        <div className="kpi"><b>{run.gap_count}</b><span>gaps in the literature</span></div>
        <div className="kpi"><b>{run.idea_count}</b><span>ideas, {run.proposal_count} with a proposal</span></div>
      </div>

      <div className="tabs">
        {[["ideas", "Ranked ideas"], ["gaps", "Literature gaps"], ["sources", "Sources"]].map(([k, label]) => (
          <button key={k} className={tab === k ? "on" : ""} onClick={() => setTab(k)}>{label}</button>
        ))}
      </div>
      {tab === "ideas" && (
        <div className="card">
          <p className="muted small">The agent writes a full proposal for the strongest ideas. Ask for any other with “Prepare proposal”.</p>
          {run.ideas.length === 0 && <p className="muted">{run.status === "running" ? "The agent is still working." : "No ideas."}</p>}
          {run.ideas.map((i: Item) => <IdeaRow key={i.id} idea={i} canAct={canAct} onChange={reload} />)}
        </div>
      )}
      {tab === "gaps" && (
        <div className="card">
          {run.gaps.length === 0 && <p className="muted">No gaps yet.</p>}
          {run.gaps.map((g: Item) => (
            <div key={g.id} className="idea">
              <strong>{g.title}</strong> <span className="tag">{g.gap_type.replaceAll("_", " ")}</span>
              {g.report?.status && <span className={`tag plain ${g.report.status === "confirmed" ? "data-published_literature" : "data-client_institution"}`}>
                {g.report.status === "confirmed" ? "No study answers it" : "Partly addressed in the literature"}</span>}
              <p className="pre">{g.description}</p>
              <p className="muted small"><em>Why it matters:</em> {g.why_it_matters}</p>
              <div className="small muted">Raised by this month's publications: {g.supporting_sources.map((s: string) => <SourceLink key={s} id={s} sources={run.sources} />)}</div>
              {g.report?.current_evidence && (
                <details>
                  <summary>Evidence report: checked against {g.report.literature_ids?.length ?? 0} earlier records</summary>
                  <p className="small muted">Search of all earlier work: <code>{g.literature_query}</code></p>
                  <EvidenceReport report={g.report} />
                </details>
              )}
              <p className="small muted">Ideas: {run.ideas.filter((i: Item) => i.gap_id === g.id).map((i: Item) => `#${i.rank}`).join(", ") || "none"}</p>
            </div>
          ))}
        </div>
      )}
      {tab === "sources" && (
        <>
          <div className="tabs">
            <button className={!earlier ? "on" : ""} onClick={() => setEarlier(false)}>Published this month ({run.articles.filter((a: Item) => !a.background).length})</button>
            <button className={earlier ? "on" : ""} onClick={() => setEarlier(true)}>Earlier literature checked ({run.articles.filter((a: Item) => a.background).length})</button>
          </div>
          <table className="list">
            <thead><tr><th>Source</th><th>Title</th><th>Journal / type</th><th>Date</th></tr></thead>
            <tbody>{run.articles.filter((a: Item) => !!a.background === earlier).map((a: Item) => (
              <tr key={a.id}>
                <td className="nowrap">{SOURCE_LABEL[a.source] ?? a.source}</td>
                <td>{a.url ? <a href={a.url} target="_blank" rel="noreferrer">{a.title}</a> : a.title}</td>
                <td>{a.journal || a.publication_types.join(", ")}</td><td className="nowrap">{a.published}</td>
              </tr>
            ))}</tbody>
          </table>
          {run.web_notes && <div className="card"><h2>The agent's web research notes</h2><p className="pre small">{run.web_notes}</p></div>}
        </>
      )}
    </>
  );
}
