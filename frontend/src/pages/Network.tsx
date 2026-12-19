import { useEffect, useState } from "react";
import { api, Role, Specialty, User } from "../api";

const emptySpec = { name: "", description: "", search_query: "", active: true };
const emptyUser = { name: "", email: "", role: "doctor" as Role, specialty_id: null as number | null, title: "", research_interests: "", active: true };

export default function Network({ me }: { me: User }) {
  const [specs, setSpecs] = useState<Specialty[]>([]);
  const [users, setUsers] = useState<User[]>([]);
  const [spec, setSpec] = useState<any>(null);
  const [user, setUser] = useState<any>(null);
  const [err, setErr] = useState("");
  const [link, setLink] = useState<{ name: string; url: string } | null>(null);
  const admin = me.role === "admin";
  const load = () => { api<Specialty[]>("/specialties").then(setSpecs); api<User[]>("/users").then(setUsers); };
  useEffect(load, []);

  const save = async (kind: "specialties" | "users", obj: any, done: () => void) => {
    setErr("");
    try {
      const { id, doctor_count, specialty, pending_approval, has_password, last_login_at, email_notifications, ...body } = obj;
      const r = await api(`/${kind}${id ? `/${id}` : ""}`, { method: id ? "PUT" : "POST", body });
      if (r.invite_link) setLink({ name: r.name, url: r.invite_link });
      done(); load();
    } catch (e: any) { setErr(e.message); }
  };

  const approve = async (u: User) => {
    setErr("");
    try { await api(`/users/${u.id}/approve`, { method: "POST" }); load(); } catch (e: any) { setErr(e.message); }
  };
  const sendLink = async (u: User) => {
    setErr("");
    try { const r = await api(`/users/${u.id}/invite`, { method: "POST" }); setLink({ name: u.name, url: r.link }); }
    catch (e: any) { setErr(e.message); }
  };
  const pending = users.filter((u) => u.pending_approval);

  return (
    <>
      <h1>Specialties &amp; people</h1>
      {err && <p className="error">{err}</p>}
      {link && (
        <div className="note">
          <strong>Link e-mailed to {link.name}.</strong> If e-mail isn't set up yet, send them this link yourself:
          <div className="row"><input readOnly value={link.url} onFocus={(e) => e.target.select()} />
            <button className="secondary" onClick={() => navigator.clipboard?.writeText(link.url)}>Copy</button>
            <button className="link" onClick={() => setLink(null)}>Dismiss</button></div>
        </div>
      )}
      {admin && pending.length > 0 && (
        <div className="card">
          <h2>Waiting for approval ({pending.length})</h2>
          {pending.map((u) => (
            <div key={u.id} className="row between pending-row">
              <div><strong>{u.name}</strong> <span className="muted">{[u.title, u.specialty, u.email].filter(Boolean).join(" · ")}</span>
                {u.research_interests && <div className="muted small">Interests: {u.research_interests}</div>}</div>
              <button className="approve" onClick={() => approve(u)}>Approve</button>
            </div>
          ))}
        </div>
      )}
      <div className="row between"><h2>Specialties</h2>{admin && <button onClick={() => setSpec({ ...emptySpec })}>Add specialty</button>}</div>
      {spec && (
        <div className="card">
          <label className="field">Name<input value={spec.name} onChange={(e) => setSpec({ ...spec, name: e.target.value })} /></label>
          <label className="field">Description<input value={spec.description} onChange={(e) => setSpec({ ...spec, description: e.target.value })} /></label>
          <label className="field">Literature search query (PubMed syntax; also sent to ClinicalTrials.gov)
            <textarea rows={3} value={spec.search_query} onChange={(e) => setSpec({ ...spec, search_query: e.target.value })} /></label>
          <label className="check"><input type="checkbox" checked={spec.active} onChange={(e) => setSpec({ ...spec, active: e.target.checked })} /> Active (included in monthly scans)</label>
          <div className="row"><button onClick={() => save("specialties", spec, () => setSpec(null))}>Save</button><button className="secondary" onClick={() => setSpec(null)}>Cancel</button></div>
        </div>
      )}
      <table className="list">
        <thead><tr><th>Name</th><th>Search query</th><th>Doctors</th><th>Status</th>{admin && <th />}</tr></thead>
        <tbody>{specs.map((s) => (
          <tr key={s.id}><td><strong>{s.name}</strong><div className="muted">{s.description}</div></td>
            <td><code>{s.search_query}</code></td><td>{s.doctor_count}</td><td>{s.active ? "Active" : "Paused"}</td>
            {admin && <td><button className="link" onClick={() => setSpec({ ...s })}>Edit</button></td>}</tr>
        ))}</tbody>
      </table>

      <div className="row between"><h2>People</h2>{admin && <button onClick={() => setUser({ ...emptyUser })}>Invite person</button>}</div>
      {user && (
        <div className="card grid2">
          <label className="field">Name<input value={user.name} onChange={(e) => setUser({ ...user, name: e.target.value })} /></label>
          <label className="field">Email<input value={user.email} onChange={(e) => setUser({ ...user, email: e.target.value })} /></label>
          <label className="field">Role<select value={user.role} onChange={(e) => setUser({ ...user, role: e.target.value })}>
            <option value="doctor">Doctor</option><option value="researcher">Researcher</option><option value="admin">Admin</option></select></label>
          <label className="field">Specialty<select value={user.specialty_id ?? ""} onChange={(e) => setUser({ ...user, specialty_id: e.target.value ? Number(e.target.value) : null })}>
            <option value="">—</option>{specs.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}</select></label>
          <label className="field">Title<input value={user.title} onChange={(e) => setUser({ ...user, title: e.target.value })} /></label>
          <label className="field">Research interests (helps the AI tailor ideas)<input value={user.research_interests} onChange={(e) => setUser({ ...user, research_interests: e.target.value })} /></label>
          <label className="check"><input type="checkbox" checked={user.active} onChange={(e) => setUser({ ...user, active: e.target.checked })} /> Active</label>
          <div className="row"><button onClick={() => save("users", user, () => setUser(null))}>Save</button><button className="secondary" onClick={() => setUser(null)}>Cancel</button></div>
        </div>
      )}
      <table className="list">
        <thead><tr><th>Name</th><th>Role</th><th>Specialty</th><th>Interests</th><th>Status</th>{admin && <th />}</tr></thead>
        <tbody>{users.filter((u) => !u.pending_approval).map((u) => (
          <tr key={u.id}><td><strong>{u.name}</strong><div className="muted">{[u.title, u.email].filter(Boolean).join(" · ")}</div></td>
            <td className="cap">{u.role}</td><td>{u.specialty ?? "—"}</td><td>{u.research_interests}</td>
            <td>{!u.active ? "Inactive" : !u.has_password ? "Invited" : u.last_login_at ? `Last sign-in ${new Date(u.last_login_at).toLocaleDateString()}` : "Active"}</td>
            {admin && <td className="nowrap"><button className="link" onClick={() => setUser({ ...u })}>Edit</button>{" · "}
              <button className="link" onClick={() => sendLink(u)}>{u.has_password ? "Reset link" : "Resend invite"}</button></td>}</tr>
        ))}</tbody>
      </table>
    </>
  );
}
