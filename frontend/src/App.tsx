import { useEffect, useState } from "react";
import { Navigate, NavLink, Route, Routes, useLocation } from "react-router-dom";
import { api, hasToken, setOnUnauthorized, setToken, User } from "./api";
import { usePoll } from "./components";
import { SetPassword, SignIn, SignUp } from "./pages/Auth";
import Dashboard from "./pages/Dashboard";
import DoctorInbox from "./pages/DoctorInbox";
import ItemDetail from "./pages/ItemDetail";
import Network from "./pages/Network";
import Notifications from "./pages/Notifications";
import Profile from "./pages/Profile";
import Queue from "./pages/Queue";
import RunDetail from "./pages/RunDetail";

export default function App() {
  const [me, setMe] = useState<User | null>(null);
  const [loading, setLoading] = useState(hasToken());
  const [unread, setUnread] = useState(0);
  const location = useLocation();

  useEffect(() => {
    setOnUnauthorized(() => setMe(null));
    if (hasToken()) api<User>("/me").then(setMe).catch(() => {}).finally(() => setLoading(false));
  }, []);
  const loadUnread = () => { if (me) api("/notifications").then((r) => setUnread(r.unread)).catch(() => {}); };
  useEffect(loadUnread, [me]);
  usePoll(loadUnread, !!me, 30000);

  if (loading) return null;
  // Invite and reset links always open the set-password page, even in a browser where someone is signed in.
  if (location.pathname === "/set-password") return <SetPassword onSignIn={setMe} />;
  if (!me) {
    return (
      <Routes>
        <Route path="/signup" element={<SignUp />} />
        <Route path="/set-password" element={<SetPassword onSignIn={setMe} />} />
        <Route path="*" element={<SignIn onSignIn={setMe} />} />
      </Routes>
    );
  }

  const signOut = async () => {
    await api("/auth/logout", { method: "POST" }).catch(() => {});
    setToken(null);
    setMe(null);
  };
  const team = me.role !== "doctor";
  return (
    <div className="layout">
      <nav className="nav">
        <div className="brand">Innovastat<span>Idea Network</span></div>
        {team ? (
          <>
            <NavLink to="/" end>Dashboard</NavLink>
            <NavLink to="/queue">My review queue</NavLink>
            <NavLink to="/network">Specialties &amp; people</NavLink>
          </>
        ) : (
          <NavLink to="/" end>My research ideas</NavLink>
        )}
        <NavLink to="/notifications">Notifications{unread > 0 && <span className="count">{unread}</span>}</NavLink>
        <div className="me">
          <NavLink to="/profile" className="me-link">
            <div>{me.name}</div>
            <div className="muted cap">{me.role}{me.specialty ? ` · ${me.specialty}` : ""}</div>
          </NavLink>
          <button className="link" onClick={signOut}>Sign out</button>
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
          <Route path="/notifications" element={<Notifications onRead={loadUnread} />} />
          <Route path="/profile" element={<Profile me={me} onSaved={setMe} />} />
          <Route path="*" element={<Navigate to="/" />} />
        </Routes>
      </main>
    </div>
  );
}
