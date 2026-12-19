"""Deterministic offline agent for demos and tests (AI_MODE=mock). No API calls."""

from .schemas import (
    DigestOutput, DuplicateAssessment, GapItem, GapsOutput, IdeaItem, IdeasOutput,
    KeyUpdate, Pico, ProposalOutput, TimelineStep,
)


class MockAgent:
    def digest(self, specialty, period, records, feedback=""):
        top = records[:5]
        return DigestOutput(
            summary=f"[Demo output] {len(records)} new records were screened for {specialty} in {period}. "
            "Set AI_MODE=claude for a real synthesis.",
            key_updates=[
                KeyUpdate(
                    title=r["title"][:120],
                    finding=(r.get("abstract") or "No abstract available.")[:300],
                    clinical_significance="To be assessed by the reviewing researcher.",
                    source_ids=[r["source_id"]],
                )
                for r in top
            ],
        )

    def gaps(self, specialty, digest_summary, key_updates, records, feedback=""):
        ids = [r["source_id"] for r in records[:3]]
        return GapsOutput(gaps=[
            GapItem(
                title=f"Limited real-world data in {specialty} populations from low- and middle-income settings",
                description="Recent trials enrolled mainly high-income-country populations; effectiveness "
                "and safety in other settings remain uncertain.",
                gap_type="geographic_or_setting",
                why_it_matters="Guideline recommendations may not transfer to the network's patient populations.",
                supporting_source_ids=ids,
            ),
            GapItem(
                title=f"Conflicting short-term outcome results across recent {specialty} studies",
                description="Recent studies report inconsistent effect directions for the primary outcome.",
                gap_type="conflicting_results",
                why_it_matters="A pooled analysis could resolve the uncertainty and inform practice.",
                supporting_source_ids=ids[:2],
            ),
        ])

    def ideas(self, specialty, gap, records, doctor_profiles, feedback=""):
        pico = Pico(
            population=f"Adults treated for conditions within {specialty}",
            intervention_or_exposure="Intervention highlighted in the gap",
            comparison="Standard care",
            outcomes="Primary clinical outcome at 12 months; safety events",
        )
        return IdeasOutput(ideas=[
            IdeaItem(
                title=f"Retrospective multicentre cohort: {gap['title']}",
                study_type="original_article",
                research_question="Is the intervention associated with better 12-month outcomes than standard care in our network's population?",
                pico=pico,
                design_summary="Retrospective cohort across network hospitals with propensity-score adjustment.",
                rationale="Provides real-world evidence from an under-represented setting.",
                feasibility="Requires access to hospital records for ~300 patients; 2-3 participating sites.",
                estimated_duration_months=9,
                pubmed_query=f"{specialty} AND real-world AND cohort",
            ),
            IdeaItem(
                title=f"Systematic review and meta-analysis: {gap['title']}",
                study_type="meta_analysis",
                research_question="What is the pooled effect of the intervention versus standard care?",
                pico=pico,
                design_summary="PRISMA 2020 systematic review with random-effects meta-analysis.",
                rationale="Pools conflicting studies to estimate the overall effect and explore heterogeneity.",
                feasibility="Two reviewers; PubMed, Embase, CENTRAL; no patient data needed.",
                estimated_duration_months=6,
                pubmed_query=f"{specialty} AND meta-analysis",
            ),
        ])

    def proposal(self, specialty, idea, gap, doctor, records, existing, feedback=""):
        is_ma = idea["study_type"] == "meta_analysis"
        return ProposalOutput(
            title=idea["title"],
            background=f"[Demo output] Background for {specialty}, drawn from the month's literature update.",
            rationale_and_gap=gap["description"],
            objectives=["Primary: " + idea["research_question"], "Secondary: assess safety and subgroup effects"],
            research_question=idea["research_question"],
            pico=Pico(**idea["pico"]),
            study_design=idea["design_summary"],
            population_and_eligibility=idea["pico"]["population"],
            data_sources_or_search_strategy="PubMed, Embase, Cochrane CENTRAL from inception; no language limits."
            if is_ma else "Electronic health records of participating network hospitals.",
            outcomes=idea["pico"]["outcomes"],
            sample_size_or_power="Not applicable (all eligible studies)." if is_ma else "Target n=300 for 80% power to detect HR 0.70.",
            statistical_analysis="Random-effects (REML) model; I² heterogeneity; Egger's test." if is_ma
            else "Propensity-score-weighted Cox regression; sensitivity analyses.",
            risk_of_bias_and_quality="RoB 2 / ROBINS-I; GRADE certainty." if is_ma else "STROBE reporting checklist.",
            ethics_and_registration="Register on PROSPERO before screening." if is_ma else "Local IRB approval; waiver of consent for retrospective data.",
            timeline=[
                TimelineStep(phase="Protocol and approvals", months="1-2", activities="Finalise protocol; ethics or PROSPERO registration"),
                TimelineStep(phase="Data collection", months="3-5", activities="Screening and extraction" if is_ma else "Record review"),
                TimelineStep(phase="Analysis and writing", months="6-8", activities="Analysis, manuscript, submission"),
            ],
            expected_impact="Fills an evidence gap relevant to the network's patients.",
            target_journals=["(to be suggested by the researcher)"],
            duplicate_assessment=DuplicateAssessment(
                overlap_level="none" if not existing else "partial",
                overlapping_ids=[e["source_id"] for e in existing[:3]],
                note="Demo assessment; verify manually.",
            ),
            references=[f"{r['source_id']}: {r['title']}" for r in records[:5]],
        )
