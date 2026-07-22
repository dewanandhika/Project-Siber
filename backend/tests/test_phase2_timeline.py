"""
CEID Phase 2 - Incident Timeline & Documents backend test suite.

Covers:
- GET/POST /api/threats/{id}/timeline
- POST /api/threats/{id}/documents (multipart, 5MB limit, RBAC)
- GET /api/documents/{id}
- GET /api/threats/{id}
- Auto timeline events on create/status change
- Cascade delete of events & documents
"""
import io
import os
import uuid
import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
if not BASE_URL:
    with open("/app/frontend/.env") as f:
        for line in f:
            if line.startswith("REACT_APP_BACKEND_URL="):
                BASE_URL = line.split("=", 1)[1].strip().rstrip("/")
                break

API = f"{BASE_URL}/api"

ADMIN = {"email": "admin@ceid.id", "password": "Admin@2026"}
ANALYST = {"email": "analyst@ceid.id", "password": "Analyst@2026"}
EXECUTIVE = {"email": "executive@ceid.id", "password": "Executive@2026"}


# ------------- Fixtures -------------
@pytest.fixture(scope="module")
def admin_token():
    r = requests.post(f"{API}/auth/login", json=ADMIN)
    assert r.status_code == 200
    return r.json()["token"]


@pytest.fixture(scope="module")
def analyst_token():
    r = requests.post(f"{API}/auth/login", json=ANALYST)
    assert r.status_code == 200
    return r.json()["token"]


@pytest.fixture(scope="module")
def executive_token():
    r = requests.post(f"{API}/auth/login", json=EXECUTIVE)
    assert r.status_code == 200
    return r.json()["token"]


def hdr(token, json_ct=True):
    h = {"Authorization": f"Bearer {token}"}
    if json_ct:
        h["Content-Type"] = "application/json"
    return h


@pytest.fixture
def new_threat(analyst_token):
    """Create a fresh threat as analyst, cleanup after."""
    payload = {
        "title": "TEST_ Phase2 Timeline Threat",
        "category": "Phishing",
        "severity": "High",
        "region": "Jakarta",
        "platform": "Email",
        "description": "Phase2 test seed",
        "latitude": -6.2088,
        "longitude": 106.8456,
        "reporter": "TEST_pytest",
    }
    r = requests.post(f"{API}/threats", json=payload, headers=hdr(analyst_token))
    assert r.status_code == 200, r.text
    tid = r.json()["id"]
    yield tid
    # cleanup
    requests.delete(f"{API}/threats/{tid}", headers=hdr(analyst_token))


# ------------- GET single threat -------------
class TestGetSingleThreat:
    def test_get_threat_ok(self, admin_token, new_threat):
        r = requests.get(f"{API}/threats/{new_threat}", headers=hdr(admin_token))
        assert r.status_code == 200
        data = r.json()
        assert data["id"] == new_threat
        assert data["title"] == "TEST_ Phase2 Timeline Threat"
        assert "_id" not in data

    def test_get_threat_404(self, admin_token):
        r = requests.get(f"{API}/threats/{uuid.uuid4()}", headers=hdr(admin_token))
        assert r.status_code == 404

    def test_get_threat_unauth(self, new_threat):
        r = requests.get(f"{API}/threats/{new_threat}")
        assert r.status_code == 401


# ------------- Timeline GET / auto-created event -------------
class TestTimelineGet:
    def test_timeline_returns_threat_and_events(self, executive_token, new_threat):
        r = requests.get(f"{API}/threats/{new_threat}/timeline", headers=hdr(executive_token))
        assert r.status_code == 200
        data = r.json()
        assert "threat" in data and "events" in data
        assert data["threat"]["id"] == new_threat
        assert isinstance(data["events"], list)
        # Must have at least the auto 'created' event
        types = [e["type"] for e in data["events"]]
        assert "created" in types, f"expected 'created' event, got {types}"
        created_ev = [e for e in data["events"] if e["type"] == "created"][0]
        assert "id" in created_ev
        assert "created_at" in created_ev
        assert "_id" not in created_ev

    def test_timeline_404_for_nonexistent(self, admin_token):
        r = requests.get(f"{API}/threats/{uuid.uuid4()}/timeline", headers=hdr(admin_token))
        assert r.status_code == 404

    def test_timeline_requires_auth(self, new_threat):
        r = requests.get(f"{API}/threats/{new_threat}/timeline")
        assert r.status_code == 401


# ------------- Timeline POST note -------------
class TestTimelinePostNote:
    def test_analyst_posts_note(self, analyst_token, new_threat):
        r = requests.post(
            f"{API}/threats/{new_threat}/timeline",
            json={"content": "TEST_ investigation note from analyst"},
            headers=hdr(analyst_token),
        )
        assert r.status_code == 200, r.text
        ev = r.json()
        assert ev["type"] == "note"
        assert ev["content"] == "TEST_ investigation note from analyst"
        assert ev["author_role"] == "analyst"
        # verify it now appears in timeline GET
        tl = requests.get(f"{API}/threats/{new_threat}/timeline", headers=hdr(analyst_token)).json()
        note_events = [e for e in tl["events"] if e["type"] == "note"]
        assert any(e["content"] == "TEST_ investigation note from analyst" for e in note_events)

    def test_empty_note_returns_400(self, analyst_token, new_threat):
        r = requests.post(
            f"{API}/threats/{new_threat}/timeline",
            json={"content": "   "},
            headers=hdr(analyst_token),
        )
        assert r.status_code == 400

    def test_executive_forbidden_note(self, executive_token, new_threat):
        r = requests.post(
            f"{API}/threats/{new_threat}/timeline",
            json={"content": "TEST_ exec should be blocked"},
            headers=hdr(executive_token),
        )
        assert r.status_code == 403

    def test_post_note_on_missing_threat(self, analyst_token):
        r = requests.post(
            f"{API}/threats/{uuid.uuid4()}/timeline",
            json={"content": "TEST_ x"},
            headers=hdr(analyst_token),
        )
        assert r.status_code == 404


# ------------- Status change auto-event -------------
class TestStatusChangeEvent:
    def test_status_change_creates_event(self, analyst_token, new_threat):
        # change status
        r = requests.put(
            f"{API}/threats/{new_threat}",
            json={"status": "investigating"},
            headers=hdr(analyst_token),
        )
        assert r.status_code == 200
        assert r.json()["status"] == "investigating"
        # verify status_change event exists
        tl = requests.get(f"{API}/threats/{new_threat}/timeline", headers=hdr(analyst_token)).json()
        types = [e["type"] for e in tl["events"]]
        assert "status_change" in types
        sc = [e for e in tl["events"] if e["type"] == "status_change"][0]
        assert "investigating" in sc["title"]

    def test_same_status_no_new_event(self, analyst_token, new_threat):
        # first move to analysis
        requests.put(f"{API}/threats/{new_threat}", json={"status": "analysis"},
                     headers=hdr(analyst_token))
        tl1 = requests.get(f"{API}/threats/{new_threat}/timeline", headers=hdr(analyst_token)).json()
        count_sc_1 = sum(1 for e in tl1["events"] if e["type"] == "status_change")
        # set same status again
        requests.put(f"{API}/threats/{new_threat}", json={"status": "analysis"},
                     headers=hdr(analyst_token))
        tl2 = requests.get(f"{API}/threats/{new_threat}/timeline", headers=hdr(analyst_token)).json()
        count_sc_2 = sum(1 for e in tl2["events"] if e["type"] == "status_change")
        assert count_sc_2 == count_sc_1, "no new event should be logged when status unchanged"


# ------------- Documents upload/download -------------
class TestDocuments:
    def test_analyst_uploads_document(self, analyst_token, new_threat):
        content = b"TEST_ file content for phase2 upload"
        files = {"file": ("evidence.txt", io.BytesIO(content), "text/plain")}
        data = {"description": "TEST_ evidence upload"}
        r = requests.post(
            f"{API}/threats/{new_threat}/documents",
            files=files, data=data,
            headers={"Authorization": f"Bearer {analyst_token}"},
        )
        assert r.status_code == 200, r.text
        ev = r.json()
        assert ev["type"] == "document"
        assert ev["document"] is not None
        assert ev["document"]["filename"] == "evidence.txt"
        assert ev["document"]["mime"] == "text/plain"
        assert ev["document"]["size"] == len(content)
        assert "id" in ev["document"]

        # timeline should include the document event
        tl = requests.get(f"{API}/threats/{new_threat}/timeline", headers=hdr(analyst_token)).json()
        assert any(e["type"] == "document" for e in tl["events"])

        # download the doc
        doc_id = ev["document"]["id"]
        d = requests.get(f"{API}/documents/{doc_id}", headers=hdr(analyst_token, json_ct=False))
        assert d.status_code == 200
        assert d.content == content
        cd = d.headers.get("Content-Disposition", "")
        assert "evidence.txt" in cd

    def test_upload_oversize_returns_413(self, analyst_token, new_threat):
        # 5MB + 1 byte
        big = b"a" * (5 * 1024 * 1024 + 1)
        files = {"file": ("big.bin", io.BytesIO(big), "application/octet-stream")}
        r = requests.post(
            f"{API}/threats/{new_threat}/documents",
            files=files, data={"description": ""},
            headers={"Authorization": f"Bearer {analyst_token}"},
        )
        assert r.status_code == 413, f"expected 413 got {r.status_code}: {r.text[:200]}"

    def test_executive_forbidden_upload(self, executive_token, new_threat):
        files = {"file": ("nope.txt", io.BytesIO(b"nope"), "text/plain")}
        r = requests.post(
            f"{API}/threats/{new_threat}/documents",
            files=files, data={"description": ""},
            headers={"Authorization": f"Bearer {executive_token}"},
        )
        assert r.status_code == 403

    def test_upload_missing_threat_404(self, analyst_token):
        files = {"file": ("x.txt", io.BytesIO(b"x"), "text/plain")}
        r = requests.post(
            f"{API}/threats/{uuid.uuid4()}/documents",
            files=files, data={"description": ""},
            headers={"Authorization": f"Bearer {analyst_token}"},
        )
        assert r.status_code == 404

    def test_download_missing_doc_404(self, admin_token):
        r = requests.get(f"{API}/documents/{uuid.uuid4()}",
                         headers=hdr(admin_token, json_ct=False))
        assert r.status_code == 404


# ------------- Cascade delete -------------
class TestCascadeDelete:
    def test_delete_threat_removes_events_and_docs(self, analyst_token):
        # create fresh threat + note + doc, then delete threat
        payload = {
            "title": "TEST_ Cascade", "category": "Malware", "severity": "Low",
            "region": "Bandung", "platform": "Email", "description": "cascade",
            "latitude": -6.9, "longitude": 107.6, "reporter": "TEST",
        }
        c = requests.post(f"{API}/threats", json=payload, headers=hdr(analyst_token))
        tid = c.json()["id"]

        # add note
        requests.post(f"{API}/threats/{tid}/timeline",
                      json={"content": "cascade note"}, headers=hdr(analyst_token))
        # add doc
        files = {"file": ("c.txt", io.BytesIO(b"cascade"), "text/plain")}
        u = requests.post(f"{API}/threats/{tid}/documents",
                          files=files, data={"description": ""},
                          headers={"Authorization": f"Bearer {analyst_token}"})
        doc_id = u.json()["document"]["id"]

        # delete threat
        d = requests.delete(f"{API}/threats/{tid}", headers=hdr(analyst_token))
        assert d.status_code == 200

        # timeline should now 404 (threat gone)
        tl = requests.get(f"{API}/threats/{tid}/timeline", headers=hdr(analyst_token))
        assert tl.status_code == 404

        # doc should be gone
        g = requests.get(f"{API}/documents/{doc_id}",
                         headers=hdr(analyst_token, json_ct=False))
        assert g.status_code == 404
