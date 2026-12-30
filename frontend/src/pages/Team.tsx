import { useState } from "react";
import { api, date, Plan, price, ROLE_LABEL, Specialty, User } from "../api";
import { Err, useLoad } from "../components";

const NEW_SPEC = { name: "", parent_id: "", description: "", search_query: "", guideline_sources: "", datasets: "", coordinator_id: "", active: true };
const NEW_USER = { name: "", email: "", role: "coordinator", title: "" };
const NEW_PLAN = { name: "", interval: "month", price: "", currency: "usd", stripe_price_id: "", active: true };

function SpecialtyForm({ initial, specs, team, onSaved, onCancel }: { initial: any; specs: Specialty[]; team: User[]; onSaved: () => void; onCancel: () => void }) {
  const [f, setF] = useState({ ...NEW_SPEC, ...initial, parent_id: initial.parent_id ?? "", coordinator_id: initial.coordinator_id ?? "" });
  const [err, setErr] = useState("");
  const set = (k: string) => (e: any) => setF({ ...f, [k]: e.target.type === "checkbox" ? e.target.checked : e.target.value });
  const save = async () => {
    setErr("");
    const body = { ...f, parent_id: f.parent_id ? Number(f.parent_id) : null, coordinator_id: f.coordinator_id ? Number(f.coordinator_id) : null };
    try { await api(initial.id ? `/specialties/${initial.id}` : "/specialties", { method: initial.id ? "PUT" : "POST", body }); onSaved(); }
    catch (e: any) { setErr(e.message); }
  };
  return (
    <div className="card">
      <h2>{initial.id ? `Edit ${initial.name}` : "Add a specialty or subspecialty"}</h2>
      <div className="grid2">
        <label className="field">Name<input value={f.name} onChange={set("name")} /></label>
        <label className="field">Subspecialty of<select value={f.parent_id} onChange={set("parent_id")}>
          <option value="">None (a main specialty)</option>
          {specs.filter((s) => !s.parent_id && s.id !== initial.id).map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}</select></label>
        <label className="field">Coordinator<select value={f.coordinator_id} onChange={set("coordinator_id")}>
          <option value="">{f.parent_id ? "Same as the main specialty" : "Not assigned (administrators)"}</option>
          {team.filter((u) => u.role !== "supervisor" && u.active).map((u) => <option key={u.id} value={u.id}>{u.name} ({ROLE_LABEL[u.role]})</option>)}</select></label>
        <label className="field">Description<input value={f.description} onChange={set("description")} /></label>
      </div>
      <label className="field">PubMed search (also used for ClinicalTrials.gov)<textarea rows={2} value={f.search_query} onChange={set("search_query")} /></label>
      <div className="grid2">
        <label className="field">Guideline bodies to watch (one per line)<textarea rows={4} value={f.guideline_sources} onChange={set("guideline_sources")} /></label>
        <label className="field">Public datasets to watch (one per line)<textarea rows={4} value={f.datasets} onChange={set("datasets")} /></label>
      </div>
      <label className="check"><input type="checkbox" checked={f.active} onChange={set("active")} /> Active (included in the monthly run and offered at sign-up)</label>
      <Err>{err}</Err>
      <div className="row"><button disabled={!f.name || !f.search_query} onClick={save}>Save</button><button className="secondary" onClick={onCancel}>Cancel</button></div>
    </div>
  );
}

export default function Team({ me }: { me: User }) {
  const admin = me.role === "admin";
  const specs = useLoad<Specialty[]>(() => api("/specialties"));
  const team = useLoad<User[]>(() => api("/users"));
  const plans = useLoad<Plan[]>(() => api("/plans"));
  const [editSpec, setEditSpec] = useState<any>(null);
  const [u, setU] = useState(NEW_USER);
  const [p, setP] = useState<any>(null);
  const [msg, setMsg] = useState("");
  const [err, setErr] = useState("");

  const act = async (fn: () => Promise<any>, done?: (r: any) => string) => {
    setErr(""); setMsg("");
    try { const r = await fn(); if (done) setMsg(done(r)); team.reload(); plans.reload(); } catch (e: any) { setErr(e.message); }
  };
  const savePlan = () => act(() => api(p.id ? `/plans/${p.id}` : "/plans", {
    method: p.id ? "PUT" : "POST",
    body: { name: p.name, interval: p.interval, price_cents: Math.round(Number(p.price || 0) * 100), currency: p.currency, stripe_price_id: p.stripe_price_id, active: p.active },
  }), () => { setP(null); return "Plan saved."; });

  return (
    <>
      <h1>Specialties &amp; team</h1>
      {msg && <p className="note pre">{msg}</p>}
      <Err>{err}</Err>

      <div className="row between"><h2>Specialties and subspecialties</h2>{admin && !editSpec && <button onClick={() => setEditSpec({})}>Add</button>}</div>
      {editSpec && <SpecialtyForm initial={editSpec} specs={specs.data ?? []} team={team.data ?? []} onCancel={() => setEditSpec(null)} onSaved={() => { setEditSpec(null); specs.reload(); }} />}
      <table className="list">
        <thead><tr><th>Specialty</th><th>Coordinator</th><th>Subscribed clients</th><th>Watching</th><th></th></tr></thead>
        <tbody>{specs.data?.map((s) => (
          <tr key={s.id}>
            <td className={s.parent_id ? "sub" : ""}><strong>{s.parent_id ? `↳ ${s.name}` : s.name}</strong>{!s.active && <span className="tag" style={{ marginLeft: ".4rem" }}>inactive</span>}
              <div className="small muted">{s.description}</div></td>
            <td>{s.coordinator ?? <span className="muted">{s.parent_id ? "Same as main specialty" : "Administrators"}</span>}</td>
            <td>{s.clients}</td>
            <td className="small muted">{s.guideline_sources.split("\n").filter(Boolean).length} guideline bodies · {s.datasets.split("\n").filter(Boolean).length} datasets</td>
            <td>{admin && <button className="link" onClick={() => setEditSpec(s)}>Edit</button>}</td>
          </tr>
        ))}</tbody>
      </table>

      <h2>Team</h2>
      <table className="list">
        <thead><tr><th>Name</th><th>Role</th><th>Status</th><th></th></tr></thead>
        <tbody>{team.data?.map((t) => (
          <tr key={t.id}>
            <td><strong>{t.name}</strong><div className="small muted">{t.title}{t.title && " · "}{t.email}</div></td>
            <td>{ROLE_LABEL[t.role]}</td>
            <td>{!t.active ? "Deactivated" : !t.has_password ? "Invited" : t.last_login_at ? `Last seen ${date(t.last_login_at)}` : "Active"}</td>
            <td className="nowrap">{admin && (
              <>
                <button className="link" onClick={() => act(() => api(`/users/${t.id}/invite`, { method: "POST" }), (r) => `Link e-mailed to ${t.name}. You can also share it:\n${r.link}`)}>{t.has_password ? "Reset password" : "Resend invite"}</button>
                {t.id !== me.id && <> · <button className="link" onClick={() => act(() => api(`/users/${t.id}`, { method: "PUT", body: { name: t.name, email: t.email, role: t.role, title: t.title, active: !t.active } }))}>{t.active ? "Deactivate" : "Reactivate"}</button></>}
              </>
            )}</td>
          </tr>
        ))}</tbody>
      </table>
      {admin && (
        <div className="card">
          <h2>Invite a team member</h2>
          <div className="row">
            <input placeholder="Name" value={u.name} onChange={(e) => setU({ ...u, name: e.target.value })} />
            <input placeholder="Email" type="email" value={u.email} onChange={(e) => setU({ ...u, email: e.target.value })} />
            <input placeholder="Position" value={u.title} onChange={(e) => setU({ ...u, title: e.target.value })} />
            <select value={u.role} onChange={(e) => setU({ ...u, role: e.target.value })}>
              {["coordinator", "admin", "supervisor"].map((r) => <option key={r} value={r}>{ROLE_LABEL[r]}</option>)}</select>
            <button disabled={!u.name || !u.email} onClick={() => act(() => api("/users", { body: u }), (r) => { setU(NEW_USER); return `Invitation e-mailed. You can also share this link:\n${r.invite_link}`; })}>Invite</button>
          </div>
          <p className="small muted">There is one supervisor for all specialties. Assign coordinators to specialties in the table above.</p>
        </div>
      )}

      {admin && (
        <>
          <div className="row between"><h2>Subscription plans</h2>{!p && <button onClick={() => setP(NEW_PLAN)}>Add a plan</button>}</div>
          {p && (
            <div className="card">
              <div className="grid2">
                <label className="field">Name<input value={p.name} onChange={(e) => setP({ ...p, name: e.target.value })} /></label>
                <label className="field">Billed every<select value={p.interval} onChange={(e) => setP({ ...p, interval: e.target.value })}><option value="month">Month</option><option value="year">Year</option></select></label>
                <label className="field">Price<input type="number" min="0" step="0.01" value={p.price} onChange={(e) => setP({ ...p, price: e.target.value })} /></label>
                <label className="field">Currency<input value={p.currency} maxLength={3} onChange={(e) => setP({ ...p, currency: e.target.value.toLowerCase() })} /></label>
                <label className="field">Stripe price ID (needed for card payment)<input value={p.stripe_price_id} placeholder="price_…" onChange={(e) => setP({ ...p, stripe_price_id: e.target.value })} /></label>
              </div>
              <label className="check"><input type="checkbox" checked={p.active} onChange={(e) => setP({ ...p, active: e.target.checked })} /> Offered to new clients</label>
              <div className="row"><button disabled={!p.name} onClick={savePlan}>Save plan</button><button className="secondary" onClick={() => setP(null)}>Cancel</button></div>
            </div>
          )}
          <table className="list">
            <thead><tr><th>Plan</th><th>Price</th><th>Card payment</th><th></th></tr></thead>
            <tbody>{plans.data?.map((x) => (
              <tr key={x.id}>
                <td><strong>{x.name}</strong>{!x.active && <span className="tag" style={{ marginLeft: ".4rem" }}>not offered</span>}</td>
                <td>{x.price_cents > 0 ? price(x) : <span className="warn">Price not set</span>}</td>
                <td>{x.stripe_price_id ? <code>{x.stripe_price_id}</code> : <span className="muted">Not linked to Stripe</span>}</td>
                <td><button className="link" onClick={() => setP({ ...x, price: x.price_cents ? String(x.price_cents / 100) : "" })}>Edit</button></td>
              </tr>
            ))}</tbody>
          </table>
        </>
      )}
    </>
  );
}
