import { Link } from "react-router-dom";
import { STUDY_LABEL } from "../api";
import { Scores } from "../components";
import { DEMO } from "../demo";

const STEPS: [string, string][] = [
  ["We scan your specialty", "New publications, registered trials, guideline updates, regulatory news and public dataset releases, every month."],
  ["We find the gaps", "New publications raise a question; we check it against all earlier work, so every gap is a gap in the whole literature. Ideas are scored on novelty, publishability, strength and applicability."],
  ["We write the proposal", "The strongest ideas become full proposals with an evidence report: the current evidence and each main study's findings, strengths and limitations. Our scientific team reviews each one twice."],
  ["You decide", "Accept, ask for changes or decline, straight from the e-mail. Accepted proposals become projects you can follow."],
];
const RECEIVE: [string, string][] = [
  ["A proposals report, on your schedule", "Complete, approved proposals every two weeks, every month or every two months. Each one is offered to you alone while you decide."],
  ["A monthly news and guidelines briefing", "Everything that changed in your specialty, each item dated, cited and critically appraised."],
  ["A live view of your projects", "Every project you accept is tracked from protocol to publication, with the notes our team shares with you."],
  ["Proposals that say what they need from you", "Each one states what you would have to provide: your institution's records, patients to recruit, cost data, or only your time."],
];

/** The public front page: what the service is, for someone deciding whether to subscribe. */
export default function Home() {
  return (
    <div className="home">
      <header className="home-top">
        <div className="brand-lg">Innovastat<span>Research Network</span></div>
        <nav><Link to="/signin">Sign in</Link><Link to="/signup" className="button">Subscribe</Link></nav>
      </header>

      <section className="hero">
        <div>
          <h1>Your next study, found, ranked and written for you every month.</h1>
          <p className="lead">We follow your specialty's literature, trials, guidelines and public datasets. You receive full research
            proposals that fit what you can actually do, a monthly briefing, and a live view of every project you take on with us.</p>
          <div className="row">
            <Link to="/signup" className="button">Subscribe</Link>
            <Link to="/signin" className="button secondary">{DEMO ? "Try the client area" : "Sign in"}</Link>
          </div>
          {DEMO && <p className="small"><Link to="/respond/sample-1?a=accept">See the page a client opens from the report e-mail</Link></p>}
        </div>
        <div className="card">
          <div className="row between"><span className="rank">#1</span><span className="tag">Example</span></div>
          <h3>Outcomes of SGLT2 inhibitors in adults over 80 with preserved ejection fraction</h3>
          <p><span className="tag plain">Retrospective cohort</span> <span className="tag plain data-client_institution">Uses your hospital's records</span></p>
          <Scores scores={{ novelty: 8, publishability: 8, strength: 7, applicability: 10 }} />
        </div>
      </section>

      <section>
        <h2>From the month's evidence to a proposal in your inbox</h2>
        <ol className="how">{STEPS.map(([t, d]) => <li key={t}><strong>{t}</strong><p>{d}</p></li>)}</ol>
      </section>

      <section>
        <h2>What you receive</h2>
        <div className="grid2">{RECEIVE.map(([t, d]) => <div key={t} className="card"><h3>{t}</h3><p className="muted">{d}</p></div>)}</div>
      </section>

      <section>
        <h2>Any kind of study</h2>
        <p className="muted">The design is chosen to fit the question and your setting.</p>
        <p className="types">{Object.entries(STUDY_LABEL).filter(([k]) => k !== "other").map(([k, v]) => <span key={k} className="tag plain">{v}</span>)}</p>
      </section>

      <section className="closing">
        <h2>Start with your specialty</h2>
        <p className="muted">Choose a specialty or subspecialty, a monthly or annual plan, and how often your report arrives.</p>
        <Link to="/signup" className="button">Subscribe</Link>
      </section>
    </div>
  );
}
