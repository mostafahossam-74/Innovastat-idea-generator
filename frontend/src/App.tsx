import { useEffect, useState } from "react";
import { Navigate, NavLink, Route, Routes, useLocation } from "react-router-dom";
import { api, hasToken, ROLE_LABEL, setOnUnauthorized, setToken, User } from "./api";
import { usePoll } from "./components";
import { Respond, SetPassword, SignIn, SignUp } from "./pages/Auth";
import { ClientBriefings, ClientProposals, SubscriptionPage } from "./pages/Client";
import Clients from "./pages/Clients";
import Dashboard from "./pages/Dashboard";
import Home from "./pages/Home";
import { DEMO } from "./demo";
import Ideas from "./pages/Ideas";
import Notifications from "./pages/Notifications";
import Profile from "./pages/Profile";
import { ProjectDetail, Projects } from "./pages/Projects";
import Queue from "./pages/Queue";
import Review from "./pages/Review";
import RunDetail from "./pages/RunDetail";
import Team from "./pages/Team";

export default function App() {
  const [me, setMe] = useState<User | null>(null);
  const [loading, setLoading] = useState(hasToken());
  const [unread, setUnread] = useState(0);
  const location = useLocation();

  useEffect(() => {
    setOnUnauthorized(() => setMe(null));
    if (hasToken()) api<User>("/me").then(setMe).catch(() => {}).finally(() => setLoading(false));
  }, []);
  const staff = !!me && me.role !== "client";
  const loadUnread = () => { if (staff) api("/notifications").then((r) => setUnread(r.unread)).catch(() => {}); };
  useEffect(loadUnread, [me]);
  usePoll(loadUnread, staff, 30000);

  const banner = DEMO ? <div className="demo-bar">Prototype with sample data. Nothing is sent, charged or saved.</div> : null;
  if (loading) return null;
  // Links from e-mails always open their own page, even in a browser where someone is signed in.
  if (location.pathname === "/set-password") return <SetPassword onSignIn={setMe} />;
  if (location.pathname.startsWith("/respond/")) return <>{banner}<Routes><Route path="/respond/:token" element={<Respond />} /></Routes></>;
  if (!me) {
    return (
      <>
        {banner}
        <Routes>
          <Route path="/" element={<Home />} />
          <Route path="/signup" element={<SignUp onSignIn={setMe} />} />
          <Route path="*" element={<SignIn onSignIn={setMe} />} />
        </Routes>
      </>
    );
  }

  const signOut = async () => {
    await api("/auth/logout", { method: "POST" }).catch(() => {});
    setToken(null);
    setMe(null);
  };
  const refreshMe = () => api<User>("/me").then(setMe);
  return (
    <>
    {banner}
    <div className="layout">
      <nav className="nav">
        <div className="brand">Innovastat<span>Research Network</span></div>
        {staff ? (
          <>
            <NavLink to="/" end>Dashboard</NavLink>
            <NavLink to="/queue">My queue</NavLink>
            <NavLink to="/ideas">Ideas</NavLink>
            <NavLink to="/projects">Projects</NavLink>
            <NavLink to="/clients">Clients</NavLink>
            <NavLink to="/team">Specialties &amp; team</NavLink>
            <NavLink to="/notifications">Notifications{unread > 0 && <span className="count">{unread}</span>}</NavLink>
          </>
        ) : (
          <>
            <NavLink to="/" end>My projects</NavLink>
            <NavLink to="/proposals">Proposals</NavLink>
            <NavLink to="/briefings">Briefings</NavLink>
            <NavLink to="/subscription">Subscription</NavLink>
          </>
        )}
        <div className="me">
          <NavLink to="/profile" className="me-link">
            <div>{me.name}</div>
            <div className="muted">{ROLE_LABEL[me.role]}</div>
          </NavLink>
          <button className="link" onClick={signOut}>Sign out</button>
        </div>
      </nav>
      <main className="main">
        <Routes>
          {staff ? (
            <>
              <Route path="/" element={<Dashboard me={me} />} />
              <Route path="/queue" element={<Queue me={me} />} />
              <Route path="/runs/:id" element={<RunDetail me={me} />} />
              <Route path="/ideas" element={<Ideas me={me} />} />
              <Route path="/briefings/:id" element={<Review kind="briefing" me={me} />} />
              <Route path="/proposals/:id" element={<Review kind="proposal" me={me} />} />
              <Route path="/clients" element={<Clients me={me} />} />
              <Route path="/team" element={<Team me={me} />} />
              <Route path="/notifications" element={<Notifications onRead={loadUnread} />} />
            </>
          ) : (
            <>
              <Route path="/" element={<Projects me={me} />} />
              <Route path="/proposals" element={<ClientProposals />} />
              <Route path="/briefings" element={<ClientBriefings me={me} />} />
              <Route path="/subscription" element={<SubscriptionPage me={me} onChange={refreshMe} />} />
              <Route path="/signup" element={<Navigate to="/subscription" />} />
            </>
          )}
          <Route path="/projects" element={<Projects me={me} />} />
          <Route path="/projects/:id" element={<ProjectDetail me={me} />} />
          <Route path="/profile" element={<Profile me={me} onSaved={setMe} />} />
          <Route path="*" element={<Navigate to="/" />} />
        </Routes>
      </main>
    </div>
    </>
  );
}
