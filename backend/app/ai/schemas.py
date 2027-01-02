"""Structured outputs the AI agent must return at each step."""

from typing import Literal

from pydantic import BaseModel, Field

from ..studies import DATA_SOURCES, STUDY_TYPES


class WebItem(BaseModel):
    category: Literal["guideline", "news", "dataset"]
    title: str
    summary: str = Field(description="What changed or was announced, in 1-3 sentences")
    url: str = Field(description="URL of the page this came from, exactly as returned by the search")
    date: str = Field(description="Publication date if known (YYYY-MM-DD), else empty")


class WebResearch(BaseModel):
    """What the agent found on the web for one specialty and month."""

    notes: str = ""
    items: list[WebItem] = []


class BriefingItem(BaseModel):
    title: str = Field(description="Short headline")
    date: str = Field(description="Date of the publication or update, copied from the record (as written there); empty if the record has none")
    summary: str = Field(
        description="Complete and clear: what was done or changed, the main result with numbers where the record gives "
                    "them, and what it means for a practising specialist. 3-6 sentences"
    )
    appraisal: str = Field(
        description="Critical appraisal of the evidence behind this item: design and size, main limitations and sources "
                    "of bias, how far it can be generalised, and how much weight it deserves. For a guideline or news "
                    "item, how strong the evidence behind it is. 2-4 sentences"
    )
    source_ids: list[str] = Field(description="Source ids from the supplied records (PMID:..., NCT..., or a URL)")


class BriefingOutput(BaseModel):
    summary: str = Field(
        description="Overview of the month in this specialty, 5-10 sentences: the main themes, what is likely to change "
                    "practice, where results conflict, and where the evidence is still weak. Cite source ids in brackets"
    )
    literature: list[BriefingItem] = Field(description="Most important new studies and trial updates")
    guidelines: list[BriefingItem] = Field(description="New or updated guidelines and consensus statements")
    news: list[BriefingItem] = Field(description="Regulatory decisions, approvals, safety alerts, other news")
    datasets: list[BriefingItem] = Field(description="New or updated public datasets relevant to research")


class KeyStudy(BaseModel):
    """One of the main studies behind a gap or an idea. Journal and date are added from the record itself."""

    source_id: str = Field(description="Source id of the study, exactly as in the supplied records")
    design: str = Field(description="Study design and size, e.g. 'Randomized trial, 1,240 patients, 12 months'")
    summary: str = Field(description="What the study did and what it found, with the main numbers the record gives. 2-4 sentences")
    strengths: str = Field(description="Main methodological strengths, judged from the record")
    limitations: str = Field(description="Main limitations, and what the study leaves unanswered for this question")


class GapAssessment(BaseModel):
    """A candidate gap checked against the whole published literature, not only this month's articles."""

    status: Literal["confirmed", "partly_addressed", "already_answered"] = Field(
        description="confirmed: no study in the literature search answers it. partly_addressed: studies exist but leave a "
                    "clear, stated part open. already_answered: the question is settled, so this is not a gap"
    )
    title: str = Field(description="The gap, restated after the literature check (narrow it if part is already answered)")
    description: str = Field(description="Exactly what is unknown across the whole literature, stated precisely")
    current_evidence: str = Field(
        description="Synthesis of the up-to-date evidence on this question across the supplied records: what is "
                    "established, what is uncertain, where studies agree and disagree. Cite source ids in brackets"
    )
    analysis_method: str = Field(
        description="How the published studies were analysed: what was searched and when, how many records were "
                    "reviewed, how they were grouped and appraised"
    )
    from_new_publications: str = Field(
        description="How this month's newly published records pointed to the gap. Cite their source ids"
    )
    path_to_gap: str = Field(
        description="Step by step, how the earlier studies lead to this gap: what each main study settled and what it "
                    "left open, ending at the question no study has answered"
    )
    key_studies: list[KeyStudy] = Field(description="The 3-8 main studies on this question, most important first")


class GapItem(BaseModel):
    title: str
    description: str = Field(description="What is unknown or unresolved, stated precisely")
    gap_type: Literal[
        "evidence", "population", "methodological", "outcome", "intervention_comparison",
        "long_term_follow_up", "geographic_or_setting", "conflicting_results",
    ]
    why_it_matters: str
    supporting_source_ids: list[str] = Field(description="Source ids from the supplied records that reveal the gap")
    literature_query: str = Field(
        description="PubMed search string (MeSH and keywords, no date limit) that finds ALL published work on this "
                    "question, used to check the gap against the whole literature"
    )


class GapsOutput(BaseModel):
    gaps: list[GapItem]


class Pico(BaseModel):
    population: str
    intervention_or_exposure: str
    comparison: str
    outcomes: str


class Scores(BaseModel):
    novelty: int = Field(description="1-10. Has this exact question been answered? 10 = clearly not yet")
    publishability: int = Field(description="1-10. Likelihood of acceptance in a good peer-reviewed journal")
    strength: int = Field(description="1-10. Methodological strength achievable with the proposed design")
    applicability: int = Field(description="1-10. Practical value to clinicians, and feasibility for one researcher")
    rationale: str = Field(description="One or two sentences justifying the scores")


StudyTypeKey = Literal[tuple(STUDY_TYPES)]
DataSourceKey = Literal[tuple(DATA_SOURCES)]


class IdeaItem(BaseModel):
    gap_number: int = Field(description="Number of the gap this idea addresses (1-based, from the supplied list); 0 if none")
    title: str
    study_type: StudyTypeKey = Field(description="The design that best answers the question; 'other' only if none fits")
    research_question: str
    pico: Pico
    design_summary: str = Field(description="Study design in 2-4 sentences")
    rationale: str = Field(description="How the study addresses the gap and why it is novel")
    data_source: DataSourceKey = Field(description="Where the study's data comes from")
    data_requirements: str = Field(
        description="What the researcher must have or provide to do this study: e.g. access to their hospital's records "
                    "for a named patient group and period with an approximate number needed, a patient with the condition "
                    "(case report), cost data, a named public dataset, or nothing beyond library access for a review"
    )
    feasibility: str = Field(description="Sample, setting, resources, approvals needed and main risks")
    estimated_duration_months: int
    pubmed_query: str = Field(
        description="PubMed search string (MeSH and keywords) to look for existing reviews or studies on this exact question"
    )
    scores: Scores


class IdeasOutput(BaseModel):
    ideas: list[IdeaItem]


class DuplicateAssessment(BaseModel):
    overlap_level: Literal["none", "partial", "substantial"]
    overlapping_ids: list[str]
    note: str = Field(description="How the proposal differs from, or should be adjusted for, existing work")


class TimelineStep(BaseModel):
    phase: str
    months: str = Field(description='e.g. "1-2"')
    activities: str


class EvidenceReport(BaseModel):
    """The evidence behind a proposal: what is known, how it was analysed, and how it leads to this study."""

    current_evidence: str = Field(
        description="Synthesis of the up-to-date evidence on the question: what is established, what is uncertain, "
                    "where studies agree and disagree. Cite source ids in brackets"
    )
    how_studies_were_analysed: str = Field(
        description="What was searched (sources, search terms, dates), how many records were reviewed, and how the "
                    "studies were compared and appraised"
    )
    how_gap_was_identified: str = Field(
        description="How the gap was found in the whole literature: which new publications raised the question, and "
                    "how the search of earlier work showed no study answers it"
    )
    path_from_previous_studies: str = Field(
        description="Step by step, how the earlier studies lead to the gap: what each settled and what it left open"
    )
    how_idea_was_derived: str = Field(description="How this study idea follows from the gap, and why this design was chosen")
    what_this_study_adds: str = Field(description="What the study will add to the literature that no existing study provides")
    key_studies: list[KeyStudy] = Field(description="The 3-8 main studies used to propose this idea, most important first")


class ProposalOutput(BaseModel):
    title: str
    evidence_report: EvidenceReport
    background: str
    rationale_and_gap: str
    objectives: list[str]
    research_question: str
    pico: Pico
    study_design: str
    population_and_eligibility: str
    data_sources_or_search_strategy: str = Field(
        description="Reviews: databases, search string, dates. Other designs: data sources, recruitment, variables."
    )
    required_from_researcher: str = Field(
        description="Plainly, what the client must have or provide for this study to go ahead (institutional data and "
                    "approvals, patients, cost data, dataset access, time), so they can judge it before accepting"
    )
    outcomes: str
    sample_size_or_power: str = Field(description="Sample size or power; for designs where it does not apply, say so and why")
    statistical_analysis: str
    risk_of_bias_and_quality: str = Field(description="Bias and quality, with the reporting guideline that applies (PRISMA, STROBE, CARE, CONSORT, CHEERS, STARD, TRIPOD, COREQ...)")
    ethics_and_registration: str = Field(description="Ethics approval and consent (including patient consent for case reports); PROSPERO or trial registration where it applies")
    timeline: list[TimelineStep]
    expected_impact: str
    target_journals: list[str]
    duplicate_assessment: DuplicateAssessment
    references: list[str] = Field(description="Only sources supplied in the prompt, cited by id and title")


class ValidityOutput(BaseModel):
    """Assessment of an idea brought by the team."""

    verdict: Literal["proceed", "revise", "do_not_proceed"]
    validity: str = Field(description="Is the question answerable and the design sound? Main threats to validity")
    novelty_assessment: str = Field(description="What already exists on this question and what would be new")
    overlap_level: Literal["none", "partial", "substantial"]
    overlapping_ids: list[str] = Field(description="Source ids of existing work that overlaps")
    concerns: list[str]
    suggested_refinements: list[str]


class ConcernOutput(BaseModel):
    """Answer to a question or concern the team raised about a proposal."""

    answer: str
    recommended_changes: list[str] = Field(description="Concrete edits to the proposal, if any are needed")
    source_ids: list[str] = Field(description="Source ids from the supplied records that support the answer")
