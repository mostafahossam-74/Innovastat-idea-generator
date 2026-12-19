import { useEffect, useState } from "react";
import { api, STUDY_LABEL } from "../api";
import { Badge, PicoTable } from "../components";
import { ProposalBody } from "./ItemDetail";

export default function DoctorInbox() {
  const [items, setItems] = useState<any[] | null>(null);
  const [open, setOpen] = useState<number | null>(null);
  const [notes, setNotes] = useState<Record<number, string>>({});
  const load = () => api("/doctor/ideas").then(setItems);
  useEffect(() => { load(); }, []);

  const respond = async (id: number, accept: boolean) => {
    await api(`/assignments/${id}/respond`, { body: { accept, note: notes[id] ?? "" } });
    load();
  };
  if (!items) return null;

  return (
    <>
      <h1>My research ideas</h1>
      <p className="muted">Each month Innovastat's AI agent scans new literature in your specialty, and our research team vets the gaps and study ideas it finds.
        Accept an idea and we'll prepare a full research proposal for you.</p>
      {items.length === 0 && <div className="card muted">No ideas yet. New ideas arrive after each monthly review.</div>}
      {items.map((a) => (
        <div key={a.id} className="card">
          <div className="row between">
            <div><span className="tag">{STUDY_LABEL[a.idea.study_type]}</span> <span className="muted">≈ {a.idea.estimated_duration_months} months</span></div>
            <Badge status={a.proposal_status ?? a.response} />
          </div>
          <h2 className="clickable" onClick={() => setOpen(open === a.id ? null : a.id)}>{a.idea.title}</h2>
          <p>{a.idea.research_question}</p>
          {open === a.id && (
            <>
              <h3>The research gap</h3><p>{a.gap.description}</p><p className="muted">{a.gap.why_it_matters}</p>
              <PicoTable pico={a.idea.pico} />
              <h3>Design</h3><p>{a.idea.design_summary}</p>
              <h3>Why this study</h3><p>{a.idea.rationale}</p>
              <h3>What you'd need</h3><p>{a.idea.feasibility}</p>
            </>
          )}
          {a.response === "pending" && (
            <div className="row">
              <input placeholder="Optional note to the research team" value={notes[a.id] ?? ""} onChange={(e) => setNotes({ ...notes, [a.id]: e.target.value })} />
              <button className="approve" onClick={() => respond(a.id, true)}>I'm interested: prepare a proposal</button>
              <button className="secondary" onClick={() => respond(a.id, false)}>Not for me</button>
            </div>
          )}
          {a.proposal_status === "in_preparation" && <p className="note">Your proposal is being prepared and reviewed by our research team.</p>}
          {a.proposal && (
            <details className="delivered" open>
              <summary><strong>Your research proposal: {a.proposal.title}</strong></summary>
              <ProposalBody p={a.proposal} />
            </details>
          )}
          {open !== a.id && <button className="link" onClick={() => setOpen(a.id)}>Show details</button>}
        </div>
      ))}
    </>
  );
}
