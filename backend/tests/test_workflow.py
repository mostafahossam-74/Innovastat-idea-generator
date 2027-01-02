import re

from app import pipeline
from app.db import SessionLocal
from app.models import User, as_utc, utcnow
from tests.conftest import approve, as_user, emails_to, specialty_id, start_run


def _token(text, action="accept"):
    return re.search(rf"/respond/([\w-]+)\?a={action}", text).group(1)


def _proposals(run):
    return [i for i in run["ideas"] if i["proposal_id"]]


def test_monthly_run_ranks_ideas_and_prepares_top_proposals(client, users):
    run = start_run(client, users)
    assert run["status"] == "ready" and run["briefing_status"] == "pending_coordinator"
    assert {a["source"] for a in run["articles"]} == {"pubmed", "clinicaltrials", "web"}
    assert len(run["gaps"]) == 3 and len(run["ideas"]) == 6
    # Each gap was checked against the whole literature, not only this month's articles.
    gap = run["gaps"][0]
    assert gap["literature_query"] and gap["report"]["status"] == "partly_addressed"
    assert gap["report"]["current_evidence"] and gap["report"]["path_to_gap"] and gap["report"]["from_new_publications"]
    study = gap["report"]["key_studies"][0]
    assert study["journal"] == "Sample Journal of Medicine" and study["published"] == "2019 Mar 14"  # taken from the record
    assert study["summary"] and study["strengths"] and study["limitations"]
    earlier = [a for a in run["articles"] if a["background"]]
    assert len(earlier) == 3 and len(run["articles"]) > 3
    ideas = run["ideas"]
    assert [i["rank"] for i in ideas] == [1, 2, 3, 4, 5, 6]
    assert [i["overall"] for i in ideas] == sorted((i["overall"] for i in ideas), reverse=True)
    assert all(i["overall"] == sum(i["scores"].values()) / 4 for i in ideas)
    # Only the strongest get a proposal automatically.
    assert [bool(i["proposal_id"]) for i in ideas] == [True] * 4 + [False] * 2
    # Ideas are not limited to one design, and each says where its data comes from.
    assert len({i["study_type"] for i in ideas}) == 6
    cohort = next(i for i in ideas if i["study_type"] == "retrospective_cohort")
    assert cohort["data_source"] == "client_institution" and "hospital's records" in cohort["data_requirements"]
    assert next(i for i in ideas if i["study_type"] == "meta_analysis")["data_source"] == "published_literature"
    assert all(i["proposal_status"] == "pending_coordinator" for i in _proposals(run))


def test_proposal_goes_coordinator_supervisor_report_client_project(client, users):
    sara, hany, omar = (as_user(users[k]) for k in ("sara", "hany", "omar"))
    run = start_run(client, users)
    pid = _proposals(run)[0]["proposal_id"]
    p = client.get(f"/api/items/proposal/{pid}", headers=sara).json()
    assert p["client"] and p["can_review"] and p["coordinator"] == "Sara Coordinator"
    # Offer it to Omar specifically.
    assert client.post(f"/api/proposals/{pid}/client", json={"client_id": users["omar"]["id"]}, headers=sara).status_code == 200

    # The supervisor cannot act before the coordinator, and the coordinator cannot do the supervisor's step.
    assert client.post(f"/api/items/proposal/{pid}/review", json={"decision": "approve"}, headers=hany).status_code == 400
    client.post(f"/api/items/proposal/{pid}/review", json={"decision": "approve"}, headers=sara)
    assert client.post(f"/api/items/proposal/{pid}/review", json={"decision": "approve"}, headers=sara).status_code == 400
    # Supervisor asks for minor changes: a comment is required, and it returns to the coordinator.
    assert client.post(f"/api/items/proposal/{pid}/review", json={"decision": "return"}, headers=hany).status_code == 400
    r = client.post(f"/api/items/proposal/{pid}/review", json={"decision": "return", "comment": "Tighten the outcomes"}, headers=hany)
    assert r.json()["status"] == "pending_coordinator"
    client.patch(f"/api/items/proposal/{pid}", json={"content": {"outcomes": "All-cause mortality at 12 months"}}, headers=sara)
    assert approve(client, users, "proposal", pid)["status"] == "approved"

    # Nothing has reached the client yet.
    assert client.get("/api/my/proposals", headers=omar).json() == []
    assert not any("proposal" in m[0] for m in emails_to("omar@example.org"))

    # The report goes out with the client's next scheduled report.
    assert pipeline.send_due_reports() == 1
    subject, text, html = emails_to("omar@example.org")[-1]
    assert "1 research proposal" in subject and "All-cause mortality at 12 months" in text and ">Accept</a>" in html
    assert "Study type: " in text and "WHAT YOU WOULD NEED TO PROVIDE" in text
    # The client gets the evidence behind the proposal, with each main study's journal, date, strengths and limitations.
    for part in ("EVIDENCE REPORT", "THE CURRENT EVIDENCE", "HOW THE GAP WAS IDENTIFIED", "WHAT THIS STUDY WILL ADD", "MAIN STUDIES",
                 "(Sample Journal of Medicine, 2019 Mar 14)", "Strengths: ", "Limitations: "):
        assert part in text, part
    assert "Evidence report</h3>" in html
    mine = client.get("/api/my/proposals", headers=omar).json()
    assert len(mine) == 1 and mine[0]["status"] == "sent" and "duplicate_check" not in mine[0]
    # A second run of the daily job sends nothing: the next report is a month away.
    assert pipeline.send_due_reports() == 0

    # The e-mail link opens a page without changing anything, then the client accepts.
    token = _token(text)
    assert client.get(f"/api/public/respond/{token}").json()["client"] == "Dr. Omar Cardio"
    assert client.get(f"/api/items/proposal/{pid}", headers=sara).json()["status"] == "sent"
    assert client.post(f"/api/public/respond/{token}", json={"action": "accept"}).status_code == 200
    assert client.post(f"/api/public/respond/{token}", json={"action": "decline"}).status_code == 404  # single use

    # The coordinator registers the project by hand and tracks progress.
    assert [i["id"] for i in client.get("/api/queue", headers=sara).json() if i["status"] == "accepted"] == [pid]
    project = client.post(f"/api/proposals/{pid}/project", json={}, headers=sara).json()
    assert project["stage"] == "accepted" and project["client"] == "Dr. Omar Cardio"
    assert client.post(f"/api/proposals/{pid}/project", json={}, headers=sara).status_code == 400
    assert not [i for i in client.get("/api/queue", headers=sara).json() if i["status"] == "accepted"]
    url = f"/api/projects/{project['id']}/updates"
    client.post(url, json={"stage": "protocol", "note": "Internal: statistician assigned"}, headers=sara)
    client.post(url, json={"stage": "ethics_approval", "note": "Submitted to the IRB", "shared": True}, headers=sara)
    assert client.post(url, json={"stage": "nonsense"}, headers=sara).status_code == 400
    assert client.post(url, json={"stage": "analysis"}, headers=omar).status_code == 403

    # The client sees the stage and shared notes only.
    seen = client.get(f"/api/projects/{project['id']}", headers=omar).json()
    assert seen["stage"] == "ethics_approval"
    assert [u["note"] for u in seen["updates"]] == ["Project registered.", "", "Submitted to the IRB"]
    assert {u["author"] for u in seen["updates"]} == {"Innovastat"}
    assert "ethics approval" in emails_to("omar@example.org")[-1][1]


def test_clients_cannot_see_internal_work(client, users):
    omar, lina = as_user(users["omar"]), as_user(users["lina"])
    run = start_run(client, users)
    pid = _proposals(run)[0]["proposal_id"]
    for url in ("/api/runs", f"/api/runs/{run['id']}", "/api/ideas", "/api/proposals", "/api/briefings", "/api/queue",
                f"/api/items/proposal/{pid}", f"/api/items/briefing/{run['briefing_id']}", "/api/clients", "/api/users",
                "/api/specialties", "/api/stats", "/api/tasks"):
        assert client.get(url, headers=omar).status_code == 403, url
    # A client only ever sees their own projects.
    project = client.post("/api/projects", json={"client_id": users["omar"]["id"], "title": "Registry study",
                                                 "study_type": "case_report"}, headers=as_user(users["sara"])).json()
    assert len(client.get("/api/projects", headers=omar).json()) == 1
    assert client.get("/api/projects", headers=lina).json() == []
    assert client.get(f"/api/projects/{project['id']}", headers=lina).status_code == 404
    # And cannot answer a proposal that was not sent to them.
    assert client.post(f"/api/my/proposals/{pid}/respond", json={"action": "accept"}, headers=omar).status_code == 404


def test_declined_proposal_is_offered_to_the_next_client(client, users):
    sara = as_user(users["sara"])
    # Lina subscribes to the Heart failure subspecialty: she gets its proposals, not Cardiology's.
    run = start_run(client, users, "Heart failure")
    pid = _proposals(run)[0]["proposal_id"]
    p = client.get(f"/api/items/proposal/{pid}", headers=sara).json()
    # Omar's Cardiology subscription covers the subspecialty as well.
    assert {c["name"] for c in p["eligible_clients"]} == {"Dr. Omar Cardio", "Dr. Lina Heart"}
    client.post(f"/api/proposals/{pid}/client", json={"client_id": users["lina"]["id"]}, headers=sara)
    approve(client, users, "proposal", pid)
    assert client.post(f"/api/clients/{users['lina']['id']}/report", headers=sara).json() == {"proposals": 1}
    r = client.post(f"/api/my/proposals/{pid}/respond", json={"action": "decline", "comment": "No time"}, headers=as_user(users["lina"]))
    assert r.json()["status"] == "declined"
    p = client.get(f"/api/items/proposal/{pid}", headers=sara).json()
    assert p["status"] == "approved" and p["client"] == "Dr. Omar Cardio"
    assert [c["name"] for c in p["eligible_clients"]] == ["Dr. Omar Cardio"]
    assert client.get("/api/my/proposals", headers=as_user(users["lina"])).json() == []
    # Omar declines too: nobody is left.
    client.post(f"/api/clients/{users['omar']['id']}/report", headers=sara)
    client.post(f"/api/my/proposals/{pid}/respond", json={"action": "decline"}, headers=as_user(users["omar"]))
    assert client.get(f"/api/items/proposal/{pid}", headers=sara).json()["status"] == "declined"


def test_client_requests_changes_and_it_is_reviewed_again(client, users):
    sara, omar = as_user(users["sara"]), as_user(users["omar"])
    pid = _proposals(start_run(client, users))[0]["proposal_id"]
    client.post(f"/api/proposals/{pid}/client", json={"client_id": users["omar"]["id"]}, headers=sara)
    approve(client, users, "proposal", pid)
    client.post(f"/api/clients/{users['omar']['id']}/report", headers=sara)
    assert client.post(f"/api/my/proposals/{pid}/respond", json={"action": "changes"}, headers=omar).status_code == 400
    client.post(f"/api/my/proposals/{pid}/respond", json={"action": "changes", "comment": "Use our registry data"}, headers=omar)

    p = client.get(f"/api/items/proposal/{pid}", headers=sara).json()
    assert p["status"] == "changes_requested" and p["client_comment"] == "Use our registry data"
    # The agent revises with the client's comment; then coordinator and supervisor approve again.
    client.post(f"/api/items/proposal/{pid}/regenerate", json={"feedback": ""}, headers=sara)
    p = client.get(f"/api/items/proposal/{pid}", headers=sara).json()
    assert p["status"] == "pending_coordinator" and p["version"] == 2
    assert "Use our registry data" in p["content"]["background"]
    assert approve(client, users, "proposal", pid)["status"] == "approved"
    client.post(f"/api/clients/{users['omar']['id']}/report", headers=sara)
    assert client.get("/api/my/proposals", headers=omar).json()[0]["status"] == "sent"
    decisions = [r["decision"] for r in client.get(f"/api/items/proposal/{pid}", headers=sara).json()["reviews"]]
    assert decisions == ["approve", "approve", "changes", "approve", "approve"]


def test_coordinator_only_acts_on_their_specialties(client, users):
    sara, admin = as_user(users["sara"]), as_user(users["admin"])
    run = start_run(client, users, "Oncology")  # coordinated by the administrator
    pid = _proposals(run)[0]["proposal_id"]
    assert client.get(f"/api/items/proposal/{pid}", headers=sara).json()["can_review"] is False
    assert client.post(f"/api/items/proposal/{pid}/review", json={"decision": "approve"}, headers=sara).status_code == 400
    assert pid not in [i["id"] for i in client.get("/api/queue", headers=sara).json()]
    assert client.post(f"/api/items/proposal/{pid}/review", json={"decision": "approve"}, headers=admin).status_code == 200
    # Oncology has no subscribed client, so the supervisor cannot approve until one is assigned.
    r = client.post(f"/api/items/proposal/{pid}/review", json={"decision": "approve"}, headers=as_user(users["hany"]))
    assert r.status_code == 400 and "Assign a client" in r.json()["detail"]


def test_on_request_proposal_validity_check_and_concern(client, users):
    sara = as_user(users["sara"])
    run = start_run(client, users)
    spare = next(i for i in run["ideas"] if not i["proposal_id"])
    p = client.post(f"/api/ideas/{spare['id']}/proposal", headers=sara).json()
    assert p["status"] == "generating"
    assert client.get(f"/api/items/proposal/{p['id']}", headers=sara).json()["status"] == "pending_coordinator"
    assert client.post(f"/api/ideas/{spare['id']}/proposal", headers=sara).status_code == 400

    # The team's own idea: validity and novelty check, then it sits with the other ideas.
    body = {"specialty_id": specialty_id(client, users), "text": "Meta-analysis of SGLT2 inhibitors in HFpEF patients over 80"}
    assert client.post("/api/ideas/check", json=body | {"text": "too short"}, headers=sara).status_code == 400
    client.post("/api/ideas/check", json=body, headers=sara)
    task = client.get("/api/tasks", headers=sara).json()[0]
    assert task["status"] == "done" and task["output"]["verdict"] == "revise" and task["output"]["existing"]
    idea = next(i for i in client.get("/api/ideas", headers=sara).json() if i["id"] == task["idea_id"])
    assert idea["origin"] == "team" and idea["study_type"] == "meta_analysis" and idea["rank"] is None
    assert client.post(f"/api/ideas/{idea['id']}/proposal", headers=sara).status_code == 200

    # A concern about a proposal is answered by the agent and kept with the proposal.
    client.post(f"/api/proposals/{p['id']}/concern", json={"question": "Is the sample size realistic?"}, headers=sara)
    concerns = client.get(f"/api/items/proposal/{p['id']}", headers=sara).json()["concerns"]
    assert len(concerns) == 1 and "sample size" in concerns[0]["output"]["answer"]


def test_briefing_is_reviewed_then_emailed_to_subscribed_clients(client, users):
    run = start_run(client, users)
    bid = run["briefing_id"]
    b = client.get(f"/api/items/briefing/{bid}", headers=as_user(users["sara"])).json()
    assert [len(b["sections"][k]) for k in ("literature", "guidelines", "news", "datasets")] == [4, 1, 1, 1]
    assert client.get("/api/my/briefings", headers=as_user(users["omar"])).json() == []
    done = approve(client, users, "briefing", bid)
    assert done["status"] == "sent" and done["recipients"] == 1  # Omar; Lina's subspecialty does not cover Cardiology
    subject, text, html = emails_to("omar@example.org")[-1]
    assert subject == "Innovastat Cardiology briefing: 2026-11" and "GUIDELINES" in text and "guidelines.example.org" in html
    assert not emails_to("lina@example.org")
    assert len(client.get("/api/my/briefings", headers=as_user(users["omar"])).json()) == 1
    # Mona's subscription is not active: nothing for her even in her own specialty.
    approve(client, users, "briefing", start_run(client, users, "Oncology")["briefing_id"], coordinator="admin")
    assert not emails_to("mona@example.org")
    assert client.get("/api/my/briefings", headers=as_user(users["mona"])).json() == []


def test_report_frequency_sets_the_next_report_date(client, users):
    omar = as_user(users["omar"])
    me = client.get("/api/me", headers=omar).json()
    client.put("/api/me", json={"name": me["name"], "report_frequency": "biweekly"}, headers=omar)
    pipeline.send_due_reports()  # nothing to send, but the schedule moves on
    with SessionLocal() as db:
        u = db.get(User, users["omar"]["id"])
        days = (as_utc(u.next_report_at) - utcnow()).days
    assert 12 <= days <= 14


def test_any_study_type_can_be_registered_and_unknown_ones_are_refused(client, users):
    sara = as_user(users["sara"])
    types = client.get("/api/public/study-types").json()
    assert {"case_report", "health_economics", "cross_sectional", "retrospective_cohort", "narrative_review"} <= set(types["study_types"])
    assert "client_institution" in types["data_sources"]
    body = {"client_id": users["omar"]["id"], "title": "Cost-effectiveness of remote monitoring"}
    assert client.post("/api/projects", json=body | {"study_type": "health_economics"}, headers=sara).json()["study_type"] == "health_economics"
    assert client.post("/api/projects", json=body | {"study_type": "made_up"}, headers=sara).status_code == 400
    # The team's own idea keeps the design they describe.
    client.post("/api/ideas/check", json={"specialty_id": specialty_id(client, users),
                                          "text": "Case report of fulminant myocarditis after a viral infection"}, headers=sara)
    idea_id = client.get("/api/tasks", headers=sara).json()[0]["idea_id"]
    idea = next(i for i in client.get("/api/ideas", headers=sara).json() if i["id"] == idea_id)
    assert idea["study_type"] == "case_report" and idea["data_source"] == "client_institution"


def test_answered_gaps_are_dropped_and_unknown_studies_are_not_cited(client, users, monkeypatch):
    from app.ai import mock
    from app.ai.schemas import KeyStudy

    real = mock.MockAgent.assess_gap

    def assess(self, specialty, period, gap, new_records, literature, query):
        out = real(self, specialty, period, gap, new_records, literature, query)
        if gap["title"].startswith("Long-term"):
            out.status = "already_answered"
        out.key_studies.append(KeyStudy(source_id="PMID:00000000", design="x", summary="invented", strengths="x", limitations="x"))
        return out

    monkeypatch.setattr(mock.MockAgent, "assess_gap", assess)
    run = start_run(client, users)
    assert [g["title"][:9] for g in run["gaps"]] == ["Under-rep", "Real-worl"]
    ids = [s["source_id"] for g in run["gaps"] for s in g["report"]["key_studies"]]
    assert ids and "PMID:00000000" not in ids


def test_briefing_items_carry_a_date_and_a_critical_appraisal(client, users):
    run = start_run(client, users)
    b = client.get(f"/api/items/briefing/{run['briefing_id']}", headers=as_user(users["sara"])).json()
    item = b["sections"]["literature"][0]
    assert item["date"] == "2026 Nov" and item["appraisal"]
    approve(client, users, "briefing", run["briefing_id"])
    text = emails_to("omar@example.org")[-1][1]
    assert "(2026 Nov)" in text and "Appraisal: " in text
