import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api, Run, Specialty, User } from "../api";
import { Badge, usePoll } from "../components";

export default function Dashboard({ me }: { me: User }) {
  const [stats, setStats] = useState<any>(null);
  const [runs, setRuns] = useState<Run[]>([]);
  const [specs, setSpecs] = useState<Specialty[]>([]);
  const [form, setForm] = useState({ specialty_id: "", period: "" });
  const [msg, setMsg] = useState("");

  const load = () => {
    api("/stats").then(setStats);
    api<Run[]>("/runs").then(setRuns);
  };
  useEffect(() => { load(); api<Specialty[]>("/specialties").then(setSpecs); }, []);
  usePoll(load, runs.some((r) => r.activity || r.status === "running"));

  const startRun = async () => {
    setMsg("");
    try {
      await api("/runs", { body: { specialty_id: Number(form.specialty_id), period: form.period || null } });
      load();
    } catch (e: any) { setMsg(e.message); }
  };
  const scanAll = async () => {
    const r = await api("/runs/scan-all", { method: "POST" });
    setMsg(`Monthly scan started for all active specialties (period ${r.period}).`);
    setTimeout(load, 1000);
  };

  const myQueue = stats ? Object.values(stats.pending).reduce(
    (n: number, p: any) => n + (me.role === "admin" ? p.admin : p.researcher), 0) : 0;

  return (
    <>
      <h1>Dashboard</h1>
      {stats && (
        <div className="kpis">
          <Link to="/queue" className="kpi accent"><b>{myQueue as number}</b><span>Waiting for your review</span></Link>
          <div className="kpi"><b>{stats.specialties}</b><span>Active specialties</span></div>
          <div className="kpi"><b>{stats.doctors}</b><span>Network doctors</span></div>
          <div className="kpi"><b>{stats.approved_ideas}</b><span>Ideas sent to doctors</span></div>
          <div className="kpi"><b>{stats.accepted_ideas}</b><span>Ideas accepted</span></div>
          <div className="kpi"><b>{stats.delivered_proposals}</b><span>Proposals delivered</span></div>
        </div>
      )}

      {me.role === "admin" && (
        <div className="card">
          <h2>Run the AI agent</h2>
          <p className="muted">The agent runs automatically on the 1st of each month for the previous month. You can also start a scan manually.</p>
          <div className="row">
            <select value={form.specialty_id} onChange={(e) => setForm({ ...form, specialty_id: e.target.value })}>
              <option value="">Choose specialty…</option>
              {specs.filter((s) => s.active).map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
            </select>
            <input type="month" value={form.period} onChange={(e) => setForm({ ...form, period: e.target.value })} title="Defaults to last month" />
            <button disabled={!form.specialty_id} onClick={startRun}>Scan specialty</button>
            <button className="secondary" onClick={scanAll}>Scan all specialties</button>
          </div>
          {msg && <p className="note">{msg}</p>}
        </div>
      )}

      <h2>Monthly runs</h2>
      <table className="list">
        <thead><tr><th>Specialty</th><th>Period</th><th>Status</th><th>Records</th><th>Literature update</th><th>Gaps</th><th>Ideas (approved)</th></tr></thead>
        <tbody>
          {runs.map((r) => (
            <tr key={r.id}>
              <td><Link to={`/runs/${r.id}`}>{r.specialty}</Link></td>
              <td>{r.period}</td>
              <td><Badge status={r.status} />{r.activity && <div className="activity">{r.activity}…</div>}</td>
              <td>{r.article_count}</td>
              <td>{r.digest_status ? <Badge status={r.digest_status} /> : "—"}</td>
              <td>{r.gap_count}</td>
              <td>{r.idea_count} ({r.approved_ideas})</td>
            </tr>
          ))}
          {!runs.length && <tr><td colSpan={7} className="muted">No runs yet.</td></tr>}
        </tbody>
      </table>
    </>
  );
}
