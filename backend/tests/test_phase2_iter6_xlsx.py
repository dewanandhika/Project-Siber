"""
Phase 2 iter 6 — Takedown XLSX (Excel) Import & Template tests.

Covers:
- GET /api/takedowns/template-xlsx returns valid XLSX with headers, samples, styles
- POST /api/takedowns/import accepts .xlsx and reports file_type='xlsx'
- Dry run + real import for XLSX
- Mixed valid/invalid rows in XLSX
- Missing headers, empty middle rows, coerced int/float/bool values
- Non-xlsx binary rejected + wrong extension rejected
- 10MB limit (both CSV and XLSX)
- RBAC (executive 403, analyst/admin allowed)
- CSV regression (file_type='csv')
"""
import io
import os
import csv
import pytest
import requests
from datetime import datetime, timezone
from openpyxl import Workbook, load_workbook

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

CSV_HEADERS = ["reporter", "platform", "category", "content_url",
               "komdigi_ticket", "status", "description", "notes"]

XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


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
    return {"Authorization": f"Bearer {token}"}


def _build_xlsx(rows, headers=None, sheet_name="Takedowns"):
    """Build XLSX bytes with headers + data rows."""
    hdrs = headers if headers is not None else CSV_HEADERS
    wb = Workbook()
    ws = wb.active
    ws.title = sheet_name
    ws.append(hdrs)
    for r in rows:
        ws.append(r)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _build_csv(rows, headers=None):
    hdrs = headers or CSV_HEADERS
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(hdrs)
    for r in rows:
        w.writerow(r)
    return buf.getvalue()


def _cleanup(admin_token, reporter_prefix):
    r = requests.get(f"{API}/takedowns", headers=H(admin_token))
    if r.status_code != 200:
        return
    for t in r.json():
        if t.get("reporter", "").startswith(reporter_prefix):
            requests.delete(f"{API}/takedowns/{t['id']}", headers=H(admin_token))


# ---------- XLSX Template ----------
class TestXlsxTemplate:
    def test_template_xlsx_endpoint_returns_xlsx(self, admin_token):
        r = requests.get(f"{API}/takedowns/template-xlsx", headers=H(admin_token))
        assert r.status_code == 200
        ctype = r.headers.get("content-type", "")
        assert XLSX_MIME in ctype, f"content-type={ctype}"
        cd = r.headers.get("content-disposition", "")
        assert "attachment" in cd.lower()
        assert "ceid-takedowns-template.xlsx" in cd
        # ZIP signature (xlsx = zip archive)
        assert r.content[:4] == b"PK\x03\x04", f"first bytes: {r.content[:8]!r}"

    def test_template_xlsx_opens_with_openpyxl(self, admin_token):
        r = requests.get(f"{API}/takedowns/template-xlsx", headers=H(admin_token))
        assert r.status_code == 200
        wb = load_workbook(io.BytesIO(r.content))
        # Sheet name
        assert "Takedowns" in wb.sheetnames
        ws = wb["Takedowns"]
        # Headers
        header_row = [ws.cell(row=1, column=i + 1).value for i in range(len(CSV_HEADERS))]
        assert header_row == CSV_HEADERS
        # 2 sample rows
        assert ws.max_row >= 3, f"max_row={ws.max_row}"
        for r_idx in (2, 3):
            reporter = ws.cell(row=r_idx, column=1).value
            content_url = ws.cell(row=r_idx, column=4).value
            assert reporter, f"row {r_idx} reporter empty"
            assert content_url and str(content_url).startswith("http"), \
                f"row {r_idx} url={content_url}"

    def test_template_xlsx_styling_and_layout(self, admin_token):
        r = requests.get(f"{API}/takedowns/template-xlsx", headers=H(admin_token))
        wb = load_workbook(io.BytesIO(r.content))
        ws = wb["Takedowns"]
        # Frozen top row
        assert ws.freeze_panes == "A2", f"freeze_panes={ws.freeze_panes}"
        # Column widths set
        widths = [ws.column_dimensions[chr(64 + i)].width for i in range(1, 9)]
        assert all(w is not None and w > 0 for w in widths), f"widths={widths}"
        # Header styling — bold white on dark bg
        h1 = ws.cell(row=1, column=1)
        assert h1.font.bold is True
        # Font color: white
        fc = (h1.font.color.rgb or "").upper() if h1.font.color else ""
        assert "FFFFFF" in fc, f"font color={fc}"
        # Fill: solid, dark
        assert h1.fill.fill_type == "solid"
        fill_color = (h1.fill.start_color.rgb or "").upper() if h1.fill.start_color else ""
        assert "0F172A" in fill_color, f"fill={fill_color}"

    def test_template_xlsx_requires_auth(self):
        r = requests.get(f"{API}/takedowns/template-xlsx")
        assert r.status_code == 401


# ---------- XLSX Import: happy path ----------
class TestXlsxImportSuccess:
    def test_xlsx_dry_run(self, admin_token):
        xlsx = _build_xlsx([
            ["TEST_Xlsx_A", "TikTok", "Judi Online",
             "https://tiktok.com/xlsx/a", "", "submitted", "d1", "n1"],
            ["TEST_Xlsx_B", "Instagram", "Penipuan",
             "https://instagram.com/xlsx/b", "", "draft", "", ""],
        ])
        files = {"file": ("t.xlsx", xlsx, XLSX_MIME)}
        r = requests.post(f"{API}/takedowns/import",
                          headers=H(admin_token), files=files, data={"dry_run": "true"})
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["file_type"] == "xlsx"
        assert body["dry_run"] is True
        assert body["created"] == 0
        assert body["valid_count"] == 2
        assert body["skipped"] == 0

    def test_xlsx_real_import_creates(self, admin_token):
        xlsx = _build_xlsx([
            ["TEST_XlsxReal1", "TikTok", "Judi Online",
             "https://tiktok.com/xlsx/1", "KMDG-X1", "submitted", "d", "n"],
            ["TEST_XlsxReal2", "Facebook", "Penipuan",
             "https://fb.com/xlsx/2", "", "taken_down", "", ""],
        ])
        files = {"file": ("real.xlsx", xlsx, XLSX_MIME)}
        r = requests.post(f"{API}/takedowns/import",
                          headers=H(admin_token), files=files, data={"dry_run": "false"})
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["file_type"] == "xlsx"
        assert body["created"] == 2
        assert body["valid_count"] == 2

        # Verify persistence
        r2 = requests.get(f"{API}/takedowns", headers=H(admin_token))
        found = {t["reporter"]: t for t in r2.json()
                 if t["reporter"].startswith("TEST_XlsxReal")}
        assert "TEST_XlsxReal1" in found and "TEST_XlsxReal2" in found

        # submitted → submitted_at set, completed_at None
        d1 = found["TEST_XlsxReal1"]
        assert d1["status"] == "submitted"
        assert d1["submitted_at"] is not None
        assert d1["completed_at"] is None

        # taken_down → both set
        d2 = found["TEST_XlsxReal2"]
        assert d2["status"] == "taken_down"
        assert d2["submitted_at"] is not None
        assert d2["completed_at"] is not None

        # report_number set
        import re as _re
        for d in (d1, d2):
            assert _re.match(r"^TD-\d{8}-\d{3}$", d["report_number"])

        _cleanup(admin_token, "TEST_XlsxReal")

    def test_xlsx_mixed_valid_invalid(self, admin_token):
        xlsx = _build_xlsx([
            ["TEST_XM_Ok1", "TikTok", "Judi Online",
             "https://ok.example/1", "", "draft", "", ""],
            ["", "TikTok", "Hoaks", "https://a.b/c", "", "draft", "", ""],  # missing reporter
            ["TEST_XM_Ok2", "Instagram", "Penipuan",
             "https://ok.example/2", "", "draft", "", ""],
            ["TEST_XM_BadUrl", "TikTok", "Hoaks",
             "ftp://bad", "", "draft", "", ""],  # bad url
        ])
        files = {"file": ("mix.xlsx", xlsx, XLSX_MIME)}
        r = requests.post(f"{API}/takedowns/import",
                          headers=H(admin_token), files=files, data={"dry_run": "true"})
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["file_type"] == "xlsx"
        assert body["valid_count"] == 2
        assert body["skipped"] == 2
        assert body["total_errors"] == 2
        rows = sorted([e["row"] for e in body["errors"]])
        assert rows == [3, 5]

    def test_xlsx_missing_required_columns_400(self, admin_token):
        # Missing content_url header
        xlsx = _build_xlsx(
            [["TEST", "TikTok", "Hoaks", "KMDG", "draft", "", ""]],
            headers=["reporter", "platform", "category",
                     "komdigi_ticket", "status", "description", "notes"],
        )
        files = {"file": ("bad.xlsx", xlsx, XLSX_MIME)}
        r = requests.post(f"{API}/takedowns/import",
                          headers=H(admin_token), files=files, data={"dry_run": "true"})
        assert r.status_code == 400
        detail = r.json().get("detail", "").lower()
        assert "content_url" in detail

    def test_xlsx_empty_middle_rows_handled(self, admin_token):
        # Insert an all-None middle row
        wb = Workbook()
        ws = wb.active
        ws.title = "Takedowns"
        ws.append(CSV_HEADERS)
        ws.append(["TEST_XEmpty_1", "TikTok", "Judi Online",
                   "https://ok.example/e1", "", "draft", "", ""])
        ws.append([None] * 8)  # empty middle row
        ws.append(["TEST_XEmpty_2", "Instagram", "Penipuan",
                   "https://ok.example/e2", "", "draft", "", ""])
        buf = io.BytesIO()
        wb.save(buf)
        files = {"file": ("empty_mid.xlsx", buf.getvalue(), XLSX_MIME)}
        r = requests.post(f"{API}/takedowns/import",
                          headers=H(admin_token), files=files, data={"dry_run": "true"})
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["valid_count"] == 2
        assert body["skipped"] == 0

    def test_xlsx_coerce_int_float_bool_to_string(self, admin_token):
        # Numeric komdigi ticket + string status. Excel commonly stores digits as float.
        wb = Workbook()
        ws = wb.active
        ws.title = "Takedowns"
        ws.append(CSV_HEADERS)
        # komdigi ticket as integer 99001, description as float 12.5, notes as bool True
        ws.append(["TEST_XCoerce", "TikTok", "Judi Online",
                   "https://ok.example/coerce", 99001, "draft", 12.5, True])
        buf = io.BytesIO()
        wb.save(buf)
        files = {"file": ("coerce.xlsx", buf.getvalue(), XLSX_MIME)}
        r = requests.post(f"{API}/takedowns/import",
                          headers=H(admin_token), files=files, data={"dry_run": "false"})
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["created"] == 1
        # Verify persistence — numeric fields serialized to string
        r2 = requests.get(f"{API}/takedowns", headers=H(admin_token))
        found = None
        for t in r2.json():
            if t["reporter"] == "TEST_XCoerce":
                found = t
                break
        assert found is not None
        assert isinstance(found.get("komdigi_ticket"), str)
        assert "99001" in found["komdigi_ticket"]
        assert isinstance(found.get("description"), str)
        assert "12.5" in found["description"]
        assert isinstance(found.get("notes"), str)
        assert found["notes"] in ("True", "true")
        _cleanup(admin_token, "TEST_XCoerce")


# ---------- File-level errors ----------
class TestXlsxFileErrors:
    def test_non_xlsx_binary_rejected(self, admin_token):
        # PDF-like bytes with .xlsx extension
        fake = b"%PDF-1.7\n%\xe2\xe3\xcf\xd3\n...not really xlsx"
        files = {"file": ("fake.xlsx", fake, XLSX_MIME)}
        r = requests.post(f"{API}/takedowns/import",
                          headers=H(admin_token), files=files, data={"dry_run": "true"})
        assert r.status_code == 400, r.text
        detail = r.json().get("detail", "").lower()
        assert "xlsx" in detail and ("tidak valid" in detail or "invalid" in detail)

    def test_plain_text_renamed_xlsx_rejected(self, admin_token):
        files = {"file": ("t.xlsx", b"reporter,platform\nA,B\n", XLSX_MIME)}
        r = requests.post(f"{API}/takedowns/import",
                          headers=H(admin_token), files=files, data={"dry_run": "true"})
        assert r.status_code == 400

    def test_extension_txt_rejected(self, admin_token):
        files = {"file": ("t.txt", b"reporter\nA\n", "text/plain")}
        r = requests.post(f"{API}/takedowns/import",
                          headers=H(admin_token), files=files, data={"dry_run": "true"})
        assert r.status_code == 400
        detail = r.json().get("detail", "").lower()
        assert ".csv" in detail and ".xlsx" in detail

    def test_extension_doc_rejected(self, admin_token):
        files = {"file": ("x.doc", b"binary-junk", "application/msword")}
        r = requests.post(f"{API}/takedowns/import",
                          headers=H(admin_token), files=files, data={"dry_run": "true"})
        assert r.status_code == 400

    def test_10mb_limit_csv(self, admin_token):
        # Build > 10MB CSV
        big = "x" * 500
        rows = [[big, "TikTok", "Judi Online",
                 f"https://example.com/{i}", big, "draft", big, big]
                for i in range(6000)]  # ~ 24MB
        csv_data = _build_csv(rows)
        assert len(csv_data.encode()) > 10 * 1024 * 1024
        files = {"file": ("big.csv", csv_data, "text/csv")}
        r = requests.post(f"{API}/takedowns/import",
                          headers=H(admin_token), files=files, data={"dry_run": "true"})
        assert r.status_code == 413

    def test_10mb_limit_xlsx(self, admin_token):
        # Build > 10MB XLSX (using verbose text columns; openpyxl compresses,
        # so pad hard). Use raw bytes concat with junk to exceed 10MB reliably.
        big = "x" * 1000
        rows = [[big, "TikTok", "Judi Online",
                 f"https://example.com/{i}", big, "draft", big, big]
                for i in range(5000)]
        xlsx = _build_xlsx(rows)
        if len(xlsx) <= 10 * 1024 * 1024:
            # Pad to force > 10MB
            xlsx = xlsx + b"\x00" * (11 * 1024 * 1024 - len(xlsx))
        assert len(xlsx) > 10 * 1024 * 1024, f"size={len(xlsx)}"
        files = {"file": ("big.xlsx", xlsx, XLSX_MIME)}
        r = requests.post(f"{API}/takedowns/import",
                          headers=H(admin_token), files=files, data={"dry_run": "true"})
        assert r.status_code == 413


# ---------- RBAC ----------
class TestXlsxRBAC:
    def test_analyst_can_import_xlsx(self, analyst_token, admin_token):
        xlsx = _build_xlsx([
            ["TEST_XlsxAnalyst", "TikTok", "Judi Online",
             "https://ok.example/an", "", "draft", "", ""],
        ])
        files = {"file": ("a.xlsx", xlsx, XLSX_MIME)}
        r = requests.post(f"{API}/takedowns/import",
                          headers=H(analyst_token), files=files, data={"dry_run": "false"})
        assert r.status_code == 200, r.text
        assert r.json()["created"] == 1
        _cleanup(admin_token, "TEST_XlsxAnalyst")

    def test_executive_cannot_import_xlsx(self, executive_token):
        xlsx = _build_xlsx([
            ["TEST_Exec", "TikTok", "Judi Online",
             "https://ok.example/ex", "", "draft", "", ""],
        ])
        files = {"file": ("e.xlsx", xlsx, XLSX_MIME)}
        r = requests.post(f"{API}/takedowns/import",
                          headers=H(executive_token), files=files, data={"dry_run": "false"})
        assert r.status_code == 403


# ---------- CSV regression ----------
class TestCsvRegression:
    def test_csv_still_works_and_reports_file_type(self, admin_token):
        csv_data = _build_csv([
            ["TEST_CsvRegress", "TikTok", "Judi Online",
             "https://ok.example/csvreg", "", "draft", "", ""],
        ])
        files = {"file": ("r.csv", csv_data, "text/csv")}
        r = requests.post(f"{API}/takedowns/import",
                          headers=H(admin_token), files=files, data={"dry_run": "true"})
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["file_type"] == "csv"
        assert body["valid_count"] == 1

    def test_csv_template_still_works(self, admin_token):
        r = requests.get(f"{API}/takedowns/template", headers=H(admin_token))
        assert r.status_code == 200
        assert "text/csv" in r.headers.get("content-type", "").lower()
        assert "ceid-takedowns-template.csv" in r.headers.get("content-disposition", "")
