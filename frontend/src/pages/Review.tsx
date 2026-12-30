import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api, DATA_LABEL, date, Item, ROLE_LABEL, STUDY_LABEL, User } from "../api";
import { Badge, BRIEFING_SECTIONS, BriefingBody, Err, PROPOSAL_TEXT_SECTIONS, ProposalBody, Scores, SourceLink, Steps, useLoad, usePoll } from "../components";

const DECISION: Record<string, string> = {
  approve: "approved", return: "asked for changes", reject: "rejected", accept: "accepted", decline: "declined", changes: "asked for changes",
};

/** Edit the text of a proposal or briefing while it is with the coordinator. */
function Editor({ kind, item, onDone }: { kind: string; item: Item; onDone: () => void }) {
  const [title, setTitle] = useState(item.title);
  const [summary, setSummary] = useState(item.summary ?? "");
  const [content, setContent] = useState<Item>(item.content ?? {});
  const [sections, setSections] = useState<Item>(item.sections ?? {});
  const [err, setErr] = useState("");
  const save = async () => {
    setErr("");
    const text = Object.fromEntries(PROPOSAL_TEXT_SECTIONS.map(([k]) => [k, content[k] ?? ""]));
    try {
      await api(`/items/${kind}/${item.id}`, { method: "PATCH", body: kind === "proposal" ? { title, content: text } : { summary, sections } });
      onDone();
    } catch (e: any) { setErr(e.message); }
  };
  const setItem = (key: string, i: number, field: string, value: string) =>
    setSections({ ...sections, [key]: sections[key].map((it: Item, j: number) => (j === i ? { ...it, [field]: value } : it)) });
  return (
    <div className="stack">
      {kind === "proposal" ? (
        <>
          <label className="field">Title<input value={title} onChange={(e) => setTitle(e.target.value)} /></label>
          {PROPOSAL_TEXT_SECTIONS.map(([k, label]) => (
            <label key={k} className="field">{label}<textarea rows={4} value={content[k] ?? ""} onChange={(e) => setContent({ ...content, [k]: e.target.value })} /></label>
          ))}
        </>
      ) : (
        <>
          <label className="field">Overview<textarea rows={4} value={summary} onChange={(e) => setSummary(e.target.value)} /></label>
          {BRIEFING_SECTIONS.map(([key, label]) => (sections[key] ?? []).map((it: Item, i: number) => (
            <div key={`${key}${i}`} className="update">
              <label className="field">{label}: headline<input value={it.title} onChange={(e) => setItem(key, i, "title", e.target.value)} /></label>
              <label className="field">Summary<textarea rows={3} value={it.summary} onChange={(e) => setItem(key, i, "summary", e.target.value)} /></label>
              <button className="link" onClick={() => setSections({ ...sections, [key]: sections[key].filter((_: Item, j: number) => j !== i) })}>Remove this item</button>
            </div>
          )))}
        </>
      )}
      <Err>{err}</Err>
      <div className="row"><button onClick={save}>Save changes</button><button className="secondary" onClick={onDone}>Cancel</button></div>
    </div>
  );
}

export default function Review({ kind, me }: { kind: "briefing" | "proposal"; me: User }) {
  const { id } = useParams();
  const nav = useNavigate();
  const { data: item, reload, error } = useLoad<Item>(() => api(`/items/${kind}/${id}`), [kind, id]);
  const [comment, setComment] = useState("");
  const [question, setQuestion] = useState("");
  const [editing, setEditing] = useState(false);
  const [err, setErr] = useState("");
  usePoll(reload, item?.status === "generating" || !!item?.concerns?.some((c: Item) => c.status === "running"));
  if (!item) return <Err>{error}</Err>;

  const act = async (fn: () => Promise<unknown>, after?: (r: any) => void) => {
    setErr("");
    try { const r = await fn(); setComment(""); after ? after(r) : reload(); } catch (e: any) { setErr(e.message); }
  };
  const review = (decision: string) => act(() => api(`/items/${kind}/${id}/review`, { body: { decision, comment } }));
  const dc = item.duplicate_check ?? {};
  const withCoordinator = ["pending_coordinator", "changes_requested"].includes(item.status);
  const canRegenerate = item.can_coordinate && [...["failed", "rejected"], "pending_coordinator", "changes_requested"].includes(item.status);
  const isSupervisor = item.status === "pending_supervisor" && item.can_review;

  return (
    <>
      <p className="small"><Link to="/queue">← Queue</Link>{item.run_id && <> · <Link to={`/runs/${item.run_id}`}>Monthly run</Link></>}</p>
      <h1>{item.title}</h1>
      <Steps status={item.status} kind={kind} />
      <div className="detail">
        <div className="card">
          {item.status === "generating" && <p className="activity">The agent is writing this…</p>}
          {item.error && <p className="error">{item.error}</p>}
          {item.status === "changes_requested" && (
            <p className="warn"><strong>{item.client} asked for changes:</strong> {item.client_comment}</p>
          )}
          {editing ? <Editor kind={kind} item={item} onDone={() => { setEditing(false); reload(); }} /> : kind === "briefing" ? <BriefingBody b={item} /> : (
            <>
              <p className="muted">{STUDY_LABEL[item.study_type] ?? item.study_type} · {item.specialty} · version {item.version}</p>
              {item.idea.data_source && (
                <p className="note small"><strong>Data: {DATA_LABEL[item.idea.data_source]}.</strong> {item.idea.data_requirements}
                  {item.idea.data_source === "client_institution" && " Check the assigned client can supply this before approving."}</p>
              )}
              {dc.assessment && (
                <div className={`dup dup-${dc.assessment.overlap_level}`}>
                  <strong>Check against existing work: {dc.assessment.overlap_level} overlap</strong>
                  <p>{dc.assessment.note}</p>
                  <div>{dc.existing?.map((x: Item) => <SourceLink key={x.source_id} id={x.source_id} sources={{ [x.source_id]: x.url }} />)}</div>
                  {dc.search_errors?.length > 0 && <p className="small">Search problems: {dc.search_errors.join("; ")}</p>}
                </div>
              )}
              <ProposalBody content={item.content} />
            </>
          )}
        </div>

        <aside>
          <div className="card review-box">
            <div className="row between"><h2>Review</h2><Badge status={item.status} /></div>
            <p className="small muted">Coordinator: {item.coordinator ?? "an administrator"}</p>
            {item.can_review && !editing && (
              <>
                <textarea rows={3} placeholder={isSupervisor ? "Comment (needed to return or reject)" : "Comment for the supervisor (optional)"} value={comment} onChange={(e) => setComment(e.target.value)} />
                <button className="approve full" onClick={() => review("approve")}>
                  {isSupervisor ? (kind === "briefing" ? "Approve and e-mail to clients" : "Approve for the client's report") : "Approve and send to supervisor"}
                </button>
                {isSupervisor && <button className="secondary full" onClick={() => review("return")}>Return for minor changes</button>}
                <button className="reject full" onClick={() => review("reject")}>Reject</button>
              </>
            )}
            {withCoordinator && item.can_coordinate && !editing && <button className="secondary full" onClick={() => setEditing(true)}>Edit the text</button>}
            {canRegenerate && !editing && (
              <button className="secondary full" onClick={() => act(() => api(`/items/${kind}/${id}/regenerate`, { body: { feedback: comment } }))}>
                {item.status === "changes_requested" ? "Ask the agent to revise for the client" : "Ask the agent to rewrite"}
              </button>
            )}
            {canRegenerate && !editing && <p className="small muted">The agent uses your comment{item.status === "changes_requested" ? " and the client's request" : ""} as instructions.</p>}
            {!item.can_review && item.status.startsWith("pending") && <p className="small muted">Waiting for the {item.status === "pending_supervisor" ? "supervisor" : "coordinator"}.</p>}
            {item.status === "approved" && <p className="note small">Goes to {item.client} in their next report. To send it today, use “Send report now” on the Clients page.</p>}
            {item.status === "sent" && kind === "proposal" && <p className="note small">E-mailed to {item.client} on {date(item.sent_at)}. Waiting for their answer.</p>}
            {item.status === "sent" && kind === "briefing" && <p className="note small">E-mailed to {item.recipients} client{item.recipients === 1 ? "" : "s"} on {date(item.sent_at)}.</p>}
            {item.status === "accepted" && !item.project_id && item.can_coordinate && (
              <button className="approve full" onClick={() => act(() => api(`/proposals/${id}/project`, { body: {} }), (p) => nav(`/projects/${p.id}`))}>Register as a project</button>
            )}
            {item.project_id && <p className="note small"><Link to={`/projects/${item.project_id}`}>Open the registered project</Link></p>}
            <Err>{err}</Err>
          </div>

          {kind === "proposal" && (
            <div className="card">
              <h2>Client</h2>
              {item.can_coordinate && !["sent", "accepted"].includes(item.status) ? (
                <select value={item.client_id ?? ""} onChange={(e) => act(() => api(`/proposals/${id}/client`, { body: { client_id: e.target.value ? Number(e.target.value) : null } }))}>
                  <option value="">Not assigned</option>
                  {item.eligible_clients.map((c: Item) => <option key={c.id} value={c.id}>{c.name}{c.title ? `, ${c.title}` : ""}</option>)}
                </select>
              ) : <p>{item.client ?? "Not assigned"}</p>}
              <p className="small muted">Offered to one client at a time. If they decline, it goes to the next subscribed client in the specialty.</p>
              {item.eligible_clients.length === 0 && !item.client && <p className="warn">No subscribed client covers this specialty yet.</p>}
              <h3>Ranking</h3>
              <p><span className="overall">{item.idea.overall.toFixed(1)}</span> <span className="muted small">/ 10{item.rank ? ` · ranked #${item.rank} that month` : ""}</span></p>
              <Scores scores={item.idea.scores} />
            </div>
          )}

          {kind === "proposal" && (
            <div className="card">
              <h2>Ask the agent</h2>
              <p className="small muted">Raise a concern or question about this proposal.</p>
              <textarea rows={2} value={question} onChange={(e) => setQuestion(e.target.value)} placeholder="e.g. Is the sample size realistic for one centre?" />
              <button className="secondary full" disabled={!question.trim()} onClick={() => act(() => api(`/proposals/${id}/concern`, { body: { question } }), () => { setQuestion(""); reload(); })}>Ask</button>
              {item.concerns.map((c: Item) => (
                <div key={c.id} className="history">
                  <strong>{c.requested_by}:</strong> {c.input}
                  {c.status === "running" && <p className="activity">The agent is looking into it…</p>}
                  {c.error && <p className="error">{c.error}</p>}
                  {c.status === "done" && (
                    <>
                      <p className="pre">{c.output.answer}</p>
                      {c.output.recommended_changes?.length > 0 && <ul>{c.output.recommended_changes.map((x: string, i: number) => <li key={i}>{x}</li>)}</ul>}
                    </>
                  )}
                </div>
              ))}
            </div>
          )}

          <div className="card">
            <h2>History</h2>
            {item.reviews.length === 0 && <p className="muted small">No decisions yet.</p>}
            {item.reviews.map((r: Item, i: number) => (
              <div key={i} className="history">
                <strong>{r.reviewer}</strong> <span className="muted">({ROLE_LABEL[r.role]})</span> {DECISION[r.decision] ?? r.decision}
                <div className="small muted">{date(r.created_at)}</div>
                {r.comment && <div className="pre">{r.comment}</div>}
              </div>
            ))}
          </div>
        </aside>
      </div>
    </>
  );
}
