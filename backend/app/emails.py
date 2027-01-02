"""The e-mails clients receive: the periodic proposal report and the monthly briefing.

Each is built as plain text and as simple HTML (tables and inline styles only, for mail clients).
"""

from html import escape

from .models import Briefing, Proposal, User
from .notifications import app_url
from .studies import STUDY_TYPES

EVIDENCE_SECTIONS = [
    ("current_evidence", "The current evidence"), ("how_studies_were_analysed", "How the published studies were analysed"),
    ("how_gap_was_identified", "How the gap was identified"), ("path_from_previous_studies", "From previous studies to the gap"),
    ("how_idea_was_derived", "How this idea was derived"), ("what_this_study_adds", "What this study will add"),
]
STUDY_FIELDS = [("design", "Design"), ("summary", "Summary"), ("strengths", "Strengths"), ("limitations", "Limitations")]


def _study_heading(s: dict) -> str:
    where = ", ".join(x for x in (s.get("journal"), s.get("published")) if x)
    return f"{s.get('title') or s.get('source_id')}" + (f" ({where})" if where else "")


def evidence_text(report: dict) -> list[str]:
    out = ["EVIDENCE REPORT", ""]
    for key, label in EVIDENCE_SECTIONS:
        if report.get(key):
            out += [label.upper(), report[key], ""]
    if studies := report.get("key_studies"):
        out += ["MAIN STUDIES", ""]
        for i, s in enumerate(studies, 1):
            out += [f"{i}. {_study_heading(s)}", *[f"   {label}: {s[k]}" for k, label in STUDY_FIELDS if s.get(k)],
                    *([f"   {s['url']}"] if s.get("url") else []), ""]
    return out


def evidence_html(report: dict) -> str:
    out = ['<h3 style="margin:18px 0 4px">Evidence report</h3>']
    for key, label in EVIDENCE_SECTIONS:
        if report.get(key):
            out.append(f'<h4 style="margin:14px 0 2px;color:#0b5c8a">{label}</h4><div>{escape(report[key])}</div>')
    if studies := report.get("key_studies"):
        out.append('<h4 style="margin:14px 0 2px;color:#0b5c8a">Main studies</h4>')
        for s in studies:
            title = escape(s.get("title") or s.get("source_id", ""))
            if s.get("url"):
                title = f'<a href="{escape(s["url"])}">{title}</a>'
            where = escape(", ".join(x for x in (s.get("journal"), s.get("published")) if x))
            rows = "".join(f"<br><b>{label}:</b> {escape(s[k])}" for k, label in STUDY_FIELDS if s.get(k))
            out.append(f'<p style="margin:8px 0"><b>{title}</b><br><span style="color:#5b6b7b">{where}</span>{rows}</p>')
    return "".join(out)


PROPOSAL_SECTIONS = [
    ("background", "Background"), ("rationale_and_gap", "Rationale and research gap"),
    ("objectives", "Objectives"), ("research_question", "Research question"), ("pico", "PICO"),
    ("study_design", "Study design"), ("population_and_eligibility", "Population and eligibility"),
    ("data_sources_or_search_strategy", "Data sources / search strategy"),
    ("required_from_researcher", "What you would need to provide"), ("outcomes", "Outcomes"),
    ("sample_size_or_power", "Sample size / power"), ("statistical_analysis", "Statistical analysis"),
    ("risk_of_bias_and_quality", "Risk of bias and quality"), ("ethics_and_registration", "Ethics and registration"),
    ("timeline", "Timeline"), ("expected_impact", "Expected impact"), ("target_journals", "Target journals"),
    ("references", "References"),
]
PICO_LABELS = [("population", "Population"), ("intervention_or_exposure", "Intervention / exposure"),
               ("comparison", "Comparison"), ("outcomes", "Outcomes")]
BRIEFING_SECTIONS = [("literature", "New studies"), ("guidelines", "Guidelines"), ("news", "News"),
                     ("datasets", "Public datasets")]

STYLE = "font-family:Arial,Helvetica,sans-serif;font-size:15px;line-height:1.5;color:#1c2733"
BUTTON = "display:inline-block;padding:10px 18px;border-radius:6px;text-decoration:none;font-weight:bold;margin:4px 6px 4px 0"


def _lines(key: str, value) -> list[str]:
    if key == "pico":
        return [f"{label}: {value.get(k, '')}" for k, label in PICO_LABELS]
    if key == "timeline":
        return [f"Months {t.get('months', '')} - {t.get('phase', '')}: {t.get('activities', '')}" for t in value]
    if isinstance(value, list):
        return [f"- {v}" for v in value]
    return [str(value)]


def proposal_text(p: Proposal) -> str:
    kind = STUDY_TYPES.get(p.idea.study_type, "")
    out = [p.title, "=" * min(len(p.title), 70), *([f"Study type: {kind}", ""] if kind else [""])]
    if report := p.content.get("evidence_report"):
        out += evidence_text(report)
    for key, label in PROPOSAL_SECTIONS:
        if value := p.content.get(key):
            out += [label.upper(), *_lines(key, value), ""]
    return "\n".join(out)


def proposal_html(p: Proposal) -> str:
    out = [f'<h2 style="margin:28px 0 6px">{escape(p.title)}</h2>'
           f'<div style="color:#5b6b7b">{escape(STUDY_TYPES.get(p.idea.study_type, ""))}</div>']
    if report := p.content.get("evidence_report"):
        out.append(evidence_html(report))
        out.append('<h3 style="margin:22px 0 4px">Study proposal</h3>')
    for key, label in PROPOSAL_SECTIONS:
        if value := p.content.get(key):
            body = "<br>".join(escape(line) for line in _lines(key, value))
            out.append(f'<h4 style="margin:14px 0 2px;color:#0b5c8a">{label}</h4><div>{body}</div>')
    return "".join(out)


def respond_url(token: str, action: str = "") -> str:
    return app_url(f"/respond/{token}" + (f"?a={action}" if action else ""))


def report(client: User, items: list[tuple[Proposal, str]]) -> tuple[str, str, str]:
    """Subject, text and HTML for a report. `items` pairs each proposal with its reply token."""
    n = len(items)
    subject = f"Innovastat: {n} research proposal{'s' if n != 1 else ''} for you"
    intro = (f"Hello {client.name},\n\nYour Innovastat report has {n} research proposal{'s' if n != 1 else ''} "
             "prepared for you and approved by our scientific team. Read each one and tell us whether you "
             "accept it, decline it, or want changes. Each proposal is offered to you alone while you decide.")
    text, html = [intro, ""], [f'<div style="{STYLE}"><p>{escape(intro).replace(chr(10) * 2, "</p><p>")}</p>']
    for p, token in items:
        text += ["-" * 70, proposal_text(p), f"Accept:          {respond_url(token, 'accept')}",
                 f"Request changes: {respond_url(token, 'changes')}", f"Decline:         {respond_url(token, 'decline')}", ""]
        html.append(
            '<hr style="border:none;border-top:1px solid #d5dde5;margin:28px 0">' + proposal_html(p)
            + '<p style="margin-top:18px">'
            f'<a href="{respond_url(token, "accept")}" style="{BUTTON};background:#1a7f4b;color:#fff">Accept</a>'
            f'<a href="{respond_url(token, "changes")}" style="{BUTTON};background:#0b5c8a;color:#fff">Request changes</a>'
            f'<a href="{respond_url(token, "decline")}" style="{BUTTON};background:#eef2f6;color:#1c2733">Decline</a></p>'
        )
    foot = f"You can follow your registered projects at {app_url('/')}"
    return subject, "\n".join(text + [foot]), "".join(html) + f"<p style='color:#5b6b7b'>{escape(foot)}</p></div>"


def briefing(client: User, b: Briefing, sources: dict[str, str]) -> tuple[str, str, str]:
    """Subject, text and HTML for a monthly briefing. `sources` maps source ids to URLs."""
    name, period = b.run.specialty.full_name, b.run.period
    subject = f"Innovastat {name} briefing: {period}"
    text = [f"Hello {client.name},", "", f"{name}: news and guidelines for {period}", "", b.summary, ""]
    html = [f'<div style="{STYLE}"><p>Hello {escape(client.name)},</p><h2>{escape(name)}: news and guidelines, '
            f'{escape(period)}</h2><p>{escape(b.summary)}</p>']
    for key, label in BRIEFING_SECTIONS:
        items = b.sections.get(key) or []
        if not items:
            continue
        text += [label.upper(), ""]
        html.append(f'<h3 style="color:#0b5c8a;margin:22px 0 4px">{label}</h3>')
        for it in items:
            links = [sources.get(s, "") for s in it.get("source_ids", [])]
            when, appraisal = it.get("date", ""), it.get("appraisal", "")
            text += [it["title"] + (f" ({when})" if when else ""), it["summary"],
                     *([f"Appraisal: {appraisal}"] if appraisal else []), *[f"  {u}" for u in links if u], ""]
            anchors = " ".join(f'<a href="{escape(u)}">{escape(s)}</a>' if u else escape(s)
                               for s, u in zip(it.get("source_ids", []), links))
            html.append(f'<p><b>{escape(it["title"])}</b>'
                        + (f' <span style="color:#5b6b7b">· {escape(when)}</span>' if when else "")
                        + f'<br>{escape(it["summary"])}<br>'
                        + (f'<i>Appraisal:</i> {escape(appraisal)}<br>' if appraisal else "")
                        + f'<span style="font-size:13px;color:#5b6b7b">{anchors}</span></p>')
    return subject, "\n".join(text), "".join(html) + "</div>"
