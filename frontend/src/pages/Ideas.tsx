import { useState } from "react";
import { Link } from "react-router-dom";
import { api, DATA_LABEL, Item, Specialty, STUDY_LABEL, User } from "../api";
import { Badge, Err, PicoTable, Scores, SourceLink, useLoad, usePoll } from "../components";

/** One ranked idea, with its scores and the action to get a full proposal. */
export function IdeaRow({ idea, canAct, onChange }: { idea: Item; canAct: boolean; onChange: () => void }) {
  const [err, setErr] = useState("");
  const act = async (path: string) => {
    setErr("");
    try { await api(path, { method: "POST" }); onChange(); } catch (e: any) { setErr(e.message); }
  };
  return (
    <div className="idea">
      <div className="idea-head">
        <div>
          {idea.rank && <span className="rank">#{idea.rank}</span>} <strong>{idea.title}</strong>{" "}
          <span className="tag plain">{STUDY_LABEL[idea.study_type] ?? idea.study_type}</span>{" "}
          {idea.data_source && <span className={`tag plain data-${idea.data_source}`} title="Where the data comes from">{DATA_LABEL[idea.data_source]}</span>}{" "}
          {idea.origin === "team" && <span className="tag">Team idea</span>}
        </div>
        <div className="row">
          <Scores scores={idea.scores} compact /> <span className="overall" title="Mean of the four scores">{idea.overall.toFixed(1)}</span>
          {idea.proposal_id ? <Link to={`/proposals/${idea.proposal_id}`}><Badge status={idea.proposal_status} /></Link>
            : canAct && <button className="secondary" onClick={() => act(`/ideas/${idea.id}/proposal`)}>Prepare proposal</button>}
        </div>
      </div>
      <details>
        <summary>Details</summary>
        <p className="small muted">{idea.specialty}{idea.period ? ` · ${idea.period}` : ""}{idea.gap_title ? ` · gap: ${idea.gap_title}` : ""} · about {idea.estimated_duration_months} months</p>
        <Scores scores={idea.scores} />
        <p className="small muted">{idea.score_rationale}</p>
        <h3>Research question</h3><p className="pre">{idea.research_question}</p>
        <PicoTable pico={idea.pico} />
        <h3>Design</h3><p className="pre">{idea.design_summary}</p>
        <h3>Rationale and novelty</h3><p className="pre">{idea.rationale}</p>
        {idea.data_requirements && <><h3>What the researcher must have or provide</h3><p className="pre">{idea.data_requirements}</p></>}
        <h3>Feasibility</h3><p className="pre">{idea.feasibility}</p>
        {canAct && !idea.proposal_id && <button className="link" onClick={() => act(`/ideas/${idea.id}/archive`)}>Remove from the list</button>}
      </details>
      <Err>{err}</Err>
    </div>
  );
}

const VERDICT: Record<string, string> = { proceed: "Proceed", revise: "Revise first", do_not_proceed: "Do not proceed" };

export default function Ideas({ me }: { me: User }) {
  const [specialty, setSpecialty] = useState("");
  const [text, setText] = useState("");
  const [kind, setKind] = useState("");
  const [source, setSource] = useState("");
  const [err, setErr] = useState("");
  const specs = useLoad<Specialty[]>(() => api("/specialties"));
  const ideas = useLoad<Item[]>(() => api(`/ideas${specialty ? `?specialty_id=${specialty}` : ""}`), [specialty]);
  const tasks = useLoad<Item[]>(() => api("/tasks"));
  const busy = !!tasks.data?.some((t) => t.status === "running") || !!ideas.data?.some((i) => i.proposal_status === "generating");
  usePoll(() => { tasks.reload(); ideas.reload(); }, busy);
  const canAct = me.role !== "supervisor";

  const check = async () => {
    setErr("");
    try { await api("/ideas/check", { body: { specialty_id: Number(specialty), text } }); setText(""); tasks.reload(); ideas.reload(); }
    catch (e: any) { setErr(e.message); }
  };
  return (
    <>
      <h1>Research ideas</h1>
      <div className="row">
        <select value={specialty} onChange={(e) => setSpecialty(e.target.value)}>
          <option value="">Every specialty</option>
          {specs.data?.map((s) => <option key={s.id} value={s.id}>{s.full_name}</option>)}
        </select>
        <select value={kind} onChange={(e) => setKind(e.target.value)}>
          <option value="">Every study type</option>
          {[...new Set(ideas.data?.map((i) => i.study_type))].map((k) => <option key={k} value={k}>{STUDY_LABEL[k] ?? k}</option>)}
        </select>
        <select value={source} onChange={(e) => setSource(e.target.value)}>
          <option value="">Any data source</option>
          {Object.entries(DATA_LABEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </select>
      </div>
      <div className="row" style={{ marginTop: ".5rem" }}>
        <span className="muted small">Ranked by the mean of novelty, publishability, strength and applicability (each out of 10). Clients never see this list.</span>
      </div>

      <div className="card" style={{ marginTop: "1rem" }}>
        <h2>Have your own idea? Ask the agent to check it</h2>
        <p className="muted small">The agent searches for existing work, assesses validity and novelty, scores the idea, and adds it to the list below.</p>
        <textarea rows={3} value={text} onChange={(e) => setText(e.target.value)} placeholder="Describe the idea: question, population, design…" />
        <div className="row" style={{ marginTop: ".5rem" }}>
          <button disabled={!specialty || text.trim().length < 20} onClick={check}>Run validity and novelty check</button>
          {!specialty && <span className="muted small">Choose a specialty above first.</span>}
        </div>
        <Err>{err}</Err>
        {tasks.data?.map((t) => (
          <div key={t.id} className="history">
            <div className="row between"><strong>{t.input.length > 110 ? `${t.input.slice(0, 110)}…` : t.input}</strong>
              {t.status === "done" ? <span className={`badge s-${t.output.verdict === "proceed" ? "approved" : t.output.verdict === "revise" ? "pending_coordinator" : "rejected"}`}>{VERDICT[t.output.verdict]}</span> : <Badge status={t.status} />}</div>
            <div className="small muted">{t.specialty} · asked by {t.requested_by}</div>
            {t.error && <p className="error">{t.error}</p>}
            {t.status === "done" && (
              <details>
                <summary>Read the assessment</summary>
                <h3>Validity</h3><p className="pre">{t.output.validity}</p>
                <h3>Novelty ({t.output.overlap_level} overlap with existing work)</h3><p className="pre">{t.output.novelty_assessment}</p>
                <div>{t.output.existing?.map((x: any) => <SourceLink key={x.source_id} id={x.source_id} sources={{ [x.source_id]: x.url }} />)}</div>
                {t.output.concerns?.length > 0 && <><h3>Concerns</h3><ul>{t.output.concerns.map((c: string, i: number) => <li key={i}>{c}</li>)}</ul></>}
                {t.output.suggested_refinements?.length > 0 && <><h3>Suggested refinements</h3><ul>{t.output.suggested_refinements.map((c: string, i: number) => <li key={i}>{c}</li>)}</ul></>}
              </details>
            )}
          </div>
        ))}
      </div>

      <div className="card">
        {ideas.data?.length === 0 && <p className="muted">No ideas yet. They appear after a monthly run.</p>}
        {ideas.data?.filter((i) => (!kind || i.study_type === kind) && (!source || i.data_source === source))
          .map((i) => <IdeaRow key={i.id} idea={i} canAct={canAct} onChange={ideas.reload} />)}
      </div>
    </>
  );
}
