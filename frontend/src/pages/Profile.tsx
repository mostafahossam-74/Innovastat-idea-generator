import { FormEvent, useState } from "react";
import { api, User } from "../api";

export default function Profile({ me, onSaved }: { me: User; onSaved: (u: User) => void }) {
  const [p, setP] = useState({ name: me.name, title: me.title, research_interests: me.research_interests, email_notifications: me.email_notifications });
  const [pw, setPw] = useState({ current_password: "", new_password: "" });
  const [msg, setMsg] = useState("");
  const [err, setErr] = useState("");

  const save = async (e: FormEvent) => {
    e.preventDefault();
    setMsg(""); setErr("");
    try { onSaved(await api<User>("/me", { method: "PUT", body: p })); setMsg("Profile saved."); }
    catch (e: any) { setErr(e.message); }
  };
  const changePw = async (e: FormEvent) => {
    e.preventDefault();
    setMsg(""); setErr("");
    try { await api("/me/password", { body: pw }); setPw({ current_password: "", new_password: "" }); setMsg("Password changed."); }
    catch (e: any) { setErr(e.message); }
  };

  return (
    <>
      <h1>Your profile</h1>
      {msg && <p className="note">{msg}</p>}
      {err && <p className="error">{err}</p>}
      <form className="card" onSubmit={save}>
        <p className="muted">{me.email} · <span className="cap">{me.role}</span>{me.specialty ? ` · ${me.specialty}` : ""}</p>
        <label className="field">Name<input required value={p.name} onChange={(e) => setP({ ...p, name: e.target.value })} /></label>
        <label className="field">Position<input value={p.title} onChange={(e) => setP({ ...p, title: e.target.value })} /></label>
        {me.role === "doctor" && (
          <label className="field">Research interests (the AI uses these to tailor ideas)
            <textarea rows={2} value={p.research_interests} onChange={(e) => setP({ ...p, research_interests: e.target.value })} /></label>
        )}
        <label className="check"><input type="checkbox" checked={p.email_notifications} onChange={(e) => setP({ ...p, email_notifications: e.target.checked })} /> E-mail me about new ideas, proposals and reviews</label>
        <button type="submit">Save profile</button>
      </form>
      <form className="card" onSubmit={changePw}>
        <h2>Change password</h2>
        <label className="field">Current password<input type="password" autoComplete="current-password" required value={pw.current_password} onChange={(e) => setPw({ ...pw, current_password: e.target.value })} /></label>
        <label className="field">New password (at least 10 characters)<input type="password" autoComplete="new-password" required minLength={10} value={pw.new_password} onChange={(e) => setPw({ ...pw, new_password: e.target.value })} /></label>
        <button type="submit">Change password</button>
      </form>
    </>
  );
}
