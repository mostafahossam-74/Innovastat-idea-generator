"""Structured outputs the AI agent must return at each pipeline step."""

from typing import Literal

from pydantic import BaseModel, Field


class KeyUpdate(BaseModel):
    title: str = Field(description="Short headline for the update")
    finding: str = Field(description="What was found, with effect sizes where reported")
    clinical_significance: str = Field(description="Why this matters to practising specialists")
    source_ids: list[str] = Field(description="Source ids (e.g. PMID:123, NCT0123) from the provided records")


class DigestOutput(BaseModel):
    summary: str = Field(description="3-6 sentence overview of this month's literature in the specialty")
    key_updates: list[KeyUpdate]


class GapItem(BaseModel):
    title: str
    description: str = Field(description="What is unknown or unresolved, stated precisely")
    gap_type: Literal[
        "evidence", "population", "methodological", "outcome", "intervention_comparison",
        "long_term_follow_up", "geographic_or_setting", "conflicting_results",
    ]
    why_it_matters: str
    supporting_source_ids: list[str] = Field(description="Source ids from the provided records that reveal the gap")


class GapsOutput(BaseModel):
    gaps: list[GapItem]


class Pico(BaseModel):
    population: str
    intervention_or_exposure: str
    comparison: str
    outcomes: str


class IdeaItem(BaseModel):
    title: str
    study_type: Literal["original_article", "meta_analysis"]
    research_question: str
    pico: Pico
    design_summary: str = Field(description="Study design in 2-4 sentences (e.g. retrospective cohort, RCT, SR/MA)")
    rationale: str = Field(description="How the study addresses the gap and why it is novel")
    feasibility: str = Field(description="Data, sample, setting and resources needed; main risks")
    estimated_duration_months: int
    pubmed_query: str = Field(
        description="PubMed search string (MeSH and keywords) to look for existing reviews or studies on this exact question"
    )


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
