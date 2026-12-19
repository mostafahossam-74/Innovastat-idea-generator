import { FormEvent, useEffect, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { api, setToken, User } from "../api";

type OnSignIn = (u: User) => void;

function Shell({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div className="signin">
      <div className="brand-lg">Innovastat<span>Research Idea Network</span></div>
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
        <Link to="/signup">Doctor? Join the network</Link>
      </p>
    </Shell>
  );
}

export function SignUp() {
  const [specs, setSpecs] = useState<{ id: number; name: string }[]>([]);
  const [f, setF] = useState({ name: "", email: "", password: "", specialty_id: "", title: "", research_interests: "" });
  const [err, setErr] = useState("");
  const [done, setDone] = useState(false);
  useEffect(() => { api("/public/specialties").then(setSpecs); }, []);
  const set = (k: string) => (e: any) => setF({ ...f, [k]: e.target.value });

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setErr("");
    try {
      await api("/auth/signup", { body: { ...f, specialty_id: Number(f.specialty_id) } });
      setDone(true);
    } catch (e: any) { setErr(e.message); }
  };

  if (done) {
    return (
      <Shell title="Thanks for joining">
        <p>Your request has been sent to the Innovastat team. You can sign in once an administrator approves your account, and we'll e-mail you when that happens.</p>
        <Link to="/">Back to sign in</Link>
      </Shell>
    );
  }
  return (
    <Shell title="Join the research network">
      <p className="muted">Each month you'll receive research ideas in your specialty, vetted by our research team. Accept one and we'll prepare a full proposal.</p>
      <form onSubmit={submit}>
        <label className="field">Full name<input required value={f.name} onChange={set("name")} /></label>
        <label className="field">Email<input type="email" required value={f.email} onChange={set("email")} /></label>
        <label className="field">Password (at least 10 characters)<input type="password" autoComplete="new-password" required minLength={10} value={f.password} onChange={set("password")} /></label>
        <label className="field">Specialty<select required value={f.specialty_id} onChange={set("specialty_id")}>
          <option value="">Choose…</option>{specs.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}</select></label>
        <label className="field">Position (e.g. Consultant cardiologist)<input value={f.title} onChange={set("title")} /></label>
        <label className="field">Research interests<input value={f.research_interests} onChange={set("research_interests")} placeholder="Helps us tailor ideas to you" /></label>
        {err && <p className="error">{err}</p>}
        <button className="full" type="submit">Request to join</button>
      </form>
      <p className="small"><Link to="/">Already have an account? Sign in</Link></p>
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
