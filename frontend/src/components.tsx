import { useEffect, useRef } from "react";
import { Link } from "react-router-dom";
import { Item, Pico, STATUS_LABEL, TYPE_LABEL } from "./api";

export const Badge = ({ status }: { status: string }) => (
  <span className={`badge s-${status}`}>{STATUS_LABEL[status] ?? status}</span>
);

const STAGE: Record<string, number> = { generating: 0, failed: 0, pending_researcher: 1, pending_admin: 2, approved: 3 };

/** AI draft -> researcher review -> admin approval progress. */
export const Steps = ({ status }: { status: string }) => {
  const stage = STAGE[status] ?? -1;
  return (
    <div className="steps">
      {["AI draft", "Researcher review", "Admin approval"].map((label, i) => (
        <span key={label} className={`step ${i < stage ? "done" : ""} ${i === stage ? "current" : ""}`}>{label}</span>
      ))}
      {status === "rejected" && <span className="step rejected">Rejected</span>}
    </div>
  );
};

export const ItemLink = ({ item }: { item: Item }) => (
  <Link to={`/items/${item.type}/${item.id}`}>{item.title}</Link>
);

export const TypeTag = ({ type }: { type: keyof typeof TYPE_LABEL }) => <span className="tag">{TYPE_LABEL[type]}</span>;

export function PicoTable({ pico }: { pico: Pico }) {
  return (
    <table className="pico">
      <tbody>
        <tr><th>Population</th><td>{pico.population}</td></tr>
        <tr><th>Intervention / exposure</th><td>{pico.intervention_or_exposure}</td></tr>
        <tr><th>Comparison</th><td>{pico.comparison}</td></tr>
        <tr><th>Outcomes</th><td>{pico.outcomes}</td></tr>
      </tbody>
    </table>
  );
}

/** Re-run `fn` every few seconds while `active` (the AI agent is still working). */
export function usePoll(fn: () => void, active: boolean, ms = 3000) {
  const saved = useRef(fn);
  saved.current = fn;
  useEffect(() => {
    if (!active) return;
    const t = setInterval(() => saved.current(), ms);
    return () => clearInterval(t);
  }, [active, ms]);
}

export const SourceLink = ({ id }: { id: string }) => {
  const href = id.startsWith("PMID:") ? `https://pubmed.ncbi.nlm.nih.gov/${id.slice(5)}/`
    : id.startsWith("NCT") ? `https://clinicaltrials.gov/study/${id}`
    : id.startsWith("CRD") ? `https://www.crd.york.ac.uk/prospero/display_record.php?RecordID=${id.slice(3)}` : undefined;
  return href ? <a className="src" href={href} target="_blank" rel="noreferrer">{id}</a> : <span className="src">{id}</span>;
};
