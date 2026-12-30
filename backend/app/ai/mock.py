"""Deterministic stand-in for the Claude agent, so the whole workflow runs offline (demos and tests)."""

from .schemas import (
    BriefingItem, BriefingOutput, ConcernOutput, DuplicateAssessment, GapItem, GapsOutput, IdeaItem,
    IdeasOutput, Pico, ProposalOutput, Scores, TimelineStep, ValidityOutput, WebItem, WebResearch,
)

NOTE = "[Sample output: AI_MODE=mock] "


class MockAgent:
    def web_research(self, specialty: str, period: str, guideline_sources: str, datasets: str) -> WebResearch:
        slug = specialty.lower().replace(" ", "-").replace("›", "").replace("--", "-")
        items = [
            WebItem(category="guideline", title=f"[Sample] Updated {specialty} practice guideline",
                    summary="Sample guideline update changing a first-line recommendation.",
                    url=f"https://guidelines.example.org/{slug}/{period}", date=f"{period}-12"),
            WebItem(category="news", title=f"[Sample] Regulator approves a new {specialty.lower()} therapy",
                    summary="Sample regulatory approval based on a phase 3 trial.",
                    url=f"https://news.example.org/{slug}/approval-{period}", date=f"{period}-18"),
            WebItem(category="dataset", title="[Sample] New public survey data cycle released",
                    summary="Sample release of a new cycle of a national health survey, open for analysis.",
                    url=f"https://data.example.org/{slug}/release-{period}", date=f"{period}-05"),
        ]
        return WebResearch(notes=NOTE + f"Sample web research notes for {specialty}, {period}.", items=items)

    def briefing(self, specialty: str, period: str, records: list[dict], feedback: str = "") -> BriefingOutput:
        def pick(source: str, kind: str = "") -> list[BriefingItem]:
            return [
                BriefingItem(title=r["title"], summary=NOTE + (r.get("abstract") or "Sample summary."),
                             source_ids=[r["source_id"]])
                for r in records
                if (r["source"] == source if source != "lit" else r["source"] != "web")
                and (not kind or kind in r.get("publication_types", []))
            ]
        return BriefingOutput(
            summary=NOTE + f"Overview of {specialty} for {period} from {len(records)} records."
                    + (f" Revised after feedback: {feedback}" if feedback else ""),
            literature=pick("lit")[:4], guidelines=pick("web", "guideline"),
            news=pick("web", "news"), datasets=pick("web", "dataset"),
        )

    def gaps(self, specialty: str, period: str, records: list[dict]) -> GapsOutput:
        ids = [r["source_id"] for r in records] or ["(none)"]
        kinds = [("Under-represented populations", "population"), ("Long-term outcomes", "long_term_follow_up"),
                 ("Real-world effectiveness", "evidence")]
        return GapsOutput(gaps=[
            GapItem(title=f"{label} in {specialty.lower()}",
                    description=NOTE + f"Sample gap about {label.lower()}.", gap_type=kind,
                    why_it_matters="Sample explanation of clinical importance.",
                    supporting_source_ids=ids[i:i + 2] or ids[:1])
            for i, (label, kind) in enumerate(kinds)
        ])

    def ideas(self, specialty: str, gaps: list[dict], records: list[dict]) -> IdeasOutput:
        ideas = []
        for n, g in enumerate(gaps, 1):
            for j, (study, design) in enumerate([("original_article", "Retrospective cohort"), ("meta_analysis", "Systematic review and meta-analysis")]):
                k = (n * 2 + j)
                ideas.append(self._idea(f"{design}: {g['title']}", study, design, n,
                                        Scores(novelty=4 + k % 6, publishability=5 + (k * 3) % 5, strength=4 + (k * 5) % 6,
                                               applicability=5 + (k * 7) % 5, rationale=NOTE + "Sample scoring rationale.")))
        return IdeasOutput(ideas=ideas)

    @staticmethod
    def _idea(title: str, study: str, design: str, gap_number: int, scores: Scores) -> IdeaItem:
        return IdeaItem(
            gap_number=gap_number, title=title, study_type=study,
            research_question=NOTE + f"Sample research question for: {title}",
            pico=Pico(population="Adults with the condition", intervention_or_exposure="Exposure of interest",
                      comparison="Standard care", outcomes="Primary clinical outcome at 12 months"),
            design_summary=f"{design}. Sample design summary.", rationale="Sample rationale.",
            feasibility="Sample feasibility notes.", estimated_duration_months=6 if study == "meta_analysis" else 9,
            pubmed_query="sample[tiab] AND query[tiab]", scores=scores,
        )

    def proposal(self, specialty: str, idea: dict, gap: dict | None, client: str, records: list[dict],
                 existing: list[dict], feedback: str = "") -> ProposalOutput:
        return ProposalOutput(
            title=idea["title"],
            background=NOTE + f"Sample background in {specialty}." + (f" Revised after feedback: {feedback}" if feedback else ""),
            rationale_and_gap=(gap or {}).get("description", "Sample rationale."),
            objectives=["Primary objective (sample)", "Secondary objective (sample)"],
            research_question=idea["research_question"], pico=Pico(**idea["pico"]),
            study_design=idea["design_summary"], population_and_eligibility="Sample eligibility criteria.",
            data_sources_or_search_strategy="Sample data sources / search strategy.",
            outcomes="Sample outcomes.", sample_size_or_power="Sample size justification.",
            statistical_analysis="Sample analysis plan.", risk_of_bias_and_quality="Sample quality assessment plan.",
            ethics_and_registration="Sample ethics and registration plan.",
            timeline=[TimelineStep(phase="Protocol", months="1-2", activities="Protocol and approvals"),
                      TimelineStep(phase="Data", months="3-6", activities="Data collection and analysis"),
                      TimelineStep(phase="Writing", months="7-9", activities="Manuscript and submission")],
            expected_impact="Sample expected impact.", target_journals=["Sample Journal A", "Sample Journal B"],
            duplicate_assessment=DuplicateAssessment(
                overlap_level="partial" if existing else "none",
                overlapping_ids=[r["source_id"] for r in existing[:2]], note="Sample overlap note."),
            references=[f"{r['source_id']} {r['title']}" for r in (records[:3] + existing[:2])],
        )

    def draft_idea(self, specialty: str, text: str) -> IdeaItem:
        title = text.strip().splitlines()[0][:120]
        study = "meta_analysis" if "meta" in text.lower() or "systematic" in text.lower() else "original_article"
        return self._idea(title, study, "Team idea", 0,
                          Scores(novelty=6, publishability=7, strength=6, applicability=8, rationale=NOTE + "Sample scoring."))

    def validity_check(self, specialty: str, idea: dict, existing: list[dict]) -> ValidityOutput:
        return ValidityOutput(
            verdict="revise" if existing else "proceed", validity=NOTE + "Sample validity assessment.",
            novelty_assessment="Sample novelty assessment.", overlap_level="partial" if existing else "none",
            overlapping_ids=[r["source_id"] for r in existing[:2]],
            concerns=["Sample concern about confounding."], suggested_refinements=["Sample refinement: narrow the population."],
        )

    def concern(self, proposal: dict, question: str, records: list[dict]) -> ConcernOutput:
        return ConcernOutput(answer=NOTE + f"Sample answer to: {question}",
                             recommended_changes=["Sample change: add a sensitivity analysis."],
                             source_ids=[r["source_id"] for r in records[:1]])
