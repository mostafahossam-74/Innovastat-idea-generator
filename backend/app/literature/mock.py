"""Offline sample records (LITERATURE_MODE=mock) so the app can be demonstrated without network access."""

from .base import Record


def monthly(specialty: str) -> list[Record]:
    return [
        Record("pubmed", f"9000000{i}", f"[Sample] {title} in {specialty.lower()}",
               abstract=f"Sample abstract describing {title.lower()}. Replace with live data by setting LITERATURE_MODE=live.",
               journal=journal, published="2026 Nov", publication_types=[ptype],
               url=f"https://pubmed.ncbi.nlm.nih.gov/9000000{i}/")
        for i, (title, journal, ptype) in enumerate([
            ("Randomised trial of a new first-line therapy", "Sample Journal of Medicine", "Randomized Controlled Trial"),
            ("Ten-year outcomes from a national registry", "Sample Epidemiology", "Observational Study"),
            ("Updated meta-analysis of diagnostic accuracy", "Sample Reviews", "Meta-Analysis"),
            ("Machine-learning risk score external validation", "Sample Digital Health", "Validation Study"),
            ("Sex differences in treatment response", "Sample Clinical Research", "Journal Article"),
        ])
    ] + [
        Record("clinicaltrials", "NCT09000001", f"[Sample] Ongoing pragmatic trial in {specialty.lower()}",
               abstract="Sample registered trial comparing two management strategies.",
               journal="ClinicalTrials.gov", published="2026-11-10",
               publication_types=["INTERVENTIONAL", "RECRUITING"], url="https://clinicaltrials.gov/study/NCT09000001"),
    ]


def duplicates(query: str) -> list[Record]:
    return [Record("pubmed", "90000099", "[Sample] Earlier systematic review on a related question",
                   abstract="Sample review with partial overlap.", journal="Sample Reviews",
                   published="2023", publication_types=["Systematic Review"],
                   url="https://pubmed.ncbi.nlm.nih.gov/90000099/")]


def background(query: str) -> list[Record]:
    """Earlier work on a question, as the whole-literature search would return it."""
    return [
        Record("pubmed", f"9000010{i}", f"[Sample] {title}", abstract=f"Sample abstract: {title.lower()}.",
               journal=journal, published=published, publication_types=[ptype],
               url=f"https://pubmed.ncbi.nlm.nih.gov/9000010{i}/")
        for i, (title, journal, published, ptype) in enumerate([
            ("Landmark randomised trial on the question", "Sample Journal of Medicine", "2019 Mar 14", "Randomized Controlled Trial"),
            ("Multicentre cohort with five-year follow-up", "Sample Epidemiology", "2021 Sep 02", "Observational Study"),
            ("Systematic review of earlier trials", "Sample Reviews", "2023 Jun 20", "Systematic Review"),
        ])
    ]
