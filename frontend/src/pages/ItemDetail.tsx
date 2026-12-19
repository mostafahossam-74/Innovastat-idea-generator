import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api, Item, STATUS_LABEL, STUDY_LABEL, TYPE_LABEL, User } from "../api";
import { Badge, PicoTable, SourceLink, Steps, usePoll } from "../components";

export const PROPOSAL_SECTIONS: [string, string][] = [
  ["background", "Background"],
  ["rationale_and_gap", "Rationale and research gap"],
  ["research_question", "Research question"],
  ["study_design", "Study design"],
  ["population_and_eligibility", "Population and eligibility"],
  ["data_sources_or_search_strategy", "Data sources / search strategy"],
  ["outcomes", "Outcomes"],
  ["sample_size_or_power", "Sample size / power"],
  ["statistical_analysis", "Statistical analysis"],
  ["risk_of_bias_and_quality", "Risk of bias and quality"],
  ["ethics_and_registration", "Ethics and registration"],
  ["expected_impact", "Expected impact"],
];

export function ProposalBody({ p }: { p: Item }) {
  const c = p.content;
  return (
    <div className="proposal">
      <h3>Objectives</h3>
      <ul>{c.objectives?.map((o: string, i: number) => <li key={i}>{o}</li>)}</ul>
      {c.pico && <><h3>PICO</h3><PicoTable pico={c.pico} /></>}
      {PROPOSAL_SECTIONS.map(([k, label]) => c[k] ? <div key={k}><h3>{label}</h3><p className="pre">{c[k]}</p></div> : null)}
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

function Body({ item }: { item: Item }) {
  switch (item.type) {
    case "digest":
      return (
        <>
          <p className="lead pre">{item.summary}</p>
          <h3>Key updates</h3>
          {item.key_updates.map((u: any, i: number) => (
            <div key={i} className="update">
              <strong>{u.title}</strong>
              <p>{u.finding}</p>
              <p className="muted"><em>Why it matters:</em> {u.clinical_significance}</p>
              <div>{u.source_ids.map((s: string) => <SourceLink key={s} id={s} />)}</div>
            </div>
          ))}
        </>
      );
    case "gap":
      return (
        <>
          <p><span className="tag">{item.gap_type.replaceAll("_", " ")}</span></p>
          <p className="pre">{item.description}</p>
          <h3>Why it matters</h3><p className="pre">{item.why_it_matters}</p>
          <h3>Supporting sources</h3>
          <div>{item.supporting_sources.map((s: string) => <SourceLink key={s} id={s} />)}</div>
          {item.ideas?.length > 0 && (
            <>
              <h3>Ideas generated for this gap</h3>
              <ul>{item.ideas.map((i: any) => <li key={i.id}><Link to={`/items/idea/${i.id}`}>{i.title}</Link> <Badge status={i.status} /></li>)}</ul>
            </>
          )}
          {item.ideas_activity && <p className="activity">{item.ideas_activity}…</p>}
          {item.ideas_error && <p className="error">{item.ideas_error}</p>}
        </>
      );
    case "idea":
      return (
        <>
          <p><span className="tag">{STUDY_LABEL[item.study_type]}</span> <span className="muted">≈ {item.estimated_duration_months} months · addresses gap: </span>
            <Link to={`/items/gap/${item.gap_id}`}>{item.gap_title}</Link></p>
          <h3>Research question</h3><p className="pre">{item.research_question}</p>
          <PicoTable pico={item.pico} />
          <h3>Design</h3><p className="pre">{item.design_summary}</p>
          <h3>Rationale and novelty</h3><p className="pre">{item.rationale}</p>
          <h3>Feasibility</h3><p className="pre">{item.feasibility}</p>
          {item.assignments?.length > 0 && (
            <>
              <h3>Sent to doctors</h3>
              <table className="list">
                <thead><tr><th>Doctor</th><th>Response</th><th>Note</th><th>Proposal</th></tr></thead>
                <tbody>{item.assignments.map((a: any) => (
                  <tr key={a.id}><td>{a.doctor}</td><td><Badge status={a.response} /></td><td>{a.doctor_note}</td>
                    <td>{a.proposal_id ? <Link to={`/items/proposal/${a.proposal_id}`}>{STATUS_LABEL[a.proposal_status]}</Link> : "—"}</td></tr>
                ))}</tbody>
              </table>
            </>
          )}
        </>
      );
    case "proposal": {
      const dc = item.duplicate_check ?? {};
      return (
        <>
          <p className="muted">Lead investigator: {item.doctor} · {STUDY_LABEL[item.study_type]}</p>
          {dc.assessment && (
            <div className={`dup dup-${dc.assessment.overlap_level}`}>
              <strong>Duplicate check: {dc.assessment.overlap_level} overlap</strong>
              <p>{dc.assessment.note}</p>
              {dc.assessment.overlapping_ids?.length > 0 && <div>{dc.assessment.overlapping_ids.map((s: string) => <SourceLink key={s} id={s} />)}</div>}
              <details><summary className="muted">{dc.searched?.length ?? 0} existing reviews / studies / registrations checked</summary>
                <ul>{dc.searched?.map((r: any) => <li key={r.source_id}><SourceLink id={r.source_id} /> {r.title}</li>)}</ul>
              </details>
              {dc.source_errors?.length > 0 && <p className="warn">Not searched: {dc.source_errors.join("; ")}</p>}
            </div>
          )}
          {item.content && Object.keys(item.content).length > 0 && <ProposalBody p={item} />}
        </>
      );
    }
  }
}

/** Fields a reviewer can correct, by item type. Long fields use a textarea. */
const EDIT_FIELDS: Record<string, [string, string][]> = {
  digest: [["summary", "Summary"]],
  gap: [["title", "Title"], ["description", "Description"], ["why_it_matters", "Why it matters"]],
  idea: [["title", "Title"], ["research_question", "Research question"], ["design_summary", "Design"],
    ["rationale", "Rationale"], ["feasibility", "Feasibility"]],
  proposal: [["title", "Title"]],
};

function Editor({ item, onSaved, onCancel }: { item: Item; onSaved: () => void; onCancel: () => void }) {
  const [vals, setVals] = useState<Record<string, string>>(() => {
    const v: Record<string, string> = {};
    EDIT_FIELDS[item.type].forEach(([k]) => (v[k] = item[k] ?? ""));
    if (item.type === "proposal") PROPOSAL_SECTIONS.forEach(([k]) => (v[`content.${k}`] = item.content?.[k] ?? ""));
    return v;
  });
  const [err, setErr] = useState("");
  const fields = [...EDIT_FIELDS[item.type], ...(item.type === "proposal" ? PROPOSAL_SECTIONS.map(([k, l]) => [`content.${k}`, l] as [string, string]) : [])];

  const save = async () => {
    const changes: Record<string, any> = {};
    for (const [k] of EDIT_FIELDS[item.type]) changes[k] = vals[k];
    if (item.type === "proposal") {
      changes.content = { ...item.content };
      PROPOSAL_SECTIONS.forEach(([k]) => (changes.content[k] = vals[`content.${k}`]));
    }
    try { await api(`/items/${item.type}/${item.id}`, { method: "PATCH", body: changes }); onSaved(); }
    catch (e: any) { setErr(e.message); }
  };
  return (
    <div className="card">
      {fields.map(([k, label]) => (
        <label key={k} className="field">{label}
          <textarea rows={k === "title" ? 1 : 4} value={vals[k]} onChange={(e) => setVals({ ...vals, [k]: e.target.value })} />
        </label>
      ))}
      {err && <p className="error">{err}</p>}
      <div className="row"><button onClick={save}>Save changes</button><button className="secondary" onClick={onCancel}>Cancel</button></div>
    </div>
  );
}

export default function ItemDetail({ me }: { me: User }) {
  const { type, id } = useParams();
  const nav = useNavigate();
  const [item, setItem] = useState<Item | null>(null);
  const [comment, setComment] = useState("");
  const [editing, setEditing] = useState(false);
  const [err, setErr] = useState("");
  const load = () => api<Item>(`/items/${type}/${id}`).then(setItem).catch((e) => setErr(e.message));
  useEffect(() => { load(); setEditing(false); }, [type, id]);
  usePoll(load, !!item && (item.status === "generating" || !!item.ideas_activity));
  if (!item) return err ? <p className="error">{err}</p> : null;

  const myTurn = (me.role === "researcher" && item.status === "pending_researcher") || (me.role === "admin" && item.status === "pending_admin");
  const canRegenerate = (["digest", "proposal"].includes(item.type) && ["failed", "rejected"].includes(item.status))
    || (item.type === "gap" && item.status === "approved" && !item.ideas_activity);

  const decide = async (decision: string) => {
    setErr("");
    try {
      await api(`/items/${item.type}/${item.id}/review`, { body: { decision, comment } });
      setComment("");
      nav("/queue");
    } catch (e: any) { setErr(e.message); }
  };
  const regenerate = async () => {
    setErr("");
    try { await api(`/items/${item.type}/${item.id}/regenerate`, { method: "POST" }); load(); }
    catch (e: any) { setErr(e.message); }
  };

  return (
    <>
      <p>
        {item.run_id && <Link to={`/runs/${item.run_id}`}>← {item.specialty} run</Link>}
        {item.type === "idea" && <Link to={`/items/gap/${item.gap_id}`}>← Gap</Link>}
        {item.type === "proposal" && <Link to={`/items/idea/${item.idea_id}`}>← Idea</Link>}
      </p>
      <div className="muted">{TYPE_LABEL[item.type]} · {item.specialty}</div>
      <h1>{item.title}</h1>
      <div className="row between"><Steps status={item.status} /><Badge status={item.status} /></div>
      {item.status === "generating" && <p className="activity">The AI agent is working on this…</p>}
      {item.error && <p className="error">{item.error}</p>}

      <div className="detail">
        <div className="content card">{editing ? <Editor item={item} onSaved={() => { setEditing(false); load(); }} onCancel={() => setEditing(false)} /> : <Body item={item} />}</div>
        <aside>
          {myTurn && !editing && (
            <div className="card review-box">
              <h3>Your review</h3>
              <button className="secondary full" onClick={() => setEditing(true)}>Edit content</button>
              <textarea placeholder="Comment (required to reject or return)" value={comment} onChange={(e) => setComment(e.target.value)} rows={4} />
              <button className="approve full" onClick={() => decide("approve")}>
                {me.role === "researcher" ? "Approve → send to admin" : item.type === "idea" ? "Approve → send to doctors" : item.type === "proposal" ? "Approve → deliver to doctor" : "Final approval"}
              </button>
              {me.role === "admin" && <button className="secondary full" onClick={() => decide("return")}>Return to researcher</button>}
              <button className="reject full" onClick={() => decide("reject")}>Reject</button>
            </div>
          )}
          {canRegenerate && (
            <div className="card">
              <p className="muted">{item.type === "gap" ? "Generate a new set of ideas for this gap, using reviewers' comments on rejected ideas." : "Ask the AI agent to redo this, using the reviewers' comments as feedback."}</p>
              <button className="full" onClick={regenerate}>{item.type === "gap" ? "Generate more ideas" : "Regenerate"}</button>
            </div>
          )}
          {err && <p className="error">{err}</p>}
          <div className="card">
            <h3>Review history</h3>
            {item.reviews?.length ? item.reviews.map((r) => (
              <div key={r.id} className="history">
                <div><strong>{r.reviewer}</strong> <span className="muted cap">({r.role})</span> — {r.decision}</div>
                {r.comment && <div className="pre">“{r.comment}”</div>}
                <div className="muted small">{new Date(r.created_at).toLocaleString()}</div>
              </div>
            )) : <p className="muted">No decisions yet.</p>}
          </div>
        </aside>
      </div>
    </>
  );
}
