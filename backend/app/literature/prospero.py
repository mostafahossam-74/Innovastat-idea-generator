"""PROSPERO (registered systematic reviews).

PROSPERO does not publish a documented public search API. This client is off by
default (PROSPERO_ENABLED=false). When enabled, it calls PROSPERO_SEARCH_URL with
the query and maps a JSON list of records. Confirm the endpoint and response
format with the Centre for Reviews and Dissemination (or an institutional data
agreement) before relying on it. Without it, the duplicate check still searches
PubMed for published systematic reviews and meta-analyses.
"""

import httpx

from ..config import get_settings
from .base import Record


class ProsperoUnavailable(RuntimeError):
    pass


def search(query: str, max_results: int = 20, client: httpx.Client | None = None) -> list[Record]:
    s = get_settings()
    if not s.prospero_enabled:
        raise ProsperoUnavailable("PROSPERO search is not configured (PROSPERO_ENABLED=false).")
    own = client is None
    client = client or httpx.Client(timeout=s.http_timeout_seconds)
    try:
        r = client.get(s.prospero_search_url, params={"q": query, "limit": max_results})
        r.raise_for_status()
        data = r.json()
        items = data if isinstance(data, list) else data.get("results") or data.get("records") or []
        records = []
        for it in items[:max_results]:
            crd = str(it.get("registration_number") or it.get("crd") or it.get("id") or "")
            if not crd:
                continue
            records.append(Record(
                source="prospero",
                external_id=crd if crd.upper().startswith("CRD") else f"CRD{crd}",
                title=it.get("title", ""),
                abstract=it.get("review_question") or it.get("summary", ""),
                journal="PROSPERO",
                published=str(it.get("registration_date") or it.get("date") or ""),
                publication_types=["Registered systematic review"],
                url=f"https://www.crd.york.ac.uk/prospero/display_record.php?RecordID={crd.removeprefix('CRD')}",
            ))
        return records
    finally:
        if own:
            client.close()
