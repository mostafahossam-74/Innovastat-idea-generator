import { useEffect, useState } from "react";
import { Navigate, NavLink, Route, Routes } from "react-router-dom";
import { api, setUserId, User } from "./api";
import Dashboard from "./pages/Dashboard";
import Queue from "./pages/Queue";
import RunDetail from "./pages/RunDetail";
import ItemDetail from "./pages/ItemDetail";
import Network from "./pages/Network";
import DoctorInbox from "./pages/DoctorInbox";

function SignIn({ onSignIn }: { onSignIn: (u: User) => void }) {
  const [users, setUsers] = useState<User[]>([]);
  const [error, setError] = useState("");
  useEffect(() => { api<User[]>("/users").then(setUsers).catch((e) => setError(e.message)); }, []);
  return (
    <div className="signin">
      <h1>Innovastat Research Idea Network</h1>
      <p className="muted">Demo sign-in: choose an account. Production deployments need real authentication.</p>
      {error && <p className="error">Cannot reach the API: {error}. Is the backend running?</p>}
      {(["admin", "researcher", "doctor"] as const).map((role) => (
        <div key={role} className="card">
          <h3 className="cap">{role}s</h3>
          {users.filter((u) => u.role === role).map((u) => (
            <button key={u.id} className="user-btn" onClick={() => { setUserId(u.id); onSignIn(u); }}>
              <strong>{u.name}</strong>
              <span className="muted">{[u.title, u.specialty].filter(Boolean).join(" · ")}</span>
            </button>
          ))}
        </div>
      ))}
    </div>
  );
}

export default function App() {
  const [me, setMe] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);
  useEffect(() => {
    api<User>("/me").then(setMe).catch(() => setUserId(null)).finally(() => setLoading(false));
  }, []);

  if (loading) return null;
  if (!me) return <SignIn onSignIn={setMe} />;

  const team = me.role !== "doctor";
  return (
    <div className="layout">
      <nav className="nav">
        <div className="brand">Innovastat<span>Idea Network</span></div>
        {team ? (
          <>
            <NavLink to="/" end>Dashboard</NavLink>
            <NavLink to="/queue">My review queue</NavLink>
            <NavLink to="/network">Specialties &amp; doctors</NavLink>
          </>
        ) : (
          <NavLink to="/" end>My research ideas</NavLink>
        )}
        <div className="me">
          <div>{me.name}</div>
          <div className="muted cap">{me.role}{me.specialty ? ` · ${me.specialty}` : ""}</div>
          <button className="link" onClick={() => { setUserId(null); setMe(null); }}>Sign out</button>
        </div>
      </nav>
      <main className="main">
        <Routes>
          {team ? (
            <>
              <Route path="/" element={<Dashboard me={me} />} />
              <Route path="/queue" element={<Queue me={me} />} />
              <Route path="/runs/:id" element={<RunDetail me={me} />} />
              <Route path="/items/:type/:id" element={<ItemDetail me={me} />} />
              <Route path="/network" element={<Network me={me} />} />
            </>
          ) : (
            <Route path="/" element={<DoctorInbox />} />
          )}
          <Route path="*" element={<Navigate to="/" />} />
        </Routes>
      </main>
    </div>
  );
}
