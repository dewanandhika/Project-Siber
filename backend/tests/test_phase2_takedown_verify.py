"""
Phase 2 iter 8 — Takedown URL Auto-Verify tests.

Covers:
- POST /api/takedowns/{id}/verify (single, per-row)
- POST /api/takedowns/verify-batch (batch)
- probe_url unit-ish tests via API side effects
- Auto-flip logic: pending statuses → taken_down when URL down
- Non-pending statuses NOT flipped
- RBAC: executive → 403
- last_verify_* persistence via GET
- Auto-note prepended to notes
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

DEAD_URL = "https://this-domain-does-not-exist-xxx-9999.invalid/"
UP_URL = "https://example.com"


def H(token):
    return {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}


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


def _mk_takedown(token, status="submitted", url=DEAD_URL, notes=""):
    payload = {
        "reporter": "TEST_verify@example.com",
        "platform": "Website",
        "category": "Judi Online",
        "content_url": url,
        "description": "TEST_verify",
        "status": status,
        "notes": notes,
    }
    r = requests.post(f"{API}/takedowns", headers=H(token), json=payload)
    assert r.status_code == 200, r.text
    return r.json()


def _delete(token, tk_id):
    requests.delete(f"{API}/takedowns/{tk_id}", headers=H(token))


# ---------- Single verify: dead URL ----------
class TestVerifyDeadURL:
    def test_verify_dead_url_auto_flips(self, analyst_token):
        tk = _mk_takedown(analyst_token, status="submitted", url=DEAD_URL, notes="original note")
        try:
            r = requests.post(f"{API}/takedowns/{tk['id']}/verify", headers=H(analyst_token))
            assert r.status_code == 200, r.text
            data = r.json()

            # response shape
            assert data["auto_taken_down"] is True
            assert data["takedown"]["status"] == "taken_down"
            assert data["takedown"]["completed_at"] is not None
            # probe fields
            assert data["probe"]["is_down"] is True
            assert data["probe"]["http_code"] is None
            assert "Connection error" in data["probe"]["reason"] or "DNS" in data["probe"]["reason"]

            # auto-note prepended
            notes = data["takedown"]["notes"]
            assert notes.startswith("[AUTO-VERIFY ")
            assert "Berhasil Ditakedown otomatis" in notes
            assert "original note" in notes

            # last_verify_* fields persisted
            tkid = tk["id"]
            g = requests.get(f"{API}/takedowns/{tkid}", headers=H(analyst_token))
            assert g.status_code == 200
            doc = g.json()
            assert doc["last_verify_is_down"] is True
            assert doc["last_verified_by"] == "analyst@ceid.id"
            assert doc["last_verified_at"] is not None
            assert doc["last_verify_method"] in ("network", "timeout")
            assert doc["last_verify_reason"]
        finally:
            _delete(analyst_token, tk["id"])


# ---------- Single verify: up URL ----------
class TestVerifyUpURL:
    def test_verify_up_url_no_flip(self, analyst_token):
        tk = _mk_takedown(analyst_token, status="submitted", url=UP_URL)
        try:
            r = requests.post(f"{API}/takedowns/{tk['id']}/verify", headers=H(analyst_token))
            assert r.status_code == 200, r.text
            data = r.json()

            # only assert flip=False; probe may report is_down false with 200
            # (network egress may sometimes fail; skip if example.com unreachable)
            if data["probe"].get("http_code") is None:
                pytest.skip(f"example.com unreachable from test env: {data['probe']['reason']}")

            assert data["auto_taken_down"] is False
            assert data["takedown"]["status"] == "submitted"
            assert data["probe"]["is_down"] is False
            assert data["probe"]["http_code"] == 200
            assert data["probe"]["method"] in ("HEAD", "GET")

            # last_verify_* still updated
            g = requests.get(f"{API}/takedowns/{tk['id']}", headers=H(analyst_token))
            doc = g.json()
            assert doc["last_verify_is_down"] is False
            assert doc["last_verify_code"] == 200
        finally:
            _delete(analyst_token, tk["id"])


# ---------- Single verify: non-pending statuses should NOT flip ----------
class TestVerifyNoFlipNonPending:
    @pytest.mark.parametrize("status", ["taken_down", "rejected", "draft"])
    def test_non_pending_not_flipped_even_with_dead_url(self, analyst_token, status):
        tk = _mk_takedown(analyst_token, status=status, url=DEAD_URL)
        try:
            r = requests.post(f"{API}/takedowns/{tk['id']}/verify", headers=H(analyst_token))
            assert r.status_code == 200, r.text
            data = r.json()
            # Status must remain
            assert data["takedown"]["status"] == status, f"status changed for {status}"
            assert data["auto_taken_down"] is False
            # But last_verify_* should still be updated (probe still ran)
            assert data["takedown"]["last_verify_is_down"] is True
            assert data["takedown"]["last_verified_at"] is not None
        finally:
            _delete(analyst_token, tk["id"])


# ---------- Errors + RBAC ----------
class TestVerifySingleErrors:
    def test_verify_unknown_id_404(self, analyst_token):
        r = requests.post(f"{API}/takedowns/does-not-exist-xyz/verify", headers=H(analyst_token))
        assert r.status_code == 404

    def test_verify_as_executive_403(self, executive_token, analyst_token):
        tk = _mk_takedown(analyst_token, status="submitted", url=UP_URL)
        try:
            r = requests.post(f"{API}/takedowns/{tk['id']}/verify", headers=H(executive_token))
            assert r.status_code == 403
        finally:
            _delete(analyst_token, tk["id"])

    def test_verify_unauthenticated_401(self, analyst_token):
        tk = _mk_takedown(analyst_token, status="submitted", url=UP_URL)
        try:
            r = requests.post(f"{API}/takedowns/{tk['id']}/verify")
            assert r.status_code == 401
        finally:
            _delete(analyst_token, tk["id"])


# ---------- Batch verify ----------
class TestVerifyBatch:
    def test_batch_executive_403(self, executive_token):
        r = requests.post(f"{API}/takedowns/verify-batch", headers=H(executive_token))
        assert r.status_code == 403

    def test_batch_flips_only_pending(self, analyst_token):
        # Create 2 pending w/ dead URL + 1 draft w/ dead URL + 1 taken_down w/ dead URL
        pend1 = _mk_takedown(analyst_token, status="submitted", url=DEAD_URL)
        pend2 = _mk_takedown(analyst_token, status="in_progress", url=DEAD_URL)
        draft = _mk_takedown(analyst_token, status="draft", url=DEAD_URL)
        done = _mk_takedown(analyst_token, status="taken_down", url=DEAD_URL)
        ids_pending = {pend1["id"], pend2["id"]}
        ids_skipped = {draft["id"], done["id"]}
        try:
            r = requests.post(f"{API}/takedowns/verify-batch?limit=100",
                              headers=H(analyst_token))
            assert r.status_code == 200, r.text
            data = r.json()
            assert set(data.keys()) >= {"checked", "auto_taken_down", "still_online", "results"}
            assert isinstance(data["results"], list)
            checked_ids = {r_["id"] for r_ in data["results"]}
            # our two pending are inside
            assert ids_pending.issubset(checked_ids)
            # skipped (draft/taken_down) are NOT in results
            assert ids_skipped.isdisjoint(checked_ids)

            # per-item shape
            for row in data["results"]:
                for k in ("id", "report_number", "url", "http_code", "reason",
                          "is_down", "new_status", "auto_taken_down"):
                    assert k in row

            # Our two pending items should be auto-flipped
            flipped = [r_ for r_ in data["results"]
                       if r_["id"] in ids_pending]
            assert all(r_["auto_taken_down"] is True for r_ in flipped)
            assert all(r_["new_status"] == "taken_down" for r_ in flipped)

            # Verify in DB via GET
            for tid in ids_pending:
                g = requests.get(f"{API}/takedowns/{tid}", headers=H(analyst_token))
                assert g.json()["status"] == "taken_down"
            # Skipped still original status
            g = requests.get(f"{API}/takedowns/{draft['id']}", headers=H(analyst_token))
            assert g.json()["status"] == "draft"
            g = requests.get(f"{API}/takedowns/{done['id']}", headers=H(analyst_token))
            assert g.json()["status"] == "taken_down"
        finally:
            for i in [pend1["id"], pend2["id"], draft["id"], done["id"]]:
                _delete(analyst_token, i)

    def test_batch_limit_clamping(self, analyst_token):
        # limit=0 clamps to 1; limit=999 clamps to 100. Only validate no error + shape.
        r1 = requests.post(f"{API}/takedowns/verify-batch?limit=0", headers=H(analyst_token))
        assert r1.status_code == 200
        d1 = r1.json()
        assert d1["checked"] <= 1

        r2 = requests.post(f"{API}/takedowns/verify-batch?limit=999", headers=H(analyst_token))
        assert r2.status_code == 200
        d2 = r2.json()
        assert d2["checked"] <= 100

    def test_batch_zero_pending_shape(self, admin_token, analyst_token):
        # move all pending to draft to have 0 pending
        r = requests.get(f"{API}/takedowns?status=submitted", headers=H(admin_token))
        moved = []
        for d in r.json():
            up = requests.put(f"{API}/takedowns/{d['id']}",
                              headers=H(admin_token), json={"status": "draft"})
            if up.status_code == 200:
                moved.append(d["id"])
        r = requests.get(f"{API}/takedowns?status=in_progress", headers=H(admin_token))
        for d in r.json():
            up = requests.put(f"{API}/takedowns/{d['id']}",
                              headers=H(admin_token), json={"status": "draft"})
            if up.status_code == 200:
                moved.append(d["id"])
        r = requests.get(f"{API}/takedowns?status=needs_retry", headers=H(admin_token))
        for d in r.json():
            up = requests.put(f"{API}/takedowns/{d['id']}",
                              headers=H(admin_token), json={"status": "draft"})
            if up.status_code == 200:
                moved.append(d["id"])
        try:
            b = requests.post(f"{API}/takedowns/verify-batch", headers=H(analyst_token))
            assert b.status_code == 200
            data = b.json()
            assert data == {"checked": 0, "auto_taken_down": 0, "still_online": 0, "results": []}
        finally:
            # restore statuses
            for tid in moved:
                requests.put(f"{API}/takedowns/{tid}",
                             headers=H(admin_token), json={"status": "submitted"})


# ---------- Post-verify: list filter by taken_down includes flipped ----------
class TestVerifyListIntegration:
    def test_flipped_appears_in_status_filter(self, analyst_token):
        tk = _mk_takedown(analyst_token, status="submitted", url=DEAD_URL)
        try:
            r = requests.post(f"{API}/takedowns/{tk['id']}/verify", headers=H(analyst_token))
            assert r.status_code == 200
            assert r.json()["takedown"]["status"] == "taken_down"

            lst = requests.get(f"{API}/takedowns?status=taken_down",
                               headers=H(analyst_token))
            assert lst.status_code == 200
            ids = {d["id"] for d in lst.json()}
            assert tk["id"] in ids
        finally:
            _delete(analyst_token, tk["id"])
