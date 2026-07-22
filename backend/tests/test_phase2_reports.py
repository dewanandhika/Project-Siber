"""Phase 2 iter 2: Executive PDF Report tests."""
import os
import pytest
import requests
from datetime import datetime, timezone, timedelta

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
# fallback for local: pull frontend env if not set in shell
if not BASE_URL:
    with open("/app/frontend/.env") as f:
        for line in f:
            if line.startswith("REACT_APP_BACKEND_URL="):
                BASE_URL = line.split("=", 1)[1].strip().rstrip("/")
                break

ADMIN = ("admin@ceid.id", "Admin@2026")
ANALYST = ("analyst@ceid.id", "Analyst@2026")
EXECUTIVE = ("executive@ceid.id", "Executive@2026")


def _login(email, password):
    r = requests.post(f"{BASE_URL}/api/auth/login",
                      json={"email": email, "password": password}, timeout=15)
    assert r.status_code == 200, f"Login failed for {email}: {r.status_code} {r.text}"
    return r.json()["token"]


@pytest.fixture(scope="module")
def admin_token():
    return _login(*ADMIN)


@pytest.fixture(scope="module")
def analyst_token():
    return _login(*ANALYST)


@pytest.fixture(scope="module")
def exec_token():
    return _login(*EXECUTIVE)


def _headers(token):
    return {"Authorization": f"Bearer {token}"}


# --- Preview endpoint ---
class TestReportPreview:
    def test_preview_default_no_params(self, exec_token):
        r = requests.get(f"{BASE_URL}/api/reports/executive/preview",
                         headers=_headers(exec_token), timeout=30)
        assert r.status_code == 200
        data = r.json()
        # period keys present with ISO
        assert "period" in data and "start" in data["period"] and "end" in data["period"]
        start = datetime.fromisoformat(data["period"]["start"].replace("Z", "+00:00"))
        end = datetime.fromisoformat(data["period"]["end"].replace("Z", "+00:00"))
        delta_days = (end.date() - start.date()).days
        # default is last 7 days (6 days diff since inclusive)
        assert delta_days == 6, f"Default range should be 7 days (6-day diff), got {delta_days}"
        # end.date() ~ today
        today = datetime.now(timezone.utc).date()
        assert end.date() == today
        # stats structure
        stats = data["stats"]
        for key in ["total", "active", "resolved", "critical", "categories",
                    "regions", "platforms", "trend", "severity"]:
            assert key in stats, f"missing stats.{key}"
        assert isinstance(stats["total"], int)
        assert isinstance(stats["categories"], list)
        assert isinstance(stats["trend"], list)
        assert "top_incidents" in data
        assert "alerts" in data
        assert isinstance(data["top_incidents"], list)
        assert isinstance(data["alerts"], list)

    def test_preview_with_valid_date_range(self, exec_token):
        r = requests.get(
            f"{BASE_URL}/api/reports/executive/preview",
            params={"start_date": "2026-07-01", "end_date": "2026-07-15"},
            headers=_headers(exec_token), timeout=30,
        )
        assert r.status_code == 200
        data = r.json()
        start = datetime.fromisoformat(data["period"]["start"].replace("Z", "+00:00"))
        end = datetime.fromisoformat(data["period"]["end"].replace("Z", "+00:00"))
        assert start.date().isoformat() == "2026-07-01"
        assert end.date().isoformat() == "2026-07-15"

    def test_preview_invalid_start_date_returns_400(self, exec_token):
        r = requests.get(
            f"{BASE_URL}/api/reports/executive/preview",
            params={"start_date": "not-a-date", "end_date": "2026-07-15"},
            headers=_headers(exec_token), timeout=30,
        )
        assert r.status_code == 400, f"expected 400, got {r.status_code}: {r.text}"

    def test_preview_invalid_end_date_returns_400(self, exec_token):
        r = requests.get(
            f"{BASE_URL}/api/reports/executive/preview",
            params={"start_date": "2026-07-01", "end_date": "not-a-date"},
            headers=_headers(exec_token), timeout=30,
        )
        assert r.status_code == 400

    def test_preview_start_after_end_returns_400(self, exec_token):
        r = requests.get(
            f"{BASE_URL}/api/reports/executive/preview",
            params={"start_date": "2026-08-15", "end_date": "2026-07-01"},
            headers=_headers(exec_token), timeout=30,
        )
        assert r.status_code == 400

    def test_preview_unauthenticated_returns_401(self):
        r = requests.get(f"{BASE_URL}/api/reports/executive/preview", timeout=30)
        assert r.status_code == 401

    def test_preview_top_incidents_only_critical_or_high_max_6(self, exec_token):
        # use wide range covering seeded data (30 days)
        end = datetime.now(timezone.utc).date()
        start = end - timedelta(days=30)
        r = requests.get(
            f"{BASE_URL}/api/reports/executive/preview",
            params={"start_date": start.isoformat(), "end_date": end.isoformat()},
            headers=_headers(exec_token), timeout=30,
        )
        assert r.status_code == 200
        data = r.json()
        top = data["top_incidents"]
        assert len(top) <= 6, f"top_incidents should be <=6, got {len(top)}"
        for inc in top:
            assert inc["severity"] in ("Critical", "High"), \
                f"non Critical/High in top_incidents: {inc['severity']}"
        # Critical must come before High
        severities = [i["severity"] for i in top]
        seen_high = False
        for s in severities:
            if s == "High":
                seen_high = True
            elif s == "Critical" and seen_high:
                pytest.fail(f"Critical appears after High in sort order: {severities}")


# --- PDF endpoint ---
class TestReportPDF:
    def test_pdf_default_returns_valid_pdf(self, exec_token):
        r = requests.get(f"{BASE_URL}/api/reports/executive",
                         headers=_headers(exec_token), timeout=90)
        assert r.status_code == 200
        assert r.headers.get("content-type", "").startswith("application/pdf"), \
            f"unexpected content-type: {r.headers.get('content-type')}"
        # signature check
        assert r.content[:5] == b"%PDF-", "Content is not a valid PDF (missing %PDF- signature)"
        # Content-Disposition
        cd = r.headers.get("content-disposition", "")
        assert "attachment" in cd.lower()
        assert "CEID-Executive-Report" in cd, f"filename missing CEID-Executive-Report: {cd}"
        # size sanity
        size = len(r.content)
        assert size > 10_000, f"PDF too small: {size} bytes"
        assert size < 500_000, f"PDF too large: {size} bytes"

    def test_pdf_filename_pattern_matches_date_range(self, exec_token):
        r = requests.get(
            f"{BASE_URL}/api/reports/executive",
            params={"start_date": "2026-07-01", "end_date": "2026-07-15"},
            headers=_headers(exec_token), timeout=90,
        )
        assert r.status_code == 200
        cd = r.headers.get("content-disposition", "")
        assert "CEID-Executive-Report-20260701-20260715.pdf" in cd, \
            f"filename pattern mismatch: {cd}"

    def test_pdf_works_for_super_admin(self, admin_token):
        r = requests.get(f"{BASE_URL}/api/reports/executive",
                         headers=_headers(admin_token), timeout=90)
        assert r.status_code == 200
        assert r.content[:5] == b"%PDF-"

    def test_pdf_works_for_analyst(self, analyst_token):
        r = requests.get(f"{BASE_URL}/api/reports/executive",
                         headers=_headers(analyst_token), timeout=90)
        assert r.status_code == 200
        assert r.content[:5] == b"%PDF-"

    def test_pdf_works_for_executive(self, exec_token):
        r = requests.get(f"{BASE_URL}/api/reports/executive",
                         headers=_headers(exec_token), timeout=90)
        assert r.status_code == 200
        assert r.content[:5] == b"%PDF-"

    def test_pdf_unauthenticated_returns_401(self):
        r = requests.get(f"{BASE_URL}/api/reports/executive", timeout=30)
        assert r.status_code == 401

    def test_pdf_invalid_start_date_returns_400(self, exec_token):
        r = requests.get(
            f"{BASE_URL}/api/reports/executive",
            params={"start_date": "bad", "end_date": "2026-07-15"},
            headers=_headers(exec_token), timeout=30,
        )
        assert r.status_code == 400

    def test_pdf_start_after_end_returns_400(self, exec_token):
        r = requests.get(
            f"{BASE_URL}/api/reports/executive",
            params={"start_date": "2026-09-01", "end_date": "2026-07-01"},
            headers=_headers(exec_token), timeout=30,
        )
        assert r.status_code == 400
