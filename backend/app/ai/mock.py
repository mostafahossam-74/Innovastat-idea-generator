"""Deterministic stand-in for the Claude agent, so the whole workflow runs offline (demos and tests)."""

from .schemas import (
    EvidenceReport, GapAssessment, KeyStudy,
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
                BriefingItem(title=r["title"], date=r.get("published", ""), summary=NOTE + (r.get("abstract") or "Sample summary."),
                             appraisal="Sample critical appraisal: design, limitations and how much weight it deserves.",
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
                    supporting_source_ids=ids[i:i + 2] or ids[:1],
                    literature_query=f"{label.lower()}[tiab] AND {specialty.lower()}[tiab]")
            for i, (label, kind) in enumerate(kinds)
        ])

    @staticmethod
    def _key_studies(records: list[dict]) -> list[KeyStudy]:
        return [KeyStudy(source_id=r["source_id"], design=", ".join(r.get("publication_types") or ["Study"]),
                         summary=NOTE + "Sample summary of what the study did and found.",
                         strengths="Sample strengths.", limitations="Sample limitations.") for r in records[:4]]

    def assess_gap(self, specialty: str, period: str, gap: dict, new_records: list[dict], literature: list[dict],
                   query: str) -> GapAssessment:
        return GapAssessment(
            status="partly_addressed" if literature else "confirmed", title=gap["title"], description=gap["description"],
            current_evidence=NOTE + f"Sample synthesis of {len(literature)} earlier studies and {len(new_records)} new ones.",
            analysis_method=f"Searched all earlier work with: {query}. Reviewed {len(literature)} records.",
            from_new_publications="Sample account of how this month's publications pointed to the gap.",
            path_to_gap="Sample step-by-step path from the earlier studies to the unanswered question.",
            key_studies=self._key_studies(literature + new_records),
        )

    # (study type, design label, data source, what the researcher must provide)
    DESIGNS = [
        ("retrospective_cohort", "Retrospective cohort", "client_institution",
         "Access to your hospital's records for about 300 adult patients over the last 5 years, and ethics approval."),
        ("meta_analysis", "Systematic review and meta-analysis", "published_literature",
         "Nothing beyond library access; Innovastat runs the searches."),
        ("cross_sectional", "Cross-sectional study", "new_data_collection",
         "About 150 consecutive clinic patients willing to complete a questionnaire."),
        ("health_economics", "Cost-effectiveness analysis", "mixed",
         "Local unit costs from your institution; effectiveness data come from published trials."),
        ("secondary_data_analysis", "Public dataset analysis", "public_dataset",
         "No patient data needed: the analysis uses a public national survey."),
        ("case_series", "Case series", "client_institution",
         "At least 10 patients with the condition treated at your centre, with consent to publish."),
    ]

    def ideas(self, specialty: str, gaps: list[dict], records: list[dict]) -> IdeasOutput:
        ideas = []
        for n, g in enumerate(gaps, 1):
            for j in range(2):
                k = n * 2 + j
                study, design, source, needs = self.DESIGNS[(k - 2) % len(self.DESIGNS)]
                ideas.append(self._idea(f"{design}: {g['title']}", study, design, n,
                                        Scores(novelty=4 + k % 6, publishability=5 + (k * 3) % 5, strength=4 + (k * 5) % 6,
                                               applicability=5 + (k * 7) % 5, rationale=NOTE + "Sample scoring rationale."),
                                        source, needs))
        return IdeasOutput(ideas=ideas)

    @staticmethod
    def _idea(title: str, study: str, design: str, gap_number: int, scores: Scores,
              source: str = "client_institution", needs: str = "Sample data requirements.") -> IdeaItem:
        return IdeaItem(
            gap_number=gap_number, title=title, study_type=study,
            research_question=NOTE + f"Sample research question for: {title}",
            pico=Pico(population="Adults with the condition", intervention_or_exposure="Exposure of interest",
                      comparison="Standard care", outcomes="Primary clinical outcome at 12 months"),
            design_summary=f"{design}. Sample design summary.", rationale="Sample rationale.",
            data_source=source, data_requirements=needs,
            feasibility="Sample feasibility notes.", estimated_duration_months=6 if source == "published_literature" else 9,
            pubmed_query="sample[tiab] AND query[tiab]", scores=scores,
        )

    def proposal(self, specialty: str, idea: dict, gap: dict | None, client: str, records: list[dict],
                 existing: list[dict], feedback: str = "") -> ProposalOutput:
        return ProposalOutput(
            title=idea["title"],
            evidence_report=EvidenceReport(
                current_evidence=(gap or {}).get("current_evidence") or NOTE + "Sample synthesis of the current evidence.",
                how_studies_were_analysed=(gap or {}).get("analysis_method") or "Sample account of the search and appraisal.",
                how_gap_was_identified="Sample account of how the gap was found in the whole literature.",
                path_from_previous_studies=(gap or {}).get("path_to_gap") or "Sample path from previous studies.",
                how_idea_was_derived="Sample account of how the idea follows from the gap.",
                what_this_study_adds="Sample statement of what the study adds.",
                key_studies=self._key_studies([r for r in records if r["source"] != "web"] + existing)),
            background=NOTE + f"Sample background in {specialty}." + (f" Revised after feedback: {feedback}" if feedback else ""),
            rationale_and_gap=(gap or {}).get("description", "Sample rationale."),
            objectives=["Primary objective (sample)", "Secondary objective (sample)"],
            research_question=idea["research_question"], pico=Pico(**idea["pico"]),
            study_design=idea["design_summary"], population_and_eligibility="Sample eligibility criteria.",
            data_sources_or_search_strategy="Sample data sources / search strategy.",
            required_from_researcher=idea.get("data_requirements") or "Sample requirements.",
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
        low = text.lower()
        study, source = next(((t, src) for word, t, src in [
            ("meta", "meta_analysis", "published_literature"), ("systematic", "systematic_review", "published_literature"),
            ("case report", "case_report", "client_institution"), ("cost", "health_economics", "mixed"),
            ("cross-sectional", "cross_sectional", "new_data_collection"),
        ] if word in low), ("retrospective_cohort", "client_institution"))
        return self._idea(title, study, "Team idea", 0,
                          Scores(novelty=6, publishability=7, strength=6, applicability=8, rationale=NOTE + "Sample scoring."), source)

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
