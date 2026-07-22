"""
CEID Backend API Test Suite
Covers auth, threats CRUD, dashboard stats/alerts, filters, reference options, and RBAC.
"""
import os
import pytest
import requests
import uuid

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
if not BASE_URL:
    # fallback for internal testing
    with open("/app/frontend/.env") as f:
        for line in f:
            if line.startswith("REACT_APP_BACKEND_URL="):
                BASE_URL = line.split("=", 1)[1].strip().rstrip("/")
                break

API = f"{BASE_URL}/api"

ADMIN = {"email": "admin@ceid.id", "password": "Admin@2026"}
ANALYST = {"email": "analyst@ceid.id", "password": "Analyst@2026"}
EXECUTIVE = {"email": "executive@ceid.id", "password": "Executive@2026"}


# ---------- Fixtures ----------
@pytest.fixture(scope="session")
def admin_token():
    r = requests.post(f"{API}/auth/login", json=ADMIN)
    assert r.status_code == 200, f"Admin login failed: {r.status_code} {r.text}"
    return r.json()["token"]


@pytest.fixture(scope="session")
def analyst_token():
    r = requests.post(f"{API}/auth/login", json=ANALYST)
    assert r.status_code == 200, f"Analyst login failed: {r.status_code} {r.text}"
    return r.json()["token"]


@pytest.fixture(scope="session")
def executive_token():
    r = requests.post(f"{API}/auth/login", json=EXECUTIVE)
    assert r.status_code == 200, f"Executive login failed: {r.status_code} {r.text}"
    return r.json()["token"]


def auth_headers(token):
    return {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}


# ---------- Auth Tests ----------
class TestAuth:
    def test_login_success_admin(self):
        r = requests.post(f"{API}/auth/login", json=ADMIN)
        assert r.status_code == 200
        data = r.json()
        assert "token" in data and isinstance(data["token"], str) and len(data["token"]) > 20
        assert data["email"] == "admin@ceid.id"
        assert data["role"] == "super_admin"
        # httpOnly cookie must be set
        assert "access_token" in r.cookies, "access_token cookie missing"

    def test_login_success_analyst(self):
        r = requests.post(f"{API}/auth/login", json=ANALYST)
        assert r.status_code == 200
        assert r.json()["role"] == "analyst"

    def test_login_success_executive(self):
        r = requests.post(f"{API}/auth/login", json=EXECUTIVE)
        assert r.status_code == 200
        assert r.json()["role"] == "executive"

    def test_login_wrong_password(self):
        r = requests.post(f"{API}/auth/login", json={"email": "admin@ceid.id", "password": "wrong"})
        assert r.status_code == 401
        data = r.json()
        assert "detail" in data
        assert "salah" in data["detail"].lower() or "invalid" in data["detail"].lower()

    def test_login_nonexistent_user(self):
        r = requests.post(f"{API}/auth/login", json={"email": "nope@ceid.id", "password": "x"})
        assert r.status_code == 401

    def test_auth_me_with_bearer(self, admin_token):
        r = requests.get(f"{API}/auth/me", headers=auth_headers(admin_token))
        assert r.status_code == 200
        data = r.json()
        assert data["email"] == "admin@ceid.id"
        assert data["role"] == "super_admin"
        assert "password_hash" not in data
        assert "_id" not in data

    def test_auth_me_unauth(self):
        r = requests.get(f"{API}/auth/me")
        assert r.status_code == 401

    def test_auth_me_invalid_token(self):
        r = requests.get(f"{API}/auth/me", headers={"Authorization": "Bearer invalid.token.here"})
        assert r.status_code == 401


# ---------- Reference Tests ----------
class TestReference:
    def test_reference_options(self):
        r = requests.get(f"{API}/reference/options")
        assert r.status_code == 200
        data = r.json()
        for key in ("categories", "severities", "platforms", "statuses"):
            assert key in data
            assert isinstance(data[key], list)
            assert len(data[key]) > 0
        assert "Phishing" in data["categories"]
        assert "Critical" in data["severities"]


# ---------- Threats CRUD & Filter Tests ----------
class TestThreats:
    def test_list_threats_seeded(self, admin_token):
        r = requests.get(f"{API}/threats", headers=auth_headers(admin_token))
        assert r.status_code == 200
        docs = r.json()
        assert isinstance(docs, list)
        assert len(docs) >= 80, f"expected ~120 seeded threats, got {len(docs)}"
        sample = docs[0]
        required = {"id", "title", "category", "severity", "region", "platform",
                    "status", "latitude", "longitude", "created_at"}
        missing = required - set(sample.keys())
        assert not missing, f"missing fields: {missing}"
        # ensure _id excluded
        assert "_id" not in sample

    def test_list_requires_auth(self):
        r = requests.get(f"{API}/threats")
        assert r.status_code == 401

    def test_filter_by_category(self, admin_token):
        r = requests.get(f"{API}/threats?category=Phishing", headers=auth_headers(admin_token))
        assert r.status_code == 200
        docs = r.json()
        assert all(d["category"] == "Phishing" for d in docs)

    def test_filter_by_severity(self, admin_token):
        r = requests.get(f"{API}/threats?severity=Critical", headers=auth_headers(admin_token))
        assert r.status_code == 200
        docs = r.json()
        assert all(d["severity"] == "Critical" for d in docs)

    def test_create_threat_admin(self, admin_token):
        payload = {
            "title": "TEST_ Admin Created Threat",
            "category": "Phishing",
            "severity": "High",
            "region": "Jakarta",
            "platform": "WhatsApp",
            "description": "test",
            "latitude": -6.2088,
            "longitude": 106.8456,
            "reporter": "TEST",
        }
        r = requests.post(f"{API}/threats", json=payload, headers=auth_headers(admin_token))
        assert r.status_code == 200, r.text
        data = r.json()
        assert data["title"] == payload["title"]
        assert data["status"] == "new"
        assert "id" in data
        # cleanup
        requests.delete(f"{API}/threats/{data['id']}", headers=auth_headers(admin_token))

    def test_create_update_delete_flow(self, admin_token):
        # Create
        payload = {
            "title": "TEST_ Flow", "category": "Malware", "severity": "Medium",
            "region": "Bandung", "platform": "Email", "description": "flow test",
            "latitude": -6.9, "longitude": 107.6, "reporter": "TEST"
        }
        c = requests.post(f"{API}/threats", json=payload, headers=auth_headers(admin_token))
        assert c.status_code == 200
        tid = c.json()["id"]

        # Update
        u = requests.put(f"{API}/threats/{tid}", json={"status": "resolved", "severity": "Low"},
                         headers=auth_headers(admin_token))
        assert u.status_code == 200
        assert u.json()["status"] == "resolved"
        assert u.json()["severity"] == "Low"

        # Verify via GET list
        gl = requests.get(f"{API}/threats", headers=auth_headers(admin_token))
        found = [t for t in gl.json() if t["id"] == tid]
        assert len(found) == 1 and found[0]["status"] == "resolved"

        # Delete
        d = requests.delete(f"{API}/threats/{tid}", headers=auth_headers(admin_token))
        assert d.status_code == 200

        # Verify deletion
        gl2 = requests.get(f"{API}/threats", headers=auth_headers(admin_token))
        assert not any(t["id"] == tid for t in gl2.json())

    def test_update_nonexistent(self, admin_token):
        r = requests.put(f"{API}/threats/{uuid.uuid4()}", json={"status": "resolved"},
                         headers=auth_headers(admin_token))
        assert r.status_code == 404

    def test_delete_nonexistent(self, admin_token):
        r = requests.delete(f"{API}/threats/{uuid.uuid4()}", headers=auth_headers(admin_token))
        assert r.status_code == 404

    def test_analyst_can_create(self, analyst_token):
        payload = {
            "title": "TEST_ Analyst", "category": "Hoaks", "severity": "Low",
            "region": "Surabaya", "platform": "Facebook", "description": "x",
            "latitude": -7.25, "longitude": 112.75, "reporter": "TEST"
        }
        r = requests.post(f"{API}/threats", json=payload, headers=auth_headers(analyst_token))
        assert r.status_code == 200
        tid = r.json()["id"]
        requests.delete(f"{API}/threats/{tid}", headers=auth_headers(analyst_token))

    def test_executive_forbidden_create(self, executive_token):
        payload = {
            "title": "TEST_ Exec", "category": "Phishing", "severity": "Low",
            "region": "Jakarta", "platform": "Email", "description": "x",
            "latitude": -6.2, "longitude": 106.8, "reporter": "TEST"
        }
        r = requests.post(f"{API}/threats", json=payload, headers=auth_headers(executive_token))
        assert r.status_code == 403

    def test_executive_forbidden_update(self, executive_token, admin_token):
        # get any threat id
        gl = requests.get(f"{API}/threats", headers=auth_headers(admin_token))
        tid = gl.json()[0]["id"]
        r = requests.put(f"{API}/threats/{tid}", json={"status": "resolved"},
                         headers=auth_headers(executive_token))
        assert r.status_code == 403

    def test_executive_forbidden_delete(self, executive_token, admin_token):
        gl = requests.get(f"{API}/threats", headers=auth_headers(admin_token))
        tid = gl.json()[0]["id"]
        r = requests.delete(f"{API}/threats/{tid}", headers=auth_headers(executive_token))
        assert r.status_code == 403

    def test_executive_can_read(self, executive_token):
        r = requests.get(f"{API}/threats", headers=auth_headers(executive_token))
        assert r.status_code == 200


# ---------- Dashboard Tests ----------
class TestDashboard:
    def test_stats(self, admin_token):
        r = requests.get(f"{API}/dashboard/stats", headers=auth_headers(admin_token))
        assert r.status_code == 200
        data = r.json()
        for key in ("total_today", "active", "resolved", "critical", "total",
                    "categories", "regions", "platforms", "trend", "severity"):
            assert key in data, f"missing {key}"
        assert isinstance(data["categories"], list) and len(data["categories"]) > 0
        assert isinstance(data["trend"], list) and len(data["trend"]) == 14
        assert isinstance(data["severity"], list) and len(data["severity"]) == 4
        assert data["total"] >= 80

    def test_alerts(self, admin_token):
        r = requests.get(f"{API}/dashboard/alerts", headers=auth_headers(admin_token))
        assert r.status_code == 200
        data = r.json()
        assert "alerts" in data and "count" in data
        assert isinstance(data["alerts"], list)

    def test_stats_requires_auth(self):
        r = requests.get(f"{API}/dashboard/stats")
        assert r.status_code == 401


# ---------- Cookie flow ----------
class TestCookieAuth:
    def test_cookie_based_login_and_me(self):
        s = requests.Session()
        r = s.post(f"{API}/auth/login", json=ADMIN)
        assert r.status_code == 200
        assert "access_token" in s.cookies
        # use only cookie, no bearer
        r2 = s.get(f"{API}/auth/me")
        assert r2.status_code == 200
        assert r2.json()["email"] == "admin@ceid.id"

    def test_logout_clears(self):
        s = requests.Session()
        s.post(f"{API}/auth/login", json=ADMIN)
        r = s.post(f"{API}/auth/logout")
        assert r.status_code == 200
