import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api, date, Item, Specialty, STAGE_LABEL, STAGES, STUDY_LABEL, User } from "../api";
import { Err, StageTrack, useLoad } from "../components";

const EMPTY = { client_id: "", title: "", study_type: "retrospective_cohort", specialty_id: "", target_journal: "" };

export function Projects({ me }: { me: User }) {
  const staff = me.role !== "client";
  const projects = useLoad<Item[]>(() => api("/projects"));
  const clients = useLoad<Item[]>(() => (staff ? api("/clients") : Promise.resolve([])));
  const specs = useLoad<Specialty[]>(() => (staff ? api("/specialties") : Promise.resolve([])));
  const [f, setF] = useState(EMPTY);
  const [adding, setAdding] = useState(false);
  const [err, setErr] = useState("");
  const canAdd = staff && me.role !== "supervisor";
  const add = async () => {
    setErr("");
    try {
      await api("/projects", { body: { ...f, client_id: Number(f.client_id), specialty_id: f.specialty_id ? Number(f.specialty_id) : null } });
      setF(EMPTY); setAdding(false); projects.reload();
    } catch (e: any) { setErr(e.message); }
  };
  return (
    <>
      <div className="row between"><h1>{staff ? "Projects" : "My research projects"}</h1>
        {canAdd && <button onClick={() => setAdding(!adding)}>{adding ? "Close" : "Register a project"}</button>}</div>
      <Err>{err}</Err>
      {!staff && me.subscription?.status !== "active" && (
        <p className="warn">Your subscription is not active, so you are not receiving new proposals or briefings. <Link to="/subscription">See your subscription</Link></p>
      )}
      {adding && (
        <div className="card">
          <h2>Register a project</h2>
          <p className="muted small">For work agreed outside a proposal. Accepted proposals are registered from the proposal page.</p>
          <div className="grid2">
            <label className="field">Client<select value={f.client_id} onChange={(e) => setF({ ...f, client_id: e.target.value })}>
              <option value="">Choose…</option>{clients.data?.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}</select></label>
            <label className="field">Specialty<select value={f.specialty_id} onChange={(e) => setF({ ...f, specialty_id: e.target.value })}>
              <option value="">None</option>{specs.data?.map((s) => <option key={s.id} value={s.id}>{s.full_name}</option>)}</select></label>
            <label className="field">Title<input value={f.title} onChange={(e) => setF({ ...f, title: e.target.value })} /></label>
            <label className="field">Type<select value={f.study_type} onChange={(e) => setF({ ...f, study_type: e.target.value })}>
              {Object.entries(STUDY_LABEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></label>
            <label className="field">Target journal<input value={f.target_journal} onChange={(e) => setF({ ...f, target_journal: e.target.value })} /></label>
          </div>
          <button disabled={!f.client_id || !f.title.trim()} onClick={add}>Register</button>
        </div>
      )}
      {projects.data?.length === 0 && (
        <p className="empty">{staff ? "No projects yet. They are registered when a client accepts a proposal."
          : "You have no registered projects yet. When you accept a proposal from your report, it appears here with its progress."}</p>
      )}
      {projects.data?.map((p) => (
        <Link key={p.id} to={`/projects/${p.id}`} className="card" style={{ display: "block", color: "inherit", textDecoration: "none" }}>
          <div className="row between">
            <strong>{p.title}</strong>
            <span className="muted small">{staff ? `${p.client} · ` : ""}{(STUDY_LABEL[p.study_type] ?? p.study_type)}{p.specialty ? ` · ${p.specialty}` : ""}</span>
          </div>
          <StageTrack stage={p.stage} />
          <div className="small muted">Updated {date(p.updated_at)}{staff && p.coordinator ? ` · coordinator: ${p.coordinator}` : ""}</div>
        </Link>
      ))}
    </>
  );
}

export function ProjectDetail({ me }: { me: User }) {
  const { id } = useParams();
  const { data: p, reload, error } = useLoad<Item>(() => api(`/projects/${id}`), [id]);
  const [stage, setStage] = useState("");
  const [note, setNote] = useState("");
  const [shared, setShared] = useState(true);
  const [err, setErr] = useState("");
  if (!p) return <Err>{error}</Err>;
  const staff = me.role !== "client";
  const canUpdate = staff && me.role !== "supervisor";
  const add = async () => {
    setErr("");
    try { await api(`/projects/${id}/updates`, { body: { stage: stage || p.stage, note, shared } }); setNote(""); setStage(""); reload(); }
    catch (e: any) { setErr(e.message); }
  };
  return (
    <>
      <p className="small"><Link to={staff ? "/projects" : "/"}>← {staff ? "Projects" : "My projects"}</Link></p>
      <h1>{p.title}</h1>
      <p className="muted">{(STUDY_LABEL[p.study_type] ?? p.study_type)}{p.specialty ? ` · ${p.specialty}` : ""}{staff ? ` · ${p.client}` : ""}
        {p.target_journal ? ` · target journal: ${p.target_journal}` : ""}
        {staff && p.proposal_id && <> · <Link to={`/proposals/${p.proposal_id}`}>proposal</Link></>}</p>
      <div className="card"><StageTrack stage={p.stage} /></div>
      {canUpdate && (
        <div className="card">
          <h2>Update progress</h2>
          <div className="row">
            <select value={stage || p.stage} onChange={(e) => setStage(e.target.value)}>
              {STAGES.map((s) => <option key={s} value={s}>{STAGE_LABEL[s]}</option>)}
            </select>
            <input placeholder="Note (optional)" value={note} onChange={(e) => setNote(e.target.value)} />
            <button onClick={add}>Save</button>
          </div>
          <label className="check" style={{ marginTop: ".6rem" }}><input type="checkbox" checked={shared} onChange={(e) => setShared(e.target.checked)} /> Show this note to the client (the stage is always visible to them)</label>
          <Err>{err}</Err>
        </div>
      )}
      <div className="card">
        <h2>Progress history</h2>
        {[...p.updates].reverse().map((u: Item) => (
          <div key={u.id} className="history">
            <strong>{STAGE_LABEL[u.stage]}</strong> <span className="muted small">{date(u.created_at)}{staff ? ` · ${u.author}` : ""}</span>
            {staff && u.note && <span className="tag" style={{ marginLeft: ".4rem" }}>{u.shared ? "shared with client" : "internal"}</span>}
            {u.note && <div className="pre">{u.note}</div>}
          </div>
        ))}
      </div>
    </>
  );
}
