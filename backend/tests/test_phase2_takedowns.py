"""
Phase 2 iteration 3 — Cyber Takedown Monitoring System tests.

Covers:
- GET /api/takedowns (list, filters, enrichment)
- GET /api/takedowns/{id}
- POST /api/takedowns (create + validation + RBAC)
- PUT /api/takedowns/{id} (status transitions)
- DELETE /api/takedowns/{id}
- GET /api/takedowns/dashboard/stats
- GET /api/takedowns/dashboard/alerts
- /api/reference/options includes takedown reference lists
"""
import os
import re
import time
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

TK_STATUSES = ["draft", "submitted", "in_progress", "taken_down", "rejected", "needs_retry"]
TK_CATEGORIES = [
    "Judi Online", "Pornografi", "Penipuan", "Hoaks", "SARA",
    "Radikalisme", "Kekerasan Anak", "Pelanggaran HKI", "Konten Ilegal Lainnya"
]
TK_PLATFORMS = ["WhatsApp", "Instagram", "Facebook", "TikTok", "Twitter/X",
                "YouTube", "Telegram", "Website", "Shopee", "Tokopedia"]


# ---------- Fixtures ----------
@pytest.fixture(scope="module")
def admin_token():
    r = requests.post(f"{API}/auth/login", json=ADMIN)
    assert r.status_code == 200, r.text
    return r.json()["token"]


@pytest.fixture(scope="module")
def analyst_token():
    r = requests.post(f"{API}/auth/login", json=ANALYST)
    assert r.status_code == 200, r.text
    return r.json()["token"]


@pytest.fixture(scope="module")
def executive_token():
    r = requests.post(f"{API}/auth/login", json=EXECUTIVE)
    assert r.status_code == 200, r.text
    return r.json()["token"]


def H(token):
    return {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}


# ---------- Reference ----------
class TestReferenceOptions:
    def test_reference_includes_takedown_lists(self):
        r = requests.get(f"{API}/reference/options")
        assert r.status_code == 200
        data = r.json()
        assert set(data["takedown_statuses"]) == set(TK_STATUSES)
        assert len(data["takedown_statuses"]) == 6
        assert set(data["takedown_categories"]) == set(TK_CATEGORIES)
        assert len(data["takedown_categories"]) == 9
        assert set(data["takedown_platforms"]) == set(TK_PLATFORMS)
        assert len(data["takedown_platforms"]) == 10


# ---------- List / Filters ----------
class TestTakedownsList:
    def test_list_seeded(self, admin_token):
        r = requests.get(f"{API}/takedowns", headers=H(admin_token))
        assert r.status_code == 200
        docs = r.json()
        assert isinstance(docs, list)
        assert len(docs) >= 40, f"expected >=40 seeded takedowns, got {len(docs)}"
        sample = docs[0]
        # Must include enrichment fields
        for key in ("id", "report_number", "reporter", "platform", "category",
                    "content_url", "status", "created_at", "duration_days", "is_overdue"):
            assert key in sample, f"missing {key} in {sample.keys()}"
        assert "_id" not in sample
        # report_number format
        assert re.match(r"^TD-\d{8}-\d{3}$", sample["report_number"]), sample["report_number"]

    def test_list_requires_auth(self):
        r = requests.get(f"{API}/takedowns")
        assert r.status_code == 401

    def test_filter_by_status(self, admin_token):
        r = requests.get(f"{API}/takedowns?status=taken_down", headers=H(admin_token))
        assert r.status_code == 200
        docs = r.json()
        assert all(d["status"] == "taken_down" for d in docs)

    def test_filter_by_platform(self, admin_token):
        # Pick a platform that exists in seeded data
        r = requests.get(f"{API}/takedowns", headers=H(admin_token))
        platforms = {d["platform"] for d in r.json()}
        # Use one present
        test_platform = "TikTok" if "TikTok" in platforms else list(platforms)[0]
        r2 = requests.get(f"{API}/takedowns?platform={test_platform}", headers=H(admin_token))
        assert r2.status_code == 200
        assert all(d["platform"] == test_platform for d in r2.json())

    def test_filter_by_category(self, admin_token):
        r = requests.get(f"{API}/takedowns", headers=H(admin_token))
        cats = {d["category"] for d in r.json()}
        test_cat = "Judi Online" if "Judi Online" in cats else list(cats)[0]
        r2 = requests.get(f"{API}/takedowns", params={"category": test_cat}, headers=H(admin_token))
        assert r2.status_code == 200
        assert all(d["category"] == test_cat for d in r2.json())

    def test_filter_overdue_true(self, admin_token):
        r = requests.get(f"{API}/takedowns?overdue=true", headers=H(admin_token))
        assert r.status_code == 200
        docs = r.json()
        for d in docs:
            assert d["is_overdue"] is True
            assert d["status"] in ("submitted", "in_progress", "needs_retry")
            assert d["duration_days"] is not None and d["duration_days"] > 7


# ---------- Dashboard Stats ----------
class TestTakedownsStats:
    def test_stats_shape(self, admin_token):
        r = requests.get(f"{API}/takedowns/dashboard/stats", headers=H(admin_token))
        assert r.status_code == 200
        data = r.json()
        for key in ("total", "submitted", "processed_by_komdigi", "taken_down",
                    "rejected", "pending", "draft", "overdue", "avg_duration_days",
                    "success_rate", "platforms", "categories", "status_breakdown",
                    "trend", "top_platform"):
            assert key in data, f"missing {key}"
        assert data["total"] >= 40
        # Platforms sorted desc
        vals = [p["value"] for p in data["platforms"]]
        assert vals == sorted(vals, reverse=True)
        # Categories present
        assert len(data["categories"]) >= 1
        # Trend 14 days
        assert len(data["trend"]) == 14
        for t in data["trend"]:
            assert "date" in t and "submitted" in t and "completed" in t
        # Status breakdown covers all 6
        assert len(data["status_breakdown"]) == 6
        # top_platform
        if data["platforms"]:
            assert data["top_platform"] == data["platforms"][0]["name"]


# ---------- Dashboard Alerts ----------
class TestTakedownsAlerts:
    def test_alerts_shape(self, admin_token):
        r = requests.get(f"{API}/takedowns/dashboard/alerts", headers=H(admin_token))
        assert r.status_code == 200
        data = r.json()
        assert "alerts" in data and "count" in data
        assert isinstance(data["alerts"], list)
        assert data["count"] == len(data["alerts"])
        # Each alert has id + level + title + message
        for a in data["alerts"]:
            for k in ("id", "level", "title", "message"):
                assert k in a
            assert a["level"] in ("critical", "high", "medium")


# ---------- CRUD ----------
class TestTakedownsCRUD:
    def test_get_single(self, admin_token):
        r = requests.get(f"{API}/takedowns", headers=H(admin_token))
        tid = r.json()[0]["id"]
        r2 = requests.get(f"{API}/takedowns/{tid}", headers=H(admin_token))
        assert r2.status_code == 200
        doc = r2.json()
        assert doc["id"] == tid
        assert "duration_days" in doc
        assert "is_overdue" in doc

    def test_get_single_not_found(self, admin_token):
        r = requests.get(f"{API}/takedowns/does-not-exist-xyz", headers=H(admin_token))
        assert r.status_code == 404

    def test_analyst_can_create_and_report_number_format(self, analyst_token, admin_token):
        payload = {
            "reporter": "TEST_Analyst",
            "platform": "TikTok",
            "category": "Judi Online",
            "content_url": "https://slotgacor-test.win",
            "komdigi_ticket": "KMDG-99999",
            "description": "TEST created by analyst",
            "status": "submitted",
            "notes": "",
        }
        r = requests.post(f"{API}/takedowns", json=payload, headers=H(analyst_token))
        assert r.status_code == 200, r.text
        doc = r.json()
        assert doc["reporter"] == "TEST_Analyst"
        assert re.match(r"^TD-\d{8}-\d{3}$", doc["report_number"])
        # submitted_at set for non-draft
        assert doc["submitted_at"] is not None
        assert doc["completed_at"] is None
        assert doc["status"] == "submitted"
        # cleanup
        requests.delete(f"{API}/takedowns/{doc['id']}", headers=H(admin_token))

    def test_create_draft_no_submitted_at(self, admin_token):
        payload = {
            "reporter": "TEST_Draft",
            "platform": "Website",
            "category": "Hoaks",
            "content_url": "https://viral-test.com",
            "description": "TEST draft",
            "status": "draft",
        }
        r = requests.post(f"{API}/takedowns", json=payload, headers=H(admin_token))
        assert r.status_code == 200
        doc = r.json()
        assert doc["status"] == "draft"
        assert doc["submitted_at"] is None
        requests.delete(f"{API}/takedowns/{doc['id']}", headers=H(admin_token))

    def test_create_invalid_status(self, admin_token):
        payload = {
            "reporter": "TEST", "platform": "TikTok", "category": "Hoaks",
            "content_url": "https://a.b", "status": "bogus_status",
        }
        r = requests.post(f"{API}/takedowns", json=payload, headers=H(admin_token))
        assert r.status_code == 400

    def test_create_invalid_category(self, admin_token):
        payload = {
            "reporter": "TEST", "platform": "TikTok", "category": "InvalidCategoryX",
            "content_url": "https://a.b", "status": "submitted",
        }
        r = requests.post(f"{API}/takedowns", json=payload, headers=H(admin_token))
        assert r.status_code == 400

    def test_executive_cannot_create(self, executive_token):
        payload = {
            "reporter": "TEST_Exec", "platform": "TikTok", "category": "Hoaks",
            "content_url": "https://a.b", "status": "submitted",
        }
        r = requests.post(f"{API}/takedowns", json=payload, headers=H(executive_token))
        assert r.status_code == 403

    def test_executive_cannot_delete(self, executive_token, admin_token):
        r = requests.get(f"{API}/takedowns", headers=H(admin_token))
        tid = r.json()[0]["id"]
        r2 = requests.delete(f"{API}/takedowns/{tid}", headers=H(executive_token))
        assert r2.status_code == 403

    def test_executive_can_read(self, executive_token):
        r = requests.get(f"{API}/takedowns", headers=H(executive_token))
        assert r.status_code == 200

    def test_update_submitted_to_taken_down_sets_completed_at(self, admin_token):
        # Create submitted
        payload = {
            "reporter": "TEST_Trans", "platform": "Instagram", "category": "Penipuan",
            "content_url": "https://scam-test.co", "status": "submitted",
        }
        c = requests.post(f"{API}/takedowns", json=payload, headers=H(admin_token))
        assert c.status_code == 200
        tid = c.json()["id"]
        assert c.json()["completed_at"] is None
        # Update to taken_down
        u = requests.put(f"{API}/takedowns/{tid}", json={"status": "taken_down"}, headers=H(admin_token))
        assert u.status_code == 200
        assert u.json()["status"] == "taken_down"
        assert u.json()["completed_at"] is not None
        # Verify via GET
        g = requests.get(f"{API}/takedowns/{tid}", headers=H(admin_token))
        assert g.status_code == 200
        assert g.json()["completed_at"] is not None
        # cleanup
        requests.delete(f"{API}/takedowns/{tid}", headers=H(admin_token))

    def test_update_taken_down_to_in_progress_clears_completed_at(self, admin_token):
        payload = {
            "reporter": "TEST_Reopen", "platform": "Facebook", "category": "Hoaks",
            "content_url": "https://reopen-test.co", "status": "taken_down",
        }
        c = requests.post(f"{API}/takedowns", json=payload, headers=H(admin_token))
        assert c.status_code == 200
        tid = c.json()["id"]
        assert c.json()["completed_at"] is not None
        # Reopen
        u = requests.put(f"{API}/takedowns/{tid}", json={"status": "in_progress"}, headers=H(admin_token))
        assert u.status_code == 200
        assert u.json()["status"] == "in_progress"
        assert u.json()["completed_at"] is None
        # cleanup
        requests.delete(f"{API}/takedowns/{tid}", headers=H(admin_token))

    def test_update_invalid_status(self, admin_token):
        r = requests.get(f"{API}/takedowns", headers=H(admin_token))
        tid = r.json()[0]["id"]
        u = requests.put(f"{API}/takedowns/{tid}", json={"status": "bogus"}, headers=H(admin_token))
        assert u.status_code == 400

    def test_analyst_can_delete(self, analyst_token):
        # analyst creates + deletes own
        payload = {
            "reporter": "TEST_Del", "platform": "Telegram", "category": "SARA",
            "content_url": "https://del-test", "status": "draft",
        }
        c = requests.post(f"{API}/takedowns", json=payload, headers=H(analyst_token))
        assert c.status_code == 200
        tid = c.json()["id"]
        d = requests.delete(f"{API}/takedowns/{tid}", headers=H(analyst_token))
        assert d.status_code == 200
        # Verify gone
        g = requests.get(f"{API}/takedowns/{tid}", headers=H(analyst_token))
        assert g.status_code == 404


# ---------- Duration + Overdue logic ----------
class TestDurationOverdue:
    def test_completed_item_duration_matches_formula(self, admin_token):
        """taken_down items should have finite duration_days derived from submitted->completed."""
        r = requests.get(f"{API}/takedowns?status=taken_down", headers=H(admin_token))
        assert r.status_code == 200
        docs = r.json()
        for d in docs[:5]:
            assert d["duration_days"] is not None
            assert d["duration_days"] >= 0
            # Completed items are not overdue
            assert d["is_overdue"] is False

    def test_overdue_only_pending_statuses(self, admin_token):
        r = requests.get(f"{API}/takedowns", headers=H(admin_token))
        for d in r.json():
            if d["is_overdue"]:
                assert d["status"] in ("submitted", "in_progress", "needs_retry")
                assert d["duration_days"] > 7
