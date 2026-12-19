"""PubMed via NCBI E-utilities (https://www.ncbi.nlm.nih.gov/books/NBK25501/)."""

import xml.etree.ElementTree as ET
from datetime import date

import httpx

from ..config import get_settings
from .base import Record

EUTILS = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"


def _params(**extra) -> dict:
    s = get_settings()
    p = {"db": "pubmed", "tool": s.ncbi_tool_name, **extra}
    if s.ncbi_email:
        p["email"] = s.ncbi_email
    if s.ncbi_api_key:
        p["api_key"] = s.ncbi_api_key
    return p


def _text(el) -> str:
    return "".join(el.itertext()).strip() if el is not None else ""


def parse_efetch(xml_text: str) -> list[Record]:
    root = ET.fromstring(xml_text)
    records = []
    for art in root.iter("PubmedArticle"):
        pmid = _text(art.find("MedlineCitation/PMID"))
        a = art.find("MedlineCitation/Article")
        if a is None or not pmid:
            continue
        parts = []
        for ab in a.findall("Abstract/AbstractText"):
            label = ab.get("Label")
            parts.append(f"{label}: {_text(ab)}" if label else _text(ab))
        pub = a.find("Journal/JournalIssue/PubDate")
        published = " ".join(_text(pub.find(t)) for t in ("Year", "Month", "Day") if pub is not None and pub.find(t) is not None)
        if not published and pub is not None:
            published = _text(pub.find("MedlineDate"))
        records.append(Record(
            source="pubmed",
            external_id=pmid,
            title=_text(a.find("ArticleTitle")),
            abstract="\n".join(parts),
            journal=_text(a.find("Journal/Title")),
            published=published,
            publication_types=[_text(pt) for pt in a.findall("PublicationTypeList/PublicationType")],
            url=f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/",
        ))
    return records


def search(query: str, start: date | None = None, end: date | None = None, max_results: int | None = None,
           client: httpx.Client | None = None) -> list[Record]:
    """Search PubMed. With start/end, limits to records added to PubMed (Entrez date) in that window."""
    s = get_settings()
    own = client is None
    client = client or httpx.Client(timeout=s.http_timeout_seconds)
    try:
        params = _params(term=query, retmode="json", retmax=max_results or s.pubmed_max_results, sort="relevance")
        if start and end:
            params.update(datetype="edat", mindate=start.strftime("%Y/%m/%d"), maxdate=end.strftime("%Y/%m/%d"))
        r = client.get(f"{EUTILS}/esearch.fcgi", params=params)
        r.raise_for_status()
        ids = r.json().get("esearchresult", {}).get("idlist", [])
        if not ids:
            return []
        r = client.get(f"{EUTILS}/efetch.fcgi", params=_params(id=",".join(ids), retmode="xml"))
        r.raise_for_status()
        return parse_efetch(r.text)
    finally:
        if own:
            client.close()
