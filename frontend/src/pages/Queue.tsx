import { useState } from "react";
import { Link } from "react-router-dom";
import { api, Item, STATUS_LABEL, STUDY_LABEL, User } from "../api";
import { Badge, useLoad, usePoll } from "../components";

const HINT: Record<string, string> = {
  pending_coordinator: "Review", pending_supervisor: "Decide", changes_requested: "Revise for the client",
  accepted: "Register the project", failed: "Regenerate",
};

function Table({ items }: { items: Item[] }) {
  return (
    <table className="list">
      <thead><tr><th>Item</th><th>Specialty</th><th>Client</th><th>Status</th><th>Next step</th></tr></thead>
      <tbody>{items.map((i) => (
        <tr key={`${i.type}${i.id}`}>
          <td><Link to={`/${i.type}s/${i.id}`}>{i.title}</Link>
            <div className="small muted">{i.type === "briefing" ? "News and guidelines briefing" : `${(STUDY_LABEL[i.study_type] ?? i.study_type)} proposal · v${i.version}${i.rank ? ` · ranked #${i.rank}` : ""}`}</div></td>
          <td>{i.specialty}</td><td>{i.client ?? (i.type === "proposal" ? <span className="muted">not assigned</span> : "All subscribers")}</td>
          <td><Badge status={i.status} /></td><td>{HINT[i.status] ?? ""}</td>
        </tr>
      ))}</tbody>
    </table>
  );
}

export default function Queue({ me }: { me: User }) {
  const [tab, setTab] = useState("mine");
  const [filter, setFilter] = useState("");
  const mine = useLoad<Item[]>(() => api("/queue"));
  const all = useLoad<Item[]>(async () => [...(await api<Item[]>("/proposals")), ...(await api<Item[]>("/briefings"))]);
  usePoll(() => { mine.reload(); if (tab === "all") all.reload(); }, true, 10000);
  const rows = (all.data ?? []).filter((i) => !filter || i.status === filter);
  return (
    <>
      <h1>{me.role === "supervisor" ? "Waiting for your decision" : "My queue"}</h1>
      <div className="tabs">
        <button className={tab === "mine" ? "on" : ""} onClick={() => setTab("mine")}>Waiting for me ({mine.data?.length ?? 0})</button>
        <button className={tab === "all" ? "on" : ""} onClick={() => setTab("all")}>All proposals and briefings</button>
      </div>
      {tab === "mine" && (mine.data?.length ? <Table items={mine.data} /> : <p className="empty">Nothing is waiting for you.</p>)}
      {tab === "all" && (
        <>
          <select value={filter} onChange={(e) => setFilter(e.target.value)}>
            <option value="">Every status</option>
            {["pending_coordinator", "pending_supervisor", "approved", "sent", "changes_requested", "accepted", "declined", "rejected"].map((s) => <option key={s} value={s}>{STATUS_LABEL[s]}</option>)}
          </select>
          <div style={{ height: ".6rem" }} />
          {rows.length ? <Table items={rows} /> : <p className="empty">Nothing here.</p>}
        </>
      )}
    </>
  );
}
