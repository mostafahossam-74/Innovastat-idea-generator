from app.literature import clinicaltrials, period_bounds, pubmed

EFETCH = """<?xml version="1.0"?>
<PubmedArticleSet><PubmedArticle><MedlineCitation><PMID>38000001</PMID><Article>
<Journal><JournalIssue><PubDate><Year>2026</Year><Month>Nov</Month></PubDate></JournalIssue><Title>The Lancet</Title></Journal>
<ArticleTitle>SGLT2 inhibitors in <i>HFpEF</i>: a trial</ArticleTitle>
<Abstract><AbstractText Label="BACKGROUND">Unclear benefit.</AbstractText><AbstractText Label="RESULTS">HR 0.80.</AbstractText></Abstract>
<PublicationTypeList><PublicationType>Randomized Controlled Trial</PublicationType></PublicationTypeList>
</Article></MedlineCitation></PubmedArticle></PubmedArticleSet>"""


def test_parse_pubmed():
    [r] = pubmed.parse_efetch(EFETCH)
    assert r.source_id == "PMID:38000001"
    assert r.title == "SGLT2 inhibitors in HFpEF: a trial"
    assert r.abstract == "BACKGROUND: Unclear benefit.\nRESULTS: HR 0.80."
    assert r.journal == "The Lancet" and r.published == "2026 Nov"
    assert r.publication_types == ["Randomized Controlled Trial"]


def test_parse_clinicaltrials():
    payload = {"studies": [{"protocolSection": {
        "identificationModule": {"nctId": "NCT06000001", "briefTitle": "Brief", "officialTitle": "Official title"},
        "statusModule": {"overallStatus": "RECRUITING", "studyFirstPostDateStruct": {"date": "2026-11-02"}},
        "designModule": {"studyType": "INTERVENTIONAL", "phases": ["PHASE3"]},
        "descriptionModule": {"briefSummary": "Summary"}}}]}
    [r] = clinicaltrials.parse_studies(payload)
    assert r.source_id == "NCT06000001" and r.title == "Official title"
    assert r.publication_types == ["INTERVENTIONAL", "RECRUITING", "PHASE3"]


def test_period_bounds():
    s, e = period_bounds("2024-02")
    assert (s.isoformat(), e.isoformat()) == ("2024-02-01", "2024-02-29")
