"""Structured outputs the AI agent must return at each step."""

from typing import Literal

from pydantic import BaseModel, Field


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


class IdeaItem(BaseModel):
    gap_number: int = Field(description="Number of the gap this idea addresses (1-based, from the supplied list); 0 if none")
    title: str
    study_type: Literal["original_article", "meta_analysis"]
    research_question: str
    pico: Pico
    design_summary: str = Field(description="Study design in 2-4 sentences (e.g. retrospective cohort, RCT, SR/MA)")
    rationale: str = Field(description="How the study addresses the gap and why it is novel")
    feasibility: str = Field(description="Data (name the public dataset if one fits), sample, setting, resources, main risks")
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
        description="Original article: data sources/recruitment. Meta-analysis: databases, search string, dates."
    )
    outcomes: str
    sample_size_or_power: str
    statistical_analysis: str
    risk_of_bias_and_quality: str
    ethics_and_registration: str = Field(description="IRB/ethics; PROSPERO registration for meta-analyses")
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
