import json

SYSTEM = """You are the research-intelligence agent of Innovastat, a clinical research company. \
Innovastat's clients are individual researchers and doctors who subscribe by specialty. Each month you \
review newly published literature, registered trials, guidelines, news and public datasets in a \
specialty, use them to find gaps in the whole published literature (checked against earlier work), and turn them into feasible study ideas that a client can \
conduct with Innovastat's support.

Ideas can be any kind of study: systematic reviews with or without meta-analysis, scoping and narrative \
reviews, retrospective and prospective cohorts, case-control and cross-sectional studies, surveys, case \
reports and case series, analyses of public datasets and registries, randomized and pilot trials, \
diagnostic-accuracy and prediction-model studies, health economic evaluations, qualitative and \
mixed-methods studies, and quality-improvement projects. Choose the design that best answers the question.

Rules:
- Base every claim on the records supplied in the prompt. Cite them by their source id \
(e.g. PMID:38123456, NCT05123456, CRD42024123456, or the URL of a web source). Never invent \
citations, URLs, data or effect sizes.
- If the supplied records are thin, say so rather than filling the gap with general knowledge \
presented as new findings.
- Prefer ideas one researcher or a small team can realistically complete in 3-18 months.
- Many designs need data only the client can supply: their institution's patient records for a cohort, \
a patient for a case report, local cost data for an economic evaluation. That is fine and often valuable. \
Always state plainly where the data comes from and exactly what the researcher must have or provide, \
because the team uses it to match the idea to a client who can actually do it.
- Everything you write is checked by a project coordinator and then a supervisor before a client \
sees it, so be precise and flag uncertainty explicitly."""


def format_records(records: list[dict]) -> str:
    lines = []
    for r in records:
        lines.append(
            f"<record id=\"{r['source_id']}\" source=\"{r['source']}\">\n"
            f"Title: {r['title']}\n"
            + (f"Journal/site: {r['journal']}\n" if r.get("journal") else "")
            + (f"Date: {r['published']}\n" if r.get("published") else "")
            + (f"Type: {', '.join(r['publication_types'])}\n" if r.get("publication_types") else "")
            + f"Abstract/summary: {r.get('abstract') or '(none)'}\n</record>"
        )
    return "\n\n".join(lines) if lines else "(no records found)"


def _watchlist(label: str, text: str) -> str:
    items = [line.strip() for line in (text or "").splitlines() if line.strip()]
    return f"{label}: " + ("; ".join(items) if items else "(none listed; find the relevant ones yourself)")


def web_research_prompt(specialty: str, period: str, guideline_sources: str, datasets: str) -> str:
    return f"""Search the web for what changed in {specialty} during {period} (YYYY-MM), outside of journal \
articles (those are collected separately from PubMed). Look for three things:

1. Guidelines: new or updated clinical practice guidelines, consensus statements and position papers.
   {_watchlist("Bodies to check", guideline_sources)}
2. News: regulatory approvals and label changes (FDA, EMA and others), safety alerts, major trial \
results announced at congresses, policy changes.
3. Public datasets: new releases or updates of public datasets a researcher could analyse.
   {_watchlist("Datasets to check", datasets)}

Only report items dated within or shortly before {period}. For each item give the title, the date, a \
1-3 sentence summary of what changed, and the URL of the page you read. Group them under the three \
headings. If you find nothing for a heading, say so. Do not report anything you did not find in a \
search result."""


def web_extract_prompt(notes: str, urls: list[str]) -> str:
    return f"""Turn these research notes into a list of items. Use only what the notes say. Every item's \
url must be one of the allowed URLs, copied exactly; leave out any item that has no allowed URL.

<allowed_urls>
{chr(10).join(urls) or "(none)"}
</allowed_urls>

<notes>
{notes}
</notes>"""


def briefing_prompt(specialty: str, period: str, records: list[dict]) -> str:
    return f"""Write the monthly news and guidelines briefing for {specialty} clients, covering {period}.

It has an overview and four sections: literature (the most important new studies and trial updates), \
guidelines, news, and datasets. Use 3-6 items for literature and as many as the records support for \
the others; leave a section empty if the records contain nothing for it.

Make it complete and clear enough that a specialist who reads only this briefing knows everything that \
changed. For every item:
- give its date, copied from the record;
- say what was done or changed and the main result, with the numbers the record gives;
- appraise the evidence critically: design, size, limitations, bias, generalisability, and how much \
weight it deserves. Do not simply repeat the authors' conclusions. For a guideline or regulatory item, \
say how strong the evidence behind it is;
- cite the source ids it rests on. Every statement must be traceable to a cited record.

<records>
{format_records(records)}
</records>"""


def gaps_prompt(specialty: str, period: str, records: list[dict]) -> str:
    return f"""From this month's newly published records in {specialty} ({period}), identify 4-8 candidate \
research gaps: questions the evidence leaves open that a new study could answer. Look for populations \
left out of trials, conflicting results, missing long-term or patient-important outcomes, untested \
comparisons, settings with no data (including low- and middle-income countries), guideline \
recommendations resting on weak evidence, and newly released datasets nobody has analysed for an \
obvious question.

These are candidates only. A real gap is a gap in the whole published literature, not something that \
merely went unreported this month, so each candidate is checked next against a search of all earlier \
work. For each one, write literature_query: a PubMed search string with no date limit that would find \
everything published on that exact question.

State each gap precisely enough that a study could be designed from it, and cite the records that reveal it.

<records>
{format_records(records)}
</records>"""


def gap_assessment_prompt(specialty: str, period: str, gap: dict, new_records: list[dict], literature: list[dict],
                          query: str) -> str:
    return f"""Check this candidate research gap in {specialty} against the whole published literature.

<candidate_gap>
{json.dumps(gap, indent=2)}
</candidate_gap>

The candidate came from the newly published records of {period} in <new_publications>. A search of all \
earlier work, with no date limit, used this query and returned the records in <literature>:
{query}

<new_publications>
{format_records(new_records)}
</new_publications>

<literature>
{format_records(literature)}
</literature>

Decide whether it is a gap in the literature as a whole:
- confirmed: none of these studies answers the question;
- partly_addressed: studies exist but leave a clear part open. Restate the gap as that open part;
- already_answered: the question is settled. This is then not a gap and will be dropped.

Then write the evidence report the review team reads: a synthesis of the up-to-date evidence, how you \
analysed the studies, how this month's publications pointed to the gap, and how the earlier studies \
lead step by step to the unanswered question. Summarise each of the main studies with its findings, \
strengths and limitations. Use only the supplied records and cite them by source id. Judge strengths and \
limitations from what the record says; where an abstract is too thin to judge, say so. If the search \
returned few or no records, say that the check is limited rather than concluding the gap is certain."""


def ideas_prompt(specialty: str, gaps: list[dict], records: list[dict]) -> str:
    gap_text = "\n\n".join(
        f"<gap number=\"{i}\">\n{g['title']}\n{g['description']}\nWhy it matters: {g['why_it_matters']}\n"
        f"Current evidence: {g.get('current_evidence', '')}\n"
        f"Sources: {', '.join(g['supporting_sources'])}\n</gap>"
        for i, g in enumerate(gaps, 1)
    )
    return f"""Propose research ideas for {specialty} that address the gaps below: one or two ideas per gap. Each gap \
has been checked against the whole literature; design each idea to answer what that check found open. \
Use a range of study types across the list rather than the same design every time: mix evidence \
syntheses, studies on the researcher's own institutional data, public-dataset analyses, and smaller \
formats such as case series, cross-sectional surveys or health economic evaluations where they fit. \
Propose a meta-analysis only where enough primary studies plausibly exist to pool. For every idea, set \
data_source and spell out data_requirements.

Score each idea from 1 to 10 on four criteria. The scores are used to rank the ideas and choose which \
get a full proposal, so use the whole scale and do not give every idea 7-8:
- novelty: has this exact question already been answered?
- publishability: how likely is acceptance in a good peer-reviewed journal?
- strength: how strong is the best design achievable?
- applicability: how useful is the answer to clinicians, and can one researcher realistically do it \
(including getting the data it needs)?

<gaps>
{gap_text}
</gaps>

<records>
{format_records(records)}
</records>"""


def proposal_prompt(specialty: str, idea: dict, gap: dict | None, client: str, records: list[dict],
                    existing: list[dict]) -> str:
    return f"""Write a full research proposal for the idea below, ready to send to an Innovastat client.

Specialty: {specialty}
Client: {client or "(not assigned yet; write for a clinician-researcher in this specialty)"}

<idea>
{json.dumps(idea, indent=2)}
</idea>

<gap>
{json.dumps(gap, indent=2) if gap else "(this idea came from the team, not from a gap analysis)"}
</gap>

Write it for this study type, following the reporting guideline that applies to it. Where a section \
does not apply to the design (for example sample size for a case report), say so briefly rather than \
inventing content. In required_from_researcher, tell the client plainly what they need to have or provide.

Start with evidence_report. It is what lets the review team and the client see why this study is worth \
doing, so make it complete:
- current_evidence: a synthesis of the up-to-date evidence on the question;
- how_studies_were_analysed: what was searched and how the studies were appraised;
- how_gap_was_identified: the gap is a gap in the whole literature, not only in one month's articles. \
Say which new publications raised the question and how the search of earlier work confirmed it is open;
- path_from_previous_studies: step by step, what each main study settled and what it left open;
- how_idea_was_derived and what_this_study_adds;
- key_studies: the main studies you used. For each give its source id, design, a summary of what it \
found, its strengths and its limitations. Use only studies in the supplied records; their journal and \
publication date are added automatically from the record, so do not write them.
The <gap> block holds the literature check already done for this gap; build on it and keep it consistent.

A search for existing work on this question returned the records in <existing_work>. Assess the overlap \
honestly in duplicate_assessment. If a substantially overlapping study exists, adjust the proposal so it \
adds something new, and say how.

<existing_work>
{format_records(existing)}
</existing_work>

<new_publications_and_literature_for_this_gap>
{format_records(records)}
</new_publications_and_literature_for_this_gap>"""


def draft_idea_prompt(specialty: str, text: str) -> str:
    return f"""A member of the Innovastat team has this research idea in {specialty}. Structure it as one idea \
without changing what they intend: choose the study type and data source that match what they describe, fill in the research question, PICO, design, data requirements and a PubMed query that \
would find existing work on the same question. Score it honestly on the four criteria. Set gap_number to 0.

<team_idea>
{text}
</team_idea>"""


def validity_prompt(specialty: str, idea: dict, existing: list[dict]) -> str:
    return f"""Check the validity and novelty of this research idea in {specialty} before the team invests in it.

<idea>
{json.dumps(idea, indent=2)}
</idea>

A search for existing work returned the records below. Say whether the question is answerable with the \
proposed design, what threatens its validity, what already exists, and what would be new. Give a clear \
verdict: proceed, revise (say how), or do_not_proceed.

<existing_work>
{format_records(existing)}
</existing_work>"""


def concern_prompt(proposal: dict, question: str, records: list[dict]) -> str:
    return f"""The review team has a question or concern about this proposal. Answer it directly, and list \
concrete changes to the proposal if any are needed. If the supplied records cannot settle it, say what \
would.

<concern>
{question}
</concern>

<proposal>
{json.dumps(proposal, indent=2)}
</proposal>

<records>
{format_records(records)}
</records>"""
