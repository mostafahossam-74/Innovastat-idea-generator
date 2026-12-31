import { FormEvent, useEffect, useState } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { api, FREQUENCY_LABEL, price, setToken, STUDY_LABEL, User } from "../api";
import { ProposalBody } from "../components";
import { DEMO } from "../demo";

type OnSignIn = (u: User) => void;

function Shell({ title, children, wide }: { title: string; children: React.ReactNode; wide?: boolean }) {
  return (
    <div className={wide ? "signin wide" : "signin"}>
      <Link to="/" className="brand-lg">Innovastat<span>Research Network</span></Link>
      <div className="card">
        <h2>{title}</h2>
        {children}
      </div>
    </div>
  );
}

export function SignIn({ onSignIn }: { onSignIn: OnSignIn }) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [err, setErr] = useState("");
  const [forgot, setForgot] = useState(false);
  const [sent, setSent] = useState(false);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setErr("");
    try {
      if (forgot) {
        await api("/auth/forgot", { body: { email } });
        setSent(true);
        return;
      }
      const r = await api<{ token: string; user: User }>("/auth/login", { body: { email, password } });
      setToken(r.token);
      onSignIn(r.user);
    } catch (e: any) { setErr(e.message); }
  };

  return (
    <Shell title={forgot ? "Reset your password" : "Sign in"}>
      {DEMO && !forgot && (
        <p className="note">Prototype: no password needed.{" "}
          <button type="button" className="link" onClick={async () => { const r = await api("/auth/login", { body: {} }); setToken(r.token); onSignIn(r.user); }}>Open the sample client account</button></p>
      )}
      {sent ? (
        <p className="note">If an account exists for {email}, we've e-mailed a link to set a new password.</p>
      ) : (
        <form onSubmit={submit}>
          <label className="field">Email<input type="email" autoComplete="email" required value={email} onChange={(e) => setEmail(e.target.value)} /></label>
          {!forgot && (
            <label className="field">Password<input type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} /></label>
          )}
          {err && <p className="error">{err}</p>}
          <button className="full" type="submit">{forgot ? "E-mail me a reset link" : "Sign in"}</button>
        </form>
      )}
      <p className="row between small">
        <button className="link" onClick={() => { setForgot(!forgot); setSent(false); setErr(""); }}>
          {forgot ? "Back to sign in" : "Forgot your password?"}
        </button>
        <Link to="/signup">New here? Subscribe</Link>
      </p>
    </Shell>
  );
}

export function SignUp({ onSignIn }: { onSignIn: OnSignIn }) {
  const [opts, setOpts] = useState<any>(null);
  const [f, setF] = useState({ name: "", email: "", password: "", title: "", research_interests: "", report_frequency: "monthly" });
  const [specialty, setSpecialty] = useState("");
  const [plan, setPlan] = useState("");
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(() => { api("/public/signup-options").then((o) => { setOpts(o); setPlan(String(o.plans[0]?.id ?? "")); }); }, []);
  const set = (k: string) => (e: any) => setF({ ...f, [k]: e.target.value });

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setErr(""); setBusy(true);
    try {
      const r = await api("/auth/signup", { body: { ...f, specialty_ids: [Number(specialty)], plan_id: plan ? Number(plan) : null } });
      setToken(r.token);
      if (r.checkout_url) { window.location.href = r.checkout_url; return; }  // pay by card on Stripe
      onSignIn(r.user);  // the app then shows the new client their subscription page
    } catch (e: any) { setErr(e.message); setBusy(false); }
  };

  if (!opts) return null;
  if (!opts.open) {
    return <Shell title="Registration is by invitation"><p>Please contact Innovastat to open an account.</p><Link to="/signin">Back to sign in</Link></Shell>;
  }
  const card = opts.billing_mode === "stripe";
  return (
    <Shell title="Subscribe as a researcher">
      <p className="muted">Our AI agent and scientific team follow your specialty every month. You receive full research proposals
        ready to conduct, a news and guidelines briefing, and a live view of your projects' progress.</p>
      <form onSubmit={submit}>
        <label className="field">Full name<input required value={f.name} onChange={set("name")} /></label>
        <label className="field">Email<input type="email" required value={f.email} onChange={set("email")} /></label>
        <label className="field">Password (at least 10 characters)<input type="password" autoComplete="new-password" required minLength={10} value={f.password} onChange={set("password")} /></label>
        <label className="field">Specialty or subspecialty<select required value={specialty} onChange={(e) => setSpecialty(e.target.value)}>
          <option value="">Choose…</option>
          {opts.specialties.filter((s: any) => !s.parent_id).map((s: any) => [
            <option key={s.id} value={s.id}>{s.name} (with all its subspecialties)</option>,
            ...opts.specialties.filter((c: any) => c.parent_id === s.id).map((c: any) => <option key={c.id} value={c.id}>&nbsp;&nbsp;&nbsp;{c.name} only</option>),
          ])}</select></label>
        <label className="field">Position (e.g. Consultant cardiologist)<input value={f.title} onChange={set("title")} /></label>
        <label className="field">Research interests<input value={f.research_interests} onChange={set("research_interests")} placeholder="Helps us choose proposals for you" /></label>
        <label className="field">How often do you want your proposals report?<select value={f.report_frequency} onChange={set("report_frequency")}>
          {Object.entries(FREQUENCY_LABEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></label>
        {opts.plans.length > 0 && (
          <div className="field">Plan
            <div className="plans">{opts.plans.map((p: any) => (
              <label key={p.id} className={`plan ${plan === String(p.id) ? "on" : ""}`}>
                <input type="radio" name="plan" checked={plan === String(p.id)} onChange={() => setPlan(String(p.id))} />
                <b>{p.name}</b><span>{price(p)}</span>
              </label>
            ))}</div>
          </div>
        )}
        {err && <p className="error">{err}</p>}
        <button className="full" type="submit" disabled={busy}>{card ? "Continue to payment" : "Create my account"}</button>
        {!card && <p className="small muted">We will contact you to arrange payment; your subscription starts once it is confirmed.</p>}
      </form>
      <p className="small"><Link to="/signin">Already have an account? Sign in</Link></p>
    </Shell>
  );
}

const ACTIONS: Record<string, { label: string; button: string; done: string }> = {
  accept: { label: "Accept this proposal", button: "Confirm: I accept", done: "Thank you. We will register the project and you can follow its progress on your Innovastat page." },
  changes: { label: "Request changes", button: "Send my request", done: "Thank you. Our team will revise the proposal and send you the new version." },
  decline: { label: "Decline", button: "Confirm: I decline", done: "Thank you for letting us know. We will not pursue this proposal with you." },
};

/** The page behind the Accept / Request changes / Decline buttons in the report e-mail. No sign-in needed. */
export function Respond() {
  const { token } = useParams();
  const [params] = useSearchParams();
  const [p, setP] = useState<any>(null);
  const [action, setAction] = useState(ACTIONS[params.get("a") ?? ""] ? params.get("a")! : "accept");
  const [comment, setComment] = useState("");
  const [err, setErr] = useState("");
  const [done, setDone] = useState("");
  const [show, setShow] = useState(false);
  useEffect(() => { api(`/public/respond/${token}`).then(setP).catch((e) => setErr(e.message)); }, [token]);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setErr("");
    try { await api(`/public/respond/${token}`, { body: { action, comment } }); setDone(ACTIONS[action].done); }
    catch (e: any) { setErr(e.message); }
  };
  if (done) return <Shell title="Your answer is recorded"><p>{done}</p><Link to="/">Go to Innovastat</Link></Shell>;
  if (!p) return <Shell title="Research proposal">{err ? <p className="error">{err}</p> : <p className="muted">Loading…</p>}<Link to="/">Go to Innovastat</Link></Shell>;
  return (
    <Shell title={p.title} wide>
      <p className="muted">{(STUDY_LABEL[p.study_type] ?? p.study_type)} · prepared for {p.client}</p>
      <button className="link" onClick={() => setShow(!show)}>{show ? "Hide the proposal" : "Read the full proposal"}</button>
      {show && <ProposalBody content={p.content} />}
      <form onSubmit={submit} className="respond">
        <div className="tabs">{Object.entries(ACTIONS).map(([k, a]) => (
          <button type="button" key={k} className={action === k ? "on" : ""} onClick={() => setAction(k)}>{a.label}</button>
        ))}</div>
        <label className="field">{action === "changes" ? "What would you like changed?" : "Comment (optional)"}
          <textarea rows={3} required={action === "changes"} value={comment} onChange={(e) => setComment(e.target.value)} /></label>
        {err && <p className="error">{err}</p>}
        <button className={`full ${action === "accept" ? "approve" : ""}`} type="submit">{ACTIONS[action].button}</button>
      </form>
    </Shell>
  );
}

export function SetPassword({ onSignIn }: { onSignIn: OnSignIn }) {
  const [params] = useSearchParams();
  const nav = useNavigate();
  const invite = params.get("kind") !== "reset";
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [err, setErr] = useState("");

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setErr("");
    if (password !== confirm) return setErr("The passwords don't match.");
    try {
      const r = await api<{ token: string | null; user: User }>("/auth/set-password", { body: { token: params.get("token"), password } });
      if (r.token) {
        setToken(r.token);
        onSignIn(r.user);
      }
      nav("/");
    } catch (e: any) { setErr(e.message); }
  };
  return (
    <Shell title={invite ? "Welcome! Choose your password" : "Choose a new password"}>
      <form onSubmit={submit}>
        <label className="field">New password (at least 10 characters)<input type="password" autoComplete="new-password" required minLength={10} value={password} onChange={(e) => setPassword(e.target.value)} /></label>
        <label className="field">Confirm password<input type="password" autoComplete="new-password" required value={confirm} onChange={(e) => setConfirm(e.target.value)} /></label>
        {err && <p className="error">{err}</p>}
        <button className="full" type="submit">Set password and sign in</button>
      </form>
    </Shell>
  );
}
