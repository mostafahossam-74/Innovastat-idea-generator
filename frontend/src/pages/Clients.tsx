import { useState } from "react";
import { api, date, FREQUENCY_LABEL, Item, Plan, Specialty, User } from "../api";
import { Badge, Err, useLoad } from "../components";

const EMPTY = { name: "", email: "", title: "", research_interests: "", specialty: "", report_frequency: "monthly" };

export default function Clients({ me }: { me: User }) {
  const clients = useLoad<Item[]>(() => api("/clients"));
  const plans = useLoad<Plan[]>(() => api("/plans"));
  const specs = useLoad<Specialty[]>(() => api("/specialties"));
  const [f, setF] = useState(EMPTY);
  const [adding, setAdding] = useState(false);
  const [msg, setMsg] = useState("");
  const [err, setErr] = useState("");
  const admin = me.role === "admin";
  const canSend = me.role !== "supervisor";

  const act = async (fn: () => Promise<any>, done?: (r: any) => string) => {
    setErr(""); setMsg("");
    try { const r = await fn(); if (done) setMsg(done(r)); clients.reload(); } catch (e: any) { setErr(e.message); }
  };
  const activate = (c: Item, plan: string) => act(() => api(`/clients/${c.id}/subscription`, {
    body: { action: "activate", plan_id: plan === "free" ? null : Number(plan) },
  }), () => `${c.name}'s subscription is active.`);
  const add = () => act(() => api("/users", { body: { ...f, role: "client", specialty_ids: [Number(f.specialty)] } }),
    (r) => { setF(EMPTY); setAdding(false); return `Invitation e-mailed. You can also share this link: ${r.invite_link}`; });

  return (
    <>
      <div className="row between"><h1>Clients</h1>{admin && <button onClick={() => setAdding(!adding)}>{adding ? "Close" : "Add a client"}</button>}</div>
      {msg && <p className="note">{msg}</p>}
      <Err>{err}</Err>
      {adding && (
        <div className="card">
          <h2>Add a client</h2>
          <p className="muted small">They get an e-mail to set their password. Activate their subscription below once payment is arranged.</p>
          <div className="grid2">
            <label className="field">Name<input value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} /></label>
            <label className="field">Email<input type="email" value={f.email} onChange={(e) => setF({ ...f, email: e.target.value })} /></label>
            <label className="field">Position<input value={f.title} onChange={(e) => setF({ ...f, title: e.target.value })} /></label>
            <label className="field">Specialty<select value={f.specialty} onChange={(e) => setF({ ...f, specialty: e.target.value })}>
              <option value="">Choose…</option>{specs.data?.map((s) => <option key={s.id} value={s.id}>{s.full_name}</option>)}</select></label>
            <label className="field">Research interests<input value={f.research_interests} onChange={(e) => setF({ ...f, research_interests: e.target.value })} /></label>
            <label className="field">Report<select value={f.report_frequency} onChange={(e) => setF({ ...f, report_frequency: e.target.value })}>
              {Object.entries(FREQUENCY_LABEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></label>
          </div>
          <button disabled={!f.name || !f.email || !f.specialty} onClick={add}>Send invitation</button>
        </div>
      )}
      {clients.data?.length === 0 && <p className="empty">No clients yet.</p>}
      {clients.data && clients.data.length > 0 && (
        <table className="list">
          <thead><tr><th>Client</th><th>Specialty</th><th>Subscription</th><th>Report</th><th>Proposals</th><th>Projects</th><th></th></tr></thead>
          <tbody>{clients.data.map((c) => {
            const sub = c.subscription;
            return (
              <tr key={c.id}>
                <td><strong>{c.name}</strong><div className="small muted">{c.title}{c.title && " · "}{c.email}</div>
                  {c.research_interests && <div className="small muted">Interests: {c.research_interests}</div>}</td>
                <td>{c.specialties.join(", ")}</td>
                <td><Badge status={sub?.status ?? "incomplete"} />
                  <div className="small muted">{sub?.status === "active" ? (sub.plan ?? "Complimentary") : sub?.plan ? `Chose ${sub.plan}` : ""}{sub?.by_card ? " · card" : ""}</div>
                  {sub?.current_period_end && <div className="small muted">{sub.cancel_at_period_end ? "Ends" : "Renews"} {date(sub.current_period_end)}</div>}</td>
                <td>{FREQUENCY_LABEL[c.report_frequency]}{sub?.status === "active" && c.next_report_at && <div className="small muted">Next: {date(c.next_report_at)}</div>}</td>
                <td>{c.waiting_to_send} ready to send<div className="small muted">{c.awaiting_answer} awaiting answer</div></td>
                <td>{c.projects}</td>
                <td className="nowrap">
                  {canSend && sub?.status === "active" && c.waiting_to_send > 0 && (
                    <button className="secondary" onClick={() => act(() => api(`/clients/${c.id}/report`, { method: "POST" }), (r) => `Report with ${r.proposals} proposal(s) e-mailed to ${c.name}.`)}>Send report now</button>
                  )}
                  {admin && sub?.status !== "active" && (
                    <select value="" onChange={(e) => e.target.value && activate(c, e.target.value)}>
                      <option value="">Activate…</option>
                      {plans.data?.filter((p) => p.active).map((p) => <option key={p.id} value={p.id}>{p.name} plan</option>)}
                      <option value="free">Complimentary</option>
                    </select>
                  )}
                  {admin && sub?.status === "active" && (
                    <button className="link" onClick={() => window.confirm(`End ${c.name}'s subscription?`) && act(() => api(`/clients/${c.id}/subscription`, { body: { action: "cancel" } }), () => "Subscription ended.")}>End</button>
                  )}
                </td>
              </tr>
            );
          })}</tbody>
        </table>
      )}
    </>
  );
}
