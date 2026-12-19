import { useEffect, useState } from "react";
import { api, Item, User } from "../api";
import { ItemLink, TypeTag, usePoll } from "../components";

export default function Queue({ me }: { me: User }) {
  const [items, setItems] = useState<Item[] | null>(null);
  const load = () => api<Item[]>("/queue").then(setItems).catch(() => {});
  useEffect(() => { load(); }, []);
  usePoll(load, true, 10000);  // new AI drafts arrive in the background
  return (
    <>
      <h1>My review queue</h1>
      <p className="muted">
        {me.role === "researcher"
          ? "AI drafts waiting for your scientific review. Approved items go to the administrator for final approval."
          : "Items the research team approved, waiting for your final decision."}
      </p>
      {items === null ? null : items.length === 0 ? <div className="card muted">Nothing waiting for you. 🎉</div> : (
        <table className="list">
          <thead><tr><th>Type</th><th>Item</th><th>Specialty</th><th>Created</th></tr></thead>
          <tbody>
            {items.map((i) => (
              <tr key={`${i.type}-${i.id}`}>
                <td><TypeTag type={i.type} /></td>
                <td><ItemLink item={i} />{i.type === "proposal" && <div className="muted">for {i.doctor}</div>}</td>
                <td>{i.specialty}</td>
                <td>{new Date(i.created_at).toLocaleDateString()}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </>
  );
}
