from tests.conftest import as_user


def approve(client, users, item_type, item_id):
    r = client.post(f"/api/items/{item_type}/{item_id}/review", json={"decision": "approve"}, headers=as_user(users["sara"]))
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "pending_admin"
    r = client.post(f"/api/items/{item_type}/{item_id}/review", json={"decision": "approve"}, headers=as_user(users["admin"]))
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "approved"


def cardiology_id(client, users):
    specs = client.get("/api/specialties", headers=as_user(users["admin"])).json()
    return next(s["id"] for s in specs if s["name"] == "Cardiology")


def test_full_pipeline(client, users):
    admin, sara, omar, lina, mona = (users[k] for k in ("admin", "sara", "omar", "lina", "mona"))

    # Step 1: monthly scan produces a digest waiting for the researcher.
    r = client.post("/api/runs", json={"specialty_id": cardiology_id(client, users), "period": "2026-11"}, headers=as_user(admin))
    assert r.status_code == 200, r.text
    run = client.get(f"/api/runs/{r.json()['id']}", headers=as_user(admin)).json()
    assert run["article_count"] > 0
    assert run["digest"]["status"] == "pending_researcher"
    assert [i["type"] for i in client.get("/api/queue", headers=as_user(sara)).json()] == ["digest"]
    assert client.get("/api/queue", headers=as_user(admin)).json() == []

    # Step 2: digest approved by researcher then admin -> gaps generated.
    approve(client, users, "digest", run["digest"]["id"])
    run = client.get(f"/api/runs/{run['id']}", headers=as_user(admin)).json()
    assert len(run["gaps"]) >= 1
    gap = run["gaps"][0]
    assert gap["status"] == "pending_researcher" and gap["ideas"] == []

    # Step 3: gap approved -> ideas generated; idea approved -> sent to cardiology doctors only.
    approve(client, users, "gap", gap["id"])
    gap = client.get(f"/api/items/gap/{gap['id']}", headers=as_user(admin)).json()
    assert {i["study_type"] for i in gap["ideas"]} == {"original_article", "meta_analysis"}
    idea = gap["ideas"][0]
    assert client.get("/api/doctor/ideas", headers=as_user(omar)).json() == []
    approve(client, users, "idea", idea["id"])
    omar_inbox = client.get("/api/doctor/ideas", headers=as_user(omar)).json()
    assert len(omar_inbox) == 1 and len(client.get("/api/doctor/ideas", headers=as_user(lina)).json()) == 1
    assert client.get("/api/doctor/ideas", headers=as_user(mona)).json() == []

    # Step 4: doctor accepts -> proposal prepared, hidden from doctor until admin approval.
    a = client.post(f"/api/assignments/{omar_inbox[0]['id']}/respond", json={"accept": True, "note": "Happy to lead"},
                    headers=as_user(omar)).json()
    assert a["proposal_status"] == "in_preparation" and a["proposal"] is None
    queue = client.get("/api/queue", headers=as_user(sara)).json()
    proposal = next(i for i in queue if i["type"] == "proposal")
    assert proposal["duplicate_check"]["searched"]
    assert proposal["content"]["objectives"]

    approve(client, users, "proposal", proposal["id"])
    delivered = client.get("/api/doctor/ideas", headers=as_user(omar)).json()[0]
    assert delivered["proposal_status"] == "delivered"
    assert delivered["proposal"]["title"]

    # Audit trail
    item = client.get(f"/api/items/proposal/{proposal['id']}", headers=as_user(admin)).json()
    assert [(r["role"], r["decision"]) for r in item["reviews"]] == [("researcher", "approve"), ("admin", "approve")]

    titles = [n["title"] for n in client.get("/api/notifications", headers=as_user(omar)).json()["items"]]
    assert titles[0].startswith("Your research proposal is ready") and titles[1].startswith("New research idea")
    from app.db import SessionLocal
    from app.models import Job
    with SessionLocal() as db:
        sent_to = [j.args[0] for j in db.query(Job).filter(Job.kind == "send_email", Job.status == "done")]
    assert sent_to.count("omar@example.org") == 2 and "mona@example.org" not in sent_to

    stats = client.get("/api/stats", headers=as_user(admin)).json()
    assert stats["delivered_proposals"] == 1 and stats["accepted_ideas"] == 1


def _digest(client, users):
    r = client.post("/api/runs", json={"specialty_id": cardiology_id(client, users), "period": "2026-10"}, headers=as_user(users["admin"]))
    return client.get(f"/api/runs/{r.json()['id']}", headers=as_user(users["admin"])).json()["digest"]


def test_review_permissions(client, users):
    d = _digest(client, users)
    url = f"/api/items/digest/{d['id']}/review"
    # Doctors can't review; admin can't skip the researcher; researcher can't give final approval.
    assert client.post(url, json={"decision": "approve"}, headers=as_user(users["omar"])).status_code == 403
    assert client.post(url, json={"decision": "approve"}, headers=as_user(users["admin"])).status_code == 400
    assert client.post(url, json={"decision": "reject"}, headers=as_user(users["sara"])).status_code == 400  # needs comment
    assert client.post(url, json={"decision": "approve"}, headers=as_user(users["sara"])).status_code == 200
    assert client.post(url, json={"decision": "approve"}, headers=as_user(users["sara"])).status_code == 400
    # Admin returns it to the researcher with a comment.
    r = client.post(url, json={"decision": "return", "comment": "Add guideline updates"}, headers=as_user(users["admin"]))
    assert r.json()["status"] == "pending_researcher"
    assert client.get("/api/runs", headers=as_user(users["omar"])).status_code == 403
    assert client.get("/api/queue").status_code == 401


def test_duplicate_run_rejected(client, users):
    _digest(client, users)
    r = client.post("/api/runs", json={"specialty_id": cardiology_id(client, users), "period": "2026-10"}, headers=as_user(users["admin"]))
    assert r.status_code == 400


def test_edit_and_regenerate(client, users):
    d = _digest(client, users)
    r = client.patch(f"/api/items/digest/{d['id']}", json={"summary": "Edited by researcher"}, headers=as_user(users["sara"]))
    assert r.json()["summary"] == "Edited by researcher"
    assert client.patch(f"/api/items/digest/{d['id']}", json={"summary": "x"}, headers=as_user(users["admin"])).status_code == 400
    assert client.patch(f"/api/items/digest/{d['id']}", json={"run_id": 99}, headers=as_user(users["sara"])).status_code == 400
    client.post(f"/api/items/digest/{d['id']}/review", json={"decision": "reject", "comment": "Too thin"}, headers=as_user(users["sara"]))
    assert client.post(f"/api/items/digest/{d['id']}/regenerate", headers=as_user(users["sara"])).status_code == 200
    d2 = client.get(f"/api/items/digest/{d['id']}", headers=as_user(users["sara"])).json()
    assert d2["status"] == "pending_researcher"


def test_doctor_decline(client, users):
    admin = users["admin"]
    run = client.post("/api/runs", json={"specialty_id": cardiology_id(client, users), "period": "2026-09"}, headers=as_user(admin)).json()
    run = client.get(f"/api/runs/{run['id']}", headers=as_user(admin)).json()
    approve(client, users, "digest", run["digest"]["id"])
    gap = client.get(f"/api/runs/{run['id']}", headers=as_user(admin)).json()["gaps"][0]
    approve(client, users, "gap", gap["id"])
    idea = client.get(f"/api/items/gap/{gap['id']}", headers=as_user(admin)).json()["ideas"][0]
    approve(client, users, "idea", idea["id"])
    inbox = client.get("/api/doctor/ideas", headers=as_user(users["lina"])).json()
    r = client.post(f"/api/assignments/{inbox[0]['id']}/respond", json={"accept": False}, headers=as_user(users["lina"]))
    assert r.json()["response"] == "declined" and r.json()["proposal_status"] is None
    # Can't respond twice, and can't respond to someone else's idea.
    assert client.post(f"/api/assignments/{inbox[0]['id']}/respond", json={"accept": True}, headers=as_user(users["lina"])).status_code == 400
    assert client.post(f"/api/assignments/{inbox[0]['id']}/respond", json={"accept": True}, headers=as_user(users["omar"])).status_code == 400
