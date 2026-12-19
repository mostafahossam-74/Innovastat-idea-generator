import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api, Run, STUDY_LABEL, User } from "../api";
import { Badge, usePoll } from "../components";

export default function RunDetail({ me }: { me: User }) {
  const { id } = useParams();
  const [run, setRun] = useState<Run | null>(null);
  const [tab, setTab] = useState<"pipeline" | "records">("pipeline");
  const load = () => api<Run>(`/runs/${id}`).then(setRun);
  useEffect(() => { load(); }, [id]);
  const busy = !!run && (!!run.activity || run.status === "running" || !!run.gaps?.some((g) => g.ideas_activity));
  usePoll(load, busy);
  if (!run) return null;

  const regenGaps = async () => { await api(`/items/run/${run.id}/regenerate`, { method: "POST" }); load(); };

  return (
    <>
      <p><Link to="/">← Dashboard</Link></p>
      <h1>{run.specialty} — {run.period}</h1>
      <div className="row"><Badge status={run.status} />{run.activity && <span className="activity">{run.activity}…</span>}</div>
      {run.error && <p className="error">{run.error}</p>}
      {run.source_errors.length > 0 && <p className="warn">Some sources could not be searched: {run.source_errors.join("; ")}</p>}

      <div className="tabs">
        <button className={tab === "pipeline" ? "on" : ""} onClick={() => setTab("pipeline")}>Pipeline</button>
        <button className={tab === "records" ? "on" : ""} onClick={() => setTab("records")}>Records searched ({run.article_count})</button>
      </div>

      {tab === "records" ? (
        <table className="list">
          <thead><tr><th>Source</th><th>Title</th><th>Journal / registry</th><th>Date</th><th>Type</th></tr></thead>
          <tbody>
            {run.articles!.map((a) => (
              <tr key={a.id}>
                <td><a href={a.url} target="_blank" rel="noreferrer">{a.source === "pubmed" ? `PMID ${a.external_id}` : a.external_id}</a></td>
                <td>{a.title}</td><td>{a.journal}</td><td>{a.published}</td><td>{a.publication_types.join(", ")}</td>
              </tr>
            ))}
          </tbody>
        </table>
      ) : (
        <>
          <section className="card">
            <h2>Step 1 · Literature update</h2>
            {run.digest ? (
              <div className="row between">
                <Link to={`/items/digest/${run.digest.id}`}>{run.digest.title}</Link>
                <Badge status={run.digest.status} />
              </div>
            ) : <p className="muted">Not generated yet.</p>}
          </section>

          <section className="card">
            <div className="row between">
              <h2>Step 2 · Research gaps → Step 3 · Ideas</h2>
              {run.digest?.status === "approved" && !run.activity && (
                <button className="secondary" onClick={regenGaps}>Generate more gaps</button>
              )}
            </div>
            {run.digest?.status !== "approved" && <p className="muted">Gaps are identified once the literature update is approved by the admin.</p>}
            {run.gaps!.map((g) => (
              <div key={g.id} className="gap">
                <div className="row between">
                  <Link to={`/items/gap/${g.id}`}><strong>{g.title}</strong></Link>
                  <Badge status={g.status} />
                </div>
                <div className="muted">{g.gap_type.replaceAll("_", " ")}</div>
                {g.ideas_activity && <div className="activity">{g.ideas_activity}…</div>}
                {g.ideas_error && <div className="error">Idea generation failed: {g.ideas_error}</div>}
                {g.ideas.length > 0 && (
                  <ul className="ideas">
                    {g.ideas.map((i: any) => (
                      <li key={i.id}>
                        <span className="tag">{STUDY_LABEL[i.study_type]}</span>{" "}
                        <Link to={`/items/idea/${i.id}`}>{i.title}</Link> <Badge status={i.status} />
                        {i.assignments.length > 0 && (
                          <span className="muted"> · sent to {i.assignments.length}, accepted by {i.assignments.filter((a: any) => a.response === "accepted").length}</span>
                        )}
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            ))}
          </section>
          {me.role === "admin" && <p className="muted">Approved ideas are sent automatically to every active doctor in {run.specialty}.</p>}
        </>
      )}
    </>
  );
}
