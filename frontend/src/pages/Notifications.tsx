import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "../api";

interface Note { id: number; title: string; body: string; link: string; read: boolean; created_at: string }

export default function Notifications({ onRead }: { onRead: () => void }) {
  const [notes, setNotes] = useState<Note[] | null>(null);
  const nav = useNavigate();
  const load = () => api("/notifications").then((r) => setNotes(r.items));
  useEffect(() => { load(); }, []);

  const open = async (n: Note) => {
    if (!n.read) { await api("/notifications/read", { body: { ids: [n.id] } }); onRead(); }
    if (n.link) nav(n.link); else load();
  };
  const readAll = async () => { await api("/notifications/read", { body: {} }); onRead(); load(); };
  if (!notes) return null;

  return (
    <>
      <div className="row between">
        <h1>Notifications</h1>
        {notes.some((n) => !n.read) && <button className="secondary" onClick={readAll}>Mark all as read</button>}
      </div>
      {notes.length === 0 && <div className="card muted">No notifications yet.</div>}
      {notes.map((n) => (
        <button key={n.id} className={`notification ${n.read ? "" : "unread"}`} onClick={() => open(n)}>
          <strong>{n.title}</strong>
          {n.body && <span className="pre muted">{n.body}</span>}
          <span className="small muted">{new Date(n.created_at).toLocaleString()}</span>
        </button>
      ))}
    </>
  );
}
