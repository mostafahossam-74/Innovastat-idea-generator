"""The kinds of study the agent can suggest, and where each one's data comes from."""

STUDY_TYPES = {
    # Evidence synthesis
    "meta_analysis": "Systematic review and meta-analysis",
    "systematic_review": "Systematic review",
    "scoping_review": "Scoping review",
    "narrative_review": "Narrative review",
    # Observational
    "retrospective_cohort": "Retrospective cohort",
    "prospective_cohort": "Prospective cohort",
    "case_control": "Case-control study",
    "cross_sectional": "Cross-sectional study",
    "survey": "Survey study",
    "case_report": "Case report",
    "case_series": "Case series",
    "secondary_data_analysis": "Public dataset or registry analysis",
    # Interventional and other designs
    "randomized_trial": "Randomized trial",
    "non_randomized_trial": "Non-randomized or pilot trial",
    "diagnostic_accuracy": "Diagnostic accuracy study",
    "prediction_model": "Prediction model study",
    "health_economics": "Health economic evaluation",
    "qualitative": "Qualitative study",
    "mixed_methods": "Mixed-methods study",
    "quality_improvement": "Quality improvement or audit",
    "other": "Other",
}

# Reviews of published work: checked against existing reviews and PROSPERO, and need no patient data.
REVIEW_TYPES = {"meta_analysis", "systematic_review", "scoping_review", "narrative_review"}

DATA_SOURCES = {
    "published_literature": "Published literature",
    "client_institution": "Existing records at the researcher's institution",
    "new_data_collection": "New data the researcher collects",
    "public_dataset": "Public dataset or registry",
    "mixed": "A mix of sources",
}


def is_review(study_type: str) -> bool:
    return study_type in REVIEW_TYPES
