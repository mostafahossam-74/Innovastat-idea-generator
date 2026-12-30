"""The e-mails clients receive: the periodic proposal report and the monthly briefing.

Each is built as plain text and as simple HTML (tables and inline styles only, for mail clients).
"""

from html import escape

from .models import Briefing, Proposal, User
from .notifications import app_url
from .studies import STUDY_TYPES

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
    for key, label in PROPOSAL_SECTIONS:
        if value := p.content.get(key):
            out += [label.upper(), *_lines(key, value), ""]
    return "\n".join(out)


def proposal_html(p: Proposal) -> str:
    out = [f'<h2 style="margin:28px 0 6px">{escape(p.title)}</h2>'
           f'<div style="color:#5b6b7b">{escape(STUDY_TYPES.get(p.idea.study_type, ""))}</div>']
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
            text += [it["title"], it["summary"], *[f"  {u}" for u in links if u], ""]
            anchors = " ".join(f'<a href="{escape(u)}">{escape(s)}</a>' if u else escape(s)
                               for s, u in zip(it.get("source_ids", []), links))
            html.append(f'<p><b>{escape(it["title"])}</b><br>{escape(it["summary"])}<br>'
                        f'<span style="font-size:13px;color:#5b6b7b">{anchors}</span></p>')
    return subject, "\n".join(text), "".join(html) + "</div>"
