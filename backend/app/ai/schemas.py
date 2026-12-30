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
    summary: str = Field(description="What happened and why it matters to a practising specialist, 2-4 sentences")
    source_ids: list[str] = Field(description="Source ids from the supplied records (PMID:..., NCT..., or a URL)")


class BriefingOutput(BaseModel):
    summary: str = Field(description="3-6 sentence overview of the month in this specialty")
    literature: list[BriefingItem] = Field(description="Most important new studies and trial updates")
    guidelines: list[BriefingItem] = Field(description="New or updated guidelines and consensus statements")
    news: list[BriefingItem] = Field(description="Regulatory decisions, approvals, safety alerts, other news")
    datasets: list[BriefingItem] = Field(description="New or updated public datasets relevant to research")


class GapItem(BaseModel):
    title: str
    description: str = Field(description="What is unknown or unresolved, stated precisely")
    gap_type: Literal[
        "evidence", "population", "methodological", "outcome", "intervention_comparison",
        "long_term_follow_up", "geographic_or_setting", "conflicting_results",
    ]
    why_it_matters: str
    supporting_source_ids: list[str] = Field(description="Source ids from the supplied records that reveal the gap")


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


class ProposalOutput(BaseModel):
    title: str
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
