import { useState } from "react";
import { Link } from "react-router-dom";
import { api, Item, Specialty, User } from "../api";
import { Badge, Err, useLoad, usePoll } from "../components";

export default function Dashboard({ me }: { me: User }) {
  const stats = useLoad(() => api("/stats"));
  const runs = useLoad<Item[]>(() => api("/runs"));
  const specs = useLoad<Specialty[]>(() => api("/specialties"));
  const jobs = useLoad<Item[]>(() => (me.role === "admin" ? api("/jobs?status=failed") : Promise.resolve([])));
  const [specialty, setSpecialty] = useState("");
  const [period, setPeriod] = useState("");
  const [err, setErr] = useState("");
  const reload = () => { stats.reload(); runs.reload(); jobs.reload(); };
  usePoll(reload, !!runs.data?.some((r) => r.status === "running"));

  const act = async (fn: () => Promise<unknown>) => {
    setErr("");
    try { await fn(); reload(); } catch (e: any) { setErr(e.message); }
  };
  const s = stats.data;
  const canRun = me.role !== "supervisor";
  return (
    <>
      <h1>Dashboard</h1>
      {s && (
        <div className="kpis">
          <Link className="kpi accent" to="/queue"><b>{me.role === "supervisor" ? s.pending_supervisor : s.pending_coordinator}</b>
            <span>{me.role === "supervisor" ? "waiting for your decision" : "waiting for a coordinator"}</span></Link>
          <div className="kpi"><b>{s.pending_supervisor}</b><span>with the supervisor</span></div>
          <div className="kpi"><b>{(s.proposals.approved ?? 0) + (s.proposals.sent ?? 0)}</b><span>proposals out or in the next report</span></div>
          <Link className="kpi" to="/clients"><b>{s.active_subscriptions}</b><span>active subscriptions ({s.clients} clients)</span></Link>
          <Link className="kpi" to="/projects"><b>{s.projects}</b><span>projects ({s.published} published)</span></Link>
          <Link className="kpi" to="/ideas"><b>{s.ideas}</b><span>ranked ideas</span></Link>
        </div>
      )}
      <Err>{err}</Err>

      {jobs.data && jobs.data.length > 0 && (
        <div className="card warn-card">
          <h2>Background work that failed</h2>
          {jobs.data.map((j) => (
            <div key={j.id} className="row between pending-row">
              <div><strong>{j.kind.replaceAll("_", " ")}</strong> <span className="muted small">after {j.attempts} attempts</span>
                <div className="small muted">{j.last_error}</div></div>
              <button className="secondary" onClick={() => act(() => api(`/jobs/${j.id}/retry`, { method: "POST" }))}>Retry</button>
            </div>
          ))}
        </div>
      )}

      {canRun && (
        <div className="card">
          <h2>Run the monthly agent</h2>
          <p className="muted small">It runs by itself on the 1st of each month for the month before. Use this to run a specialty now.</p>
          <div className="row">
            <select value={specialty} onChange={(e) => setSpecialty(e.target.value)}>
              <option value="">Choose a specialty…</option>
              {specs.data?.filter((x) => x.active).map((x) => <option key={x.id} value={x.id}>{x.full_name}</option>)}
            </select>
            <input type="month" value={period} onChange={(e) => setPeriod(e.target.value)} title="Leave empty for last month" />
            <button disabled={!specialty} onClick={() => act(() => api("/runs", { body: { specialty_id: Number(specialty), period: period || null } }))}>Start</button>
            {me.role === "admin" && <button className="secondary" onClick={() => act(() => api("/runs/scan-all", { method: "POST" }))}>Run every specialty for last month</button>}
          </div>
        </div>
      )}

      <h2>Monthly runs</h2>
      {runs.data?.length === 0 && <p className="empty">No runs yet. Start one above.</p>}
      {runs.data && runs.data.length > 0 && (
        <table className="list">
          <thead><tr><th>Specialty</th><th>Month</th><th>Status</th><th>Sources</th><th>Briefing</th><th>Gaps</th><th>Ideas</th><th>Proposals</th></tr></thead>
          <tbody>{runs.data.map((r) => (
            <tr key={r.id}>
              <td><Link to={`/runs/${r.id}`}>{r.specialty}</Link></td><td>{r.period}</td>
              <td><Badge status={r.status} />{r.activity && <div className="activity">{r.activity}…</div>}</td>
              <td>{r.article_count}</td>
              <td>{r.briefing_id ? <Link to={`/briefings/${r.briefing_id}`}><Badge status={r.briefing_status} /></Link> : "—"}</td>
              <td>{r.gap_count}</td><td>{r.idea_count}</td><td>{r.proposal_count}</td>
            </tr>
          ))}</tbody>
        </table>
      )}
    </>
  );
}
