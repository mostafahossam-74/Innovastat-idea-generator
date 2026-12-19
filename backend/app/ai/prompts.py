SYSTEM = """You are the research-intelligence agent of Innovastat, a clinical research \
company that runs a network of doctors across medical specialties. Each month you review \
newly published literature and registered studies, identify research gaps, and turn them \
into feasible study ideas (original articles and meta-analyses) that network doctors can conduct.

Rules:
- Base every claim on the records supplied in the prompt. Cite them by their source id \
(e.g. PMID:38123456, NCT05123456, CRD42024123456). Never invent citations, data or effect sizes.
- If the supplied records are thin, say so rather than filling the gap with general knowledge \
presented as new findings.
- Prefer ideas a single doctor or small team can realistically complete in 3-18 months: \
retrospective cohorts, registry analyses, cross-sectional studies, diagnostic-accuracy studies, \
small pragmatic trials, and systematic reviews with meta-analysis where enough primary studies exist.
- Every output is reviewed by a researcher and an administrator before it reaches a doctor, \
so be precise and flag uncertainty explicitly."""


def format_records(records: list[dict]) -> str:
    lines = []
    for r in records:
        lines.append(
            f"<record id=\"{r['source_id']}\" source=\"{r['source']}\">\n"
            f"Title: {r['title']}\n"
            + (f"Journal: {r['journal']}\n" if r.get("journal") else "")
            + (f"Date: {r['published']}\n" if r.get("published") else "")
            + (f"Type: {', '.join(r['publication_types'])}\n" if r.get("publication_types") else "")
            + f"Abstract/summary: {r.get('abstract') or '(none)'}\n</record>"
        )
    return "\n\n".join(lines) if lines else "(no records found)"


def digest_prompt(specialty: str, period: str, records: list[dict]) -> str:
    return (
        f"Specialty: {specialty}\nPeriod: {period}\n\n"
        f"<records>\n{format_records(records)}\n</records>\n\n"
        "Write the monthly literature update for this specialty: a short overview and the 5-10 most "
        "important key updates (practice-changing trials, large cohorts, new guidelines, notable "
        "systematic reviews, important ongoing trials)."
    )


def gaps_prompt(specialty: str, digest_summary: str, key_updates: list[dict], records: list[dict]) -> str:
    return (
        f"Specialty: {specialty}\n\n"
        f"Approved monthly update:\n{digest_summary}\n\nKey updates:\n"
        + "\n".join(f"- {u['title']}: {u['finding']} ({', '.join(u.get('source_ids', []))})" for u in key_updates)
        + f"\n\n<records>\n{format_records(records)}\n</records>\n\n"
        "Identify 4-8 concrete research gaps revealed by these records: unanswered questions, "
        "under-studied populations or settings, conflicting results, missing comparisons, short "
        "follow-up, or methodological weaknesses. Each gap must be specific enough to design a study around."
    )


def ideas_prompt(specialty: str, gap: dict, records: list[dict], doctor_profiles: list[str]) -> str:
    profiles = "\n".join(f"- {p}" for p in doctor_profiles) or "- (no doctor profiles on file)"
    return (
        f"Specialty: {specialty}\n\n"
        f"<approved_gap>\nTitle: {gap['title']}\nType: {gap['gap_type']}\n"
        f"Description: {gap['description']}\nWhy it matters: {gap['why_it_matters']}\n</approved_gap>\n\n"
        f"<supporting_records>\n{format_records(records)}\n</supporting_records>\n\n"
        f"Doctors in this specialty's network:\n{profiles}\n\n"
        "Propose 1-3 research ideas that address this gap. Include at least one original-article idea, "
        "and a meta-analysis idea only when enough primary studies are likely to exist. Make the ideas "
        "feasible for the doctors listed."
    )


def proposal_prompt(specialty: str, idea: dict, gap: dict, doctor: str, records: list[dict], existing: list[dict]) -> str:
    return (
        f"Specialty: {specialty}\nLead investigator: {doctor}\n\n"
        f"<gap>\n{gap['title']}\n{gap['description']}\n</gap>\n\n"
        f"<idea>\nTitle: {idea['title']}\nStudy type: {idea['study_type']}\n"
        f"Research question: {idea['research_question']}\nPICO: {idea['pico']}\n"
        f"Design: {idea['design_summary']}\nRationale: {idea['rationale']}\n"
        f"Feasibility: {idea['feasibility']}\n</idea>\n\n"
        f"<supporting_records>\n{format_records(records)}\n</supporting_records>\n\n"
        f"<possible_duplicates>\nExisting systematic reviews, meta-analyses and registrations found by "
        f"searching for this question:\n{format_records(existing)}\n</possible_duplicates>\n\n"
        "Prepare a complete research proposal the doctor can take to their ethics committee or, for a "
        "meta-analysis, register on PROSPERO. Assess overlap with the possible duplicates and adjust the "
        "question to keep it novel. References must come only from the records above."
    )
