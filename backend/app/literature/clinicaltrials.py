"""ClinicalTrials.gov API v2 (https://clinicaltrials.gov/data-api/api)."""

from datetime import date

import httpx

from ..config import get_settings
from .base import Record

API = "https://clinicaltrials.gov/api/v2/studies"


def parse_studies(payload: dict) -> list[Record]:
    records = []
    for study in payload.get("studies", []):
        ps = study.get("protocolSection", {})
        ident = ps.get("identificationModule", {})
        status = ps.get("statusModule", {})
        design = ps.get("designModule", {})
        desc = ps.get("descriptionModule", {})
        nct = ident.get("nctId")
        if not nct:
            continue
        phases = design.get("phases") or []
        types = [t for t in [design.get("studyType"), status.get("overallStatus"), *phases] if t]
        records.append(Record(
            source="clinicaltrials",
            external_id=nct,
            title=ident.get("officialTitle") or ident.get("briefTitle", ""),
            abstract=desc.get("briefSummary", ""),
            journal="ClinicalTrials.gov",
            published=(status.get("studyFirstPostDateStruct") or {}).get("date", ""),
            publication_types=types,
            url=f"https://clinicaltrials.gov/study/{nct}",
        ))
    return records


def search(query: str, start: date | None = None, end: date | None = None, max_results: int | None = None,
           client: httpx.Client | None = None) -> list[Record]:
    """Studies matching the query; with start/end, those first posted or updated in that window."""
    s = get_settings()
    params = {"query.term": query, "pageSize": max_results or s.ctgov_max_results, "format": "json"}
    if start and end:
        params["filter.advanced"] = f"AREA[LastUpdatePostDate]RANGE[{start.isoformat()},{end.isoformat()}]"
    own = client is None
    client = client or httpx.Client(timeout=s.http_timeout_seconds)
    try:
        r = client.get(API, params=params)
        r.raise_for_status()
        return parse_studies(r.json())
    finally:
        if own:
            client.close()
