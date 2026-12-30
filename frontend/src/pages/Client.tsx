import { useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { api, CLIENT_STATUS, date, FREQUENCY_LABEL, Item, Plan, price, STUDY_LABEL, User } from "../api";
import { Badge, BriefingBody, Err, ProposalBody, useLoad, usePoll } from "../components";

/** Proposals that were e-mailed to this client. They can answer here as well as from the e-mail. */
export function ClientProposals() {
  const { data, reload } = useLoad<Item[]>(() => api("/my/proposals"));
  const [open, setOpen] = useState<number | null>(null);
  const [comment, setComment] = useState("");
  const [err, setErr] = useState("");
  const respond = async (id: number, action: string) => {
    setErr("");
    try { await api(`/my/proposals/${id}/respond`, { body: { action, comment } }); setComment(""); reload(); }
    catch (e: any) { setErr(e.message); }
  };
  return (
    <>
      <h1>Proposals</h1>
      <p className="muted">Research proposals prepared for you and approved by our scientific team. Each is offered to you alone while you decide.</p>
      {data?.length === 0 && <p className="empty">No proposals yet. They arrive by e-mail with your report, and are listed here too.</p>}
      {data?.map((p) => (
        <div key={p.id} className="card">
          <div className="row between">
            <div><strong>{p.title}</strong><div className="small muted">{(STUDY_LABEL[p.study_type] ?? p.study_type)} · {p.specialty} · sent {date(p.sent_at)}</div></div>
            <Badge status={p.status} labels={CLIENT_STATUS} />
          </div>
          <button className="link" onClick={() => setOpen(open === p.id ? null : p.id)}>{open === p.id ? "Hide" : "Read the proposal"}</button>
          {open === p.id && <ProposalBody content={p.content} />}
          {p.status === "sent" && (
            <div className="respond">
              <textarea rows={2} placeholder="Comment, or the changes you would like" value={comment} onChange={(e) => setComment(e.target.value)} />
              <div className="row" style={{ marginTop: ".5rem" }}>
                <button className="approve" onClick={() => respond(p.id, "accept")}>Accept</button>
                <button className="secondary" onClick={() => respond(p.id, "changes")}>Request changes</button>
                <button className="reject" onClick={() => respond(p.id, "decline")}>Decline</button>
              </div>
            </div>
          )}
          {p.status === "changes_requested" && <p className="note small">You asked: “{p.client_comment}”. We will send you a revised version.</p>}
          {p.project_id && <p className="note small"><Link to={`/projects/${p.project_id}`}>Follow this project's progress</Link></p>}
          {p.status === "accepted" && !p.project_id && <p className="note small">Thank you. We are registering this project; it will appear under My projects.</p>}
        </div>
      ))}
      <Err>{err}</Err>
    </>
  );
}

export function ClientBriefings({ me }: { me: User }) {
  const { data } = useLoad<Item[]>(() => api("/my/briefings"));
  const [open, setOpen] = useState<number | null>(null);
  const active = me.subscription?.status === "active";
  return (
    <>
      <h1>News and guidelines briefings</h1>
      {!active && <p className="warn">Briefings are part of an active subscription. <Link to="/subscription">See your subscription</Link></p>}
      {active && data?.length === 0 && <p className="empty">Your first monthly briefing will arrive by e-mail and be listed here.</p>}
      {data?.map((b) => (
        <div key={b.id} className="card">
          <div className="row between"><strong>{b.title}</strong><span className="small muted">{date(b.sent_at)}</span></div>
          {open === b.id ? <BriefingBody b={b} /> : <p>{b.summary}</p>}
          <button className="link" onClick={() => setOpen(open === b.id ? null : b.id)}>{open === b.id ? "Show less" : "Read the full briefing"}</button>
        </div>
      ))}
    </>
  );
}

export function SubscriptionPage({ me, onChange }: { me: User; onChange: () => void }) {
  const [params] = useSearchParams();
  const options = useLoad(() => api("/public/signup-options"));
  const sub = me.subscription;
  const [err, setErr] = useState("");
  const [msg, setMsg] = useState("");
  const justPaid = params.get("paid") === "1" && sub?.status !== "active";
  usePoll(onChange, justPaid, 2500);  // Stripe confirms the payment a moment after the redirect back

  const choose = async (plan: Plan) => {
    setErr(""); setMsg("");
    try {
      const r = await api("/billing/checkout", { body: { plan_id: plan.id } });
      if (r.url) window.location.href = r.url;
      else { setMsg("Thank you. Our team will contact you to arrange payment, and your subscription starts once it is confirmed."); onChange(); }
    } catch (e: any) { setErr(e.message); }
  };
  const portal = async () => {
    setErr("");
    try { window.location.href = (await api("/billing/portal", { method: "POST" })).url; } catch (e: any) { setErr(e.message); }
  };
  return (
    <>
      <h1>Subscription</h1>
      {justPaid && <p className="note">Payment received. Activating your subscription…</p>}
      {msg && <p className="note">{msg}</p>}
      <Err>{err}</Err>
      <div className="card">
        <div className="row between"><h2>Status</h2><Badge status={sub?.status ?? "incomplete"} /></div>
        {sub?.status === "active" && (
          <>
            <p>{sub.plan ? `${sub.plan} plan` : "Complimentary access"} · {me.specialties?.join(", ")}</p>
            {sub.current_period_end && <p className="muted">{sub.cancel_at_period_end ? "Ends on" : "Renews on"} {date(sub.current_period_end)}</p>}
            <p className="muted">Proposals report: {FREQUENCY_LABEL[me.report_frequency ?? "monthly"].toLowerCase()}{me.next_report_at ? `, next around ${date(me.next_report_at)}` : ""}. <Link to="/profile">Change</Link></p>
            {sub.by_card && <button className="secondary" onClick={portal}>Manage card, invoices or cancel</button>}
            {!sub.by_card && <p className="small muted">To change or cancel, contact Innovastat.</p>}
          </>
        )}
        {sub?.status === "past_due" && (
          <><p className="warn">Your last payment did not go through. Update your card to keep receiving reports.</p>
            <button onClick={portal}>Update card</button></>
        )}
        {sub?.status === "canceled" && <p className="muted">Your subscription has ended. You can still follow your registered projects. Choose a plan below to resume proposals and briefings.</p>}
        {(!sub || sub.status === "incomplete") && (
          <p className="muted">{sub?.plan && options.data?.billing_mode === "manual"
            ? `You chose the ${sub.plan} plan. Our team will contact you to arrange payment; your subscription starts once it is confirmed.`
            : "Choose a plan to start receiving proposals and briefings."}</p>
        )}
      </div>
      {sub?.status !== "active" && sub?.status !== "past_due" && options.data && (
        <div className="card">
          <h2>Plans</h2>
          <div className="plans">{options.data.plans.map((p: Plan) => (
            <div key={p.id} className="plan">
              <b>{p.name}</b><span>{price(p)}</span>
              <button style={{ marginTop: ".5rem" }} onClick={() => choose(p)}>{options.data.billing_mode === "stripe" ? "Pay by card" : "Choose"}</button>
            </div>
          ))}</div>
        </div>
      )}
    </>
  );
}
