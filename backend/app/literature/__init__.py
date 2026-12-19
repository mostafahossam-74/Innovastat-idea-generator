"""Literature search across PubMed, ClinicalTrials.gov and PROSPERO.

Each source fails independently: an outage in one source is recorded on the run
and the scan continues with the others.
"""

import calendar
from datetime import date

from ..config import get_settings
from . import clinicaltrials, mock, prospero, pubmed
from .base import Record


def period_bounds(period: str) -> tuple[date, date]:
    year, month = map(int, period.split("-"))
    return date(year, month, 1), date(year, month, calendar.monthrange(year, month)[1])


def monthly_scan(query: str, specialty_name: str, period: str) -> tuple[list[Record], list[str]]:
    """New publications and trial updates for one specialty in one month."""
    if get_settings().literature_mode == "mock":
        return mock.monthly(specialty_name), []
    start, end = period_bounds(period)
    records, errors = [], []
    for name, fn in (("PubMed", pubmed.search), ("ClinicalTrials.gov", clinicaltrials.search)):
        try:
            records.extend(fn(query, start, end))
        except Exception as e:  # noqa: BLE001 - one source failing must not stop the scan
            errors.append(f"{name}: {e}")
    return records, errors


def duplicate_check(query: str, meta_analysis: bool) -> tuple[list[Record], list[str]]:
    """Existing systematic reviews / meta-analyses / registrations that may overlap an idea."""
    if get_settings().literature_mode == "mock":
        return mock.duplicates(query), []
    records, errors = [], []
    review_filter = '(systematic review[pt] OR meta-analysis[pt] OR "systematic review"[ti])'
    try:
        records.extend(pubmed.search(f"({query}) AND {review_filter}", max_results=15))
        if not meta_analysis:
            records.extend(pubmed.search(query, max_results=10))
    except Exception as e:  # noqa: BLE001
        errors.append(f"PubMed: {e}")
    try:
        records.extend(clinicaltrials.search(query, max_results=10))
    except Exception as e:  # noqa: BLE001
        errors.append(f"ClinicalTrials.gov: {e}")
    if meta_analysis:
        try:
            records.extend(prospero.search(query))
        except Exception as e:  # noqa: BLE001
            errors.append(f"PROSPERO: {e}")
    seen, unique = set(), []
    for r in records:
        if r.source_id not in seen:
            seen.add(r.source_id)
            unique.append(r)
    return unique, errors


__all__ = ["Record", "monthly_scan", "duplicate_check", "period_bounds"]
