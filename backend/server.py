from dotenv import load_dotenv
from pathlib import Path
ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / '.env')

import os
import uuid
import logging
import random
import bcrypt
import jwt
from datetime import datetime, timezone, timedelta
from typing import List, Optional

import base64
from fastapi import FastAPI, APIRouter, HTTPException, Depends, Request, Response, Query, UploadFile, File, Form
from fastapi.responses import Response as FastAPIResponse
from starlette.middleware.cors import CORSMiddleware
from motor.motor_asyncio import AsyncIOMotorClient
from pydantic import BaseModel, Field, EmailStr

# ---------- Config ----------
MONGO_URL = os.environ['MONGO_URL']
DB_NAME = os.environ['DB_NAME']
JWT_SECRET = os.environ['JWT_SECRET']
JWT_ALGO = "HS256"
ADMIN_EMAIL = os.environ['ADMIN_EMAIL']
ADMIN_PASSWORD = os.environ['ADMIN_PASSWORD']

client = AsyncIOMotorClient(MONGO_URL)
db = client[DB_NAME]

app = FastAPI(title="CEID - Cyber Executive Intelligence Dashboard")
api = APIRouter(prefix="/api")

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("ceid")

# ---------- Helpers ----------
def now_utc() -> datetime:
    return datetime.now(timezone.utc)

def hash_password(pw: str) -> str:
    return bcrypt.hashpw(pw.encode(), bcrypt.gensalt()).decode()

def verify_password(pw: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(pw.encode(), hashed.encode())
    except Exception:
        return False

def create_access_token(user_id: str, email: str, role: str) -> str:
    payload = {
        "sub": user_id, "email": email, "role": role,
        "exp": now_utc() + timedelta(hours=12), "type": "access"
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGO)

async def get_current_user(request: Request) -> dict:
    token = request.cookies.get("access_token")
    if not token:
        auth = request.headers.get("Authorization", "")
        if auth.startswith("Bearer "):
            token = auth[7:]
    if not token:
        raise HTTPException(status_code=401, detail="Not authenticated")
    try:
        payload = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGO])
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Token expired")
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=401, detail="Invalid token")
    user = await db.users.find_one({"id": payload["sub"]})
    if not user:
        raise HTTPException(status_code=401, detail="User not found")
    user.pop("_id", None)
    user.pop("password_hash", None)
    return user

def require_roles(*roles):
    async def _dep(user: dict = Depends(get_current_user)):
        if user.get("role") not in roles:
            raise HTTPException(status_code=403, detail="Forbidden")
        return user
    return _dep

# ---------- Models ----------
class RegisterInput(BaseModel):
    email: EmailStr
    password: str
    name: str
    role: str = "executive"  # super_admin | analyst | executive

class LoginInput(BaseModel):
    email: EmailStr
    password: str

class ThreatInput(BaseModel):
    title: str
    category: str  # Phishing | Malware | Ransomware | Penipuan Online | Hoaks | Judi Online | Kebocoran Data | Cyber Bullying
    severity: str  # Critical | High | Medium | Low
    region: str
    platform: str  # WhatsApp | Instagram | Facebook | Email | Website | Telegram
    description: Optional[str] = ""
    latitude: float
    longitude: float
    reporter: Optional[str] = "System"

class ThreatUpdate(BaseModel):
    title: Optional[str] = None
    category: Optional[str] = None
    severity: Optional[str] = None
    region: Optional[str] = None
    platform: Optional[str] = None
    description: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    status: Optional[str] = None  # new | investigating | analysis | resolved

class NoteInput(BaseModel):
    content: str

MAX_UPLOAD_BYTES = 5 * 1024 * 1024  # 5MB per file

async def add_timeline_event(threat_id: str, event_type: str, title: str,
                             content: str = "", author: dict = None,
                             document: Optional[dict] = None):
    doc = {
        "id": str(uuid.uuid4()),
        "threat_id": threat_id,
        "type": event_type,  # created | status_change | note | document
        "title": title,
        "content": content,
        "author_email": author.get("email") if author else "system",
        "author_name": author.get("name") if author else "System",
        "author_role": author.get("role") if author else "system",
        "document": document,  # {id, filename, mime, size} — data stored separately
        "created_at": now_utc().isoformat(),
    }
    await db.timeline_events.insert_one(doc)
    doc.pop("_id", None)
    return doc

# ---------- Auth Endpoints ----------
def set_auth_cookie(response: Response, token: str):
    response.set_cookie(
        key="access_token", value=token, httponly=True,
        secure=False, samesite="lax", max_age=12*3600, path="/"
    )

@api.post("/auth/register")
async def register(body: RegisterInput, response: Response):
    email = body.email.lower()
    if await db.users.find_one({"email": email}):
        raise HTTPException(status_code=400, detail="Email already registered")
    if body.role not in ("super_admin", "analyst", "executive"):
        raise HTTPException(status_code=400, detail="Invalid role")
    user_id = str(uuid.uuid4())
    doc = {
        "id": user_id, "email": email, "name": body.name,
        "role": body.role, "password_hash": hash_password(body.password),
        "created_at": now_utc().isoformat(),
    }
    await db.users.insert_one(doc)
    token = create_access_token(user_id, email, body.role)
    set_auth_cookie(response, token)
    return {"id": user_id, "email": email, "name": body.name, "role": body.role, "token": token}

@api.post("/auth/login")
async def login(body: LoginInput, response: Response):
    email = body.email.lower()
    user = await db.users.find_one({"email": email})
    if not user or not verify_password(body.password, user["password_hash"]):
        raise HTTPException(status_code=401, detail="Email atau password salah")
    token = create_access_token(user["id"], user["email"], user["role"])
    set_auth_cookie(response, token)
    return {"id": user["id"], "email": user["email"], "name": user["name"], "role": user["role"], "token": token}

@api.post("/auth/logout")
async def logout(response: Response, _user: dict = Depends(get_current_user)):
    response.delete_cookie("access_token", path="/")
    return {"ok": True}

@api.get("/auth/me")
async def me(user: dict = Depends(get_current_user)):
    return user

# ---------- Threats CRUD ----------
@api.get("/threats")
async def list_threats(
    category: Optional[str] = None,
    severity: Optional[str] = None,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    _user: dict = Depends(get_current_user),
):
    q = {}
    if category and category != "all":
        q["category"] = category
    if severity and severity != "all":
        q["severity"] = severity
    if start_date:
        q.setdefault("created_at", {})["$gte"] = start_date
    if end_date:
        q.setdefault("created_at", {})["$lte"] = end_date
    docs = await db.threats.find(q, {"_id": 0}).sort("created_at", -1).to_list(1000)
    return docs

@api.post("/threats")
async def create_threat(body: ThreatInput, user: dict = Depends(require_roles("super_admin", "analyst"))):
    doc = body.model_dump()
    doc["id"] = str(uuid.uuid4())
    doc["status"] = "new"
    doc["created_at"] = now_utc().isoformat()
    doc["created_by"] = user["email"]
    await db.threats.insert_one(doc)
    doc.pop("_id", None)
    await add_timeline_event(
        doc["id"], "created",
        f"Insiden dibuka: {doc['title']}",
        f"Kategori {doc['category']} · Severity {doc['severity']} · Wilayah {doc['region']}.",
        user,
    )
    return doc

@api.get("/threats/{threat_id}")
async def get_threat(threat_id: str, _user: dict = Depends(get_current_user)):
    doc = await db.threats.find_one({"id": threat_id}, {"_id": 0})
    if not doc:
        raise HTTPException(status_code=404, detail="Threat not found")
    return doc

@api.put("/threats/{threat_id}")
async def update_threat(threat_id: str, body: ThreatUpdate, user: dict = Depends(require_roles("super_admin", "analyst"))):
    updates = {k: v for k, v in body.model_dump().items() if v is not None}
    if not updates:
        raise HTTPException(status_code=400, detail="No fields to update")
    existing = await db.threats.find_one({"id": threat_id})
    if not existing:
        raise HTTPException(status_code=404, detail="Threat not found")
    await db.threats.update_one({"id": threat_id}, {"$set": updates})
    doc = await db.threats.find_one({"id": threat_id}, {"_id": 0})
    # Log status change
    if "status" in updates and updates["status"] != existing.get("status"):
        await add_timeline_event(
            threat_id, "status_change",
            f"Status diubah: {existing.get('status', 'new')} → {updates['status']}",
            "", user,
        )
    return doc

@api.delete("/threats/{threat_id}")
async def delete_threat(threat_id: str, _user: dict = Depends(require_roles("super_admin", "analyst"))):
    result = await db.threats.delete_one({"id": threat_id})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Threat not found")
    await db.timeline_events.delete_many({"threat_id": threat_id})
    await db.documents.delete_many({"threat_id": threat_id})
    return {"ok": True}

# ---------- Timeline & Documents ----------
@api.get("/threats/{threat_id}/timeline")
async def list_timeline(threat_id: str, _user: dict = Depends(get_current_user)):
    threat = await db.threats.find_one({"id": threat_id}, {"_id": 0})
    if not threat:
        raise HTTPException(status_code=404, detail="Threat not found")
    events = await db.timeline_events.find({"threat_id": threat_id}, {"_id": 0}).sort("created_at", -1).to_list(500)
    return {"threat": threat, "events": events}

@api.post("/threats/{threat_id}/timeline")
async def add_note(threat_id: str, body: NoteInput, user: dict = Depends(require_roles("super_admin", "analyst"))):
    threat = await db.threats.find_one({"id": threat_id})
    if not threat:
        raise HTTPException(status_code=404, detail="Threat not found")
    content = body.content.strip()
    if not content:
        raise HTTPException(status_code=400, detail="Note tidak boleh kosong")
    event = await add_timeline_event(
        threat_id, "note",
        "Catatan analyst ditambahkan",
        content, user,
    )
    return event

@api.post("/threats/{threat_id}/documents")
async def upload_document(
    threat_id: str,
    file: UploadFile = File(...),
    description: str = Form(""),
    user: dict = Depends(require_roles("super_admin", "analyst")),
):
    threat = await db.threats.find_one({"id": threat_id})
    if not threat:
        raise HTTPException(status_code=404, detail="Threat not found")
    data = await file.read()
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail=f"File melebihi batas 5MB")
    if len(data) == 0:
        raise HTTPException(status_code=400, detail="File kosong")
    doc_id = str(uuid.uuid4())
    encoded = base64.b64encode(data).decode()
    await db.documents.insert_one({
        "id": doc_id,
        "threat_id": threat_id,
        "filename": file.filename or "unnamed",
        "mime": file.content_type or "application/octet-stream",
        "size": len(data),
        "data_b64": encoded,
        "uploaded_by": user["email"],
        "uploaded_at": now_utc().isoformat(),
    })
    doc_meta = {
        "id": doc_id, "filename": file.filename, "mime": file.content_type,
        "size": len(data),
    }
    event = await add_timeline_event(
        threat_id, "document",
        f"Dokumen diunggah: {file.filename}",
        description or "", user, document=doc_meta,
    )
    return event

@api.get("/documents/{doc_id}")
async def download_document(doc_id: str, _user: dict = Depends(get_current_user)):
    doc = await db.documents.find_one({"id": doc_id})
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    data = base64.b64decode(doc["data_b64"])
    return FastAPIResponse(
        content=data,
        media_type=doc.get("mime", "application/octet-stream"),
        headers={"Content-Disposition": f'attachment; filename="{doc["filename"]}"'},
    )

# ---------- Dashboard Stats ----------
@api.get("/dashboard/stats")
async def dashboard_stats(_user: dict = Depends(get_current_user)):
    today = now_utc().date().isoformat()
    all_threats = await db.threats.find({}, {"_id": 0}).to_list(5000)

    total_today = sum(1 for t in all_threats if t["created_at"].startswith(today))
    active = sum(1 for t in all_threats if t.get("status") in ("new", "investigating", "analysis"))
    resolved = sum(1 for t in all_threats if t.get("status") == "resolved")
    critical = sum(1 for t in all_threats if t.get("severity") == "Critical" and t.get("status") != "resolved")

    # Category breakdown
    cat_counts = {}
    for t in all_threats:
        cat_counts[t["category"]] = cat_counts.get(t["category"], 0) + 1
    categories = [{"name": k, "value": v} for k, v in cat_counts.items()]

    # Region breakdown
    reg_counts = {}
    for t in all_threats:
        reg_counts[t["region"]] = reg_counts.get(t["region"], 0) + 1
    regions = sorted(
        [{"name": k, "value": v} for k, v in reg_counts.items()],
        key=lambda x: -x["value"]
    )[:8]

    # Platform breakdown
    plat_counts = {}
    for t in all_threats:
        plat_counts[t["platform"]] = plat_counts.get(t["platform"], 0) + 1
    platforms = [{"name": k, "value": v} for k, v in plat_counts.items()]

    # Trend last 14 days
    trend = []
    for i in range(13, -1, -1):
        day = (now_utc() - timedelta(days=i)).date().isoformat()
        count = sum(1 for t in all_threats if t["created_at"].startswith(day))
        crit = sum(1 for t in all_threats if t["created_at"].startswith(day) and t.get("severity") == "Critical")
        trend.append({"date": day[5:], "count": count, "critical": crit})

    # Severity distribution
    sev_counts = {"Critical": 0, "High": 0, "Medium": 0, "Low": 0}
    for t in all_threats:
        s = t.get("severity")
        if s in sev_counts:
            sev_counts[s] += 1
    severity = [{"name": k, "value": v} for k, v in sev_counts.items()]

    return {
        "total_today": total_today,
        "active": active,
        "resolved": resolved,
        "critical": critical,
        "total": len(all_threats),
        "categories": categories,
        "regions": regions,
        "platforms": platforms,
        "trend": trend,
        "severity": severity,
    }

@api.get("/dashboard/alerts")
async def dashboard_alerts(_user: dict = Depends(get_current_user)):
    """Early Warning System: detect critical threats & category surges."""
    alerts = []
    now = now_utc()
    day_ago = (now - timedelta(days=1)).isoformat()
    two_day_ago = (now - timedelta(days=2)).isoformat()

    recent = await db.threats.find({"created_at": {"$gte": day_ago}}, {"_id": 0}).to_list(2000)
    previous = await db.threats.find(
        {"created_at": {"$gte": two_day_ago, "$lt": day_ago}}, {"_id": 0}
    ).to_list(2000)

    # Critical threats in last 24h
    critical_recent = [t for t in recent if t.get("severity") == "Critical" and t.get("status") != "resolved"]
    if critical_recent:
        alerts.append({
            "id": "critical-24h",
            "level": "critical",
            "title": "PERINGATAN ANCAMAN KRITIS",
            "message": f"Terdeteksi {len(critical_recent)} ancaman critical aktif dalam 24 jam terakhir.",
            "count": len(critical_recent),
        })

    # Category surge
    cat_recent, cat_prev = {}, {}
    for t in recent:
        cat_recent[t["category"]] = cat_recent.get(t["category"], 0) + 1
    for t in previous:
        cat_prev[t["category"]] = cat_prev.get(t["category"], 0) + 1

    for cat, count in cat_recent.items():
        prev = cat_prev.get(cat, 0)
        if prev > 0 and count > prev:
            pct = round(((count - prev) / prev) * 100)
            if pct >= 30:
                alerts.append({
                    "id": f"surge-{cat}",
                    "level": "high",
                    "title": f"LONJAKAN {cat.upper()}",
                    "message": f"Peningkatan aktivitas {cat} sebesar {pct}% dalam 24 jam terakhir.",
                    "count": count,
                })
        elif prev == 0 and count >= 3:
            alerts.append({
                "id": f"new-{cat}",
                "level": "medium",
                "title": f"AKTIVITAS BARU {cat.upper()}",
                "message": f"Terdeteksi {count} laporan {cat} baru dalam 24 jam terakhir.",
                "count": count,
            })

    return {"alerts": alerts, "count": len(alerts)}

# ---------- Static reference ----------
@api.get("/reference/options")
async def reference_options():
    return {
        "categories": ["Phishing", "Malware", "Ransomware", "Penipuan Online",
                       "Hoaks", "Judi Online", "Kebocoran Data", "Cyber Bullying"],
        "severities": ["Critical", "High", "Medium", "Low"],
        "platforms": ["WhatsApp", "Instagram", "Facebook", "Email", "Website", "Telegram", "TikTok", "SMS"],
        "statuses": ["new", "investigating", "analysis", "resolved"],
    }

# ---------- Executive Report ----------
async def _build_report_payload(start_iso: str, end_iso: str):
    """Aggregate stats + incidents for a date range."""
    query = {"created_at": {"$gte": start_iso, "$lte": end_iso}}
    threats_in_range = await db.threats.find(query, {"_id": 0}).sort("created_at", -1).to_list(5000)

    total = len(threats_in_range)
    active = sum(1 for t in threats_in_range if t.get("status") in ("new", "investigating", "analysis"))
    resolved = sum(1 for t in threats_in_range if t.get("status") == "resolved")
    critical = sum(1 for t in threats_in_range if t.get("severity") == "Critical" and t.get("status") != "resolved")

    def _counts(field):
        c = {}
        for t in threats_in_range:
            k = t.get(field)
            if k:
                c[k] = c.get(k, 0) + 1
        return c

    cat_counts = _counts("category")
    reg_counts = _counts("region")
    plat_counts = _counts("platform")

    # Build 14-day trend ending at end_date
    try:
        end_dt = datetime.fromisoformat(end_iso.replace("Z", "+00:00"))
    except Exception:
        end_dt = now_utc()
    trend = []
    for i in range(13, -1, -1):
        day = (end_dt - timedelta(days=i)).date().isoformat()
        count = sum(1 for t in threats_in_range if t["created_at"].startswith(day))
        crit = sum(1 for t in threats_in_range if t["created_at"].startswith(day) and t.get("severity") == "Critical")
        trend.append({"date": day[5:], "count": count, "critical": crit})

    sev_counts = {"Critical": 0, "High": 0, "Medium": 0, "Low": 0}
    for t in threats_in_range:
        s = t.get("severity")
        if s in sev_counts:
            sev_counts[s] += 1

    stats = {
        "total": total, "active": active, "resolved": resolved, "critical": critical,
        "categories": [{"name": k, "value": v} for k, v in cat_counts.items()],
        "regions": sorted([{"name": k, "value": v} for k, v in reg_counts.items()], key=lambda x: -x["value"])[:10],
        "platforms": [{"name": k, "value": v} for k, v in plat_counts.items()],
        "trend": trend,
        "severity": [{"name": k, "value": v} for k, v in sev_counts.items()],
    }
    return stats, threats_in_range


def _parse_range(start: Optional[str], end: Optional[str]):
    """Return (start_dt, end_dt, start_iso, end_iso)."""
    if end:
        try:
            end_dt = datetime.fromisoformat(end.replace("Z", "+00:00"))
        except Exception:
            raise HTTPException(status_code=400, detail="Invalid end date")
    else:
        end_dt = now_utc()
    if not end_dt.tzinfo:
        end_dt = end_dt.replace(tzinfo=timezone.utc)
    end_dt = end_dt.replace(hour=23, minute=59, second=59, microsecond=0)

    if start:
        try:
            start_dt = datetime.fromisoformat(start.replace("Z", "+00:00"))
        except Exception:
            raise HTTPException(status_code=400, detail="Invalid start date")
    else:
        start_dt = end_dt - timedelta(days=6)
    if not start_dt.tzinfo:
        start_dt = start_dt.replace(tzinfo=timezone.utc)
    start_dt = start_dt.replace(hour=0, minute=0, second=0, microsecond=0)

    if start_dt > end_dt:
        raise HTTPException(status_code=400, detail="start_date harus sebelum end_date")

    return start_dt, end_dt, start_dt.isoformat(), end_dt.isoformat()


@api.get("/reports/executive/preview")
async def executive_report_preview(
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    user: dict = Depends(get_current_user),
):
    start_dt, end_dt, start_iso, end_iso = _parse_range(start_date, end_date)
    stats, incidents = await _build_report_payload(start_iso, end_iso)
    alerts_doc = await dashboard_alerts(user)  # reuse existing helper by calling function
    top_incidents = sorted(
        [i for i in incidents if i.get("severity") in ("Critical", "High")],
        key=lambda i: (0 if i["severity"] == "Critical" else 1, i["created_at"]), reverse=False
    )[:6]
    return {
        "period": {"start": start_dt.isoformat(), "end": end_dt.isoformat()},
        "stats": stats,
        "top_incidents": top_incidents,
        "alerts": alerts_doc.get("alerts", []),
    }


@api.get("/reports/executive")
async def executive_report_pdf(
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    user: dict = Depends(get_current_user),
):
    from reports import build_executive_pdf
    start_dt, end_dt, start_iso, end_iso = _parse_range(start_date, end_date)
    stats, incidents = await _build_report_payload(start_iso, end_iso)
    alerts_doc = await dashboard_alerts(user)
    pdf_bytes = build_executive_pdf(
        stats=stats, incidents=incidents, alerts=alerts_doc.get("alerts", []),
        start_date=start_dt, end_date=end_dt,
        requester_name=user.get("name", "Executive"),
    )
    filename = f"CEID-Executive-Report-{start_dt.strftime('%Y%m%d')}-{end_dt.strftime('%Y%m%d')}.pdf"
    return FastAPIResponse(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )

# ---------- Startup: seed admin + dummy data ----------
INDO_LOCATIONS = [
    ("Jakarta", -6.2088, 106.8456), ("Surabaya", -7.2575, 112.7521),
    ("Bandung", -6.9175, 107.6191), ("Medan", 3.5952, 98.6722),
    ("Semarang", -6.9667, 110.4167), ("Makassar", -5.1477, 119.4327),
    ("Palembang", -2.9909, 104.7566), ("Denpasar", -8.6705, 115.2126),
    ("Yogyakarta", -7.7956, 110.3695), ("Balikpapan", -1.2379, 116.8529),
    ("Pekanbaru", 0.5071, 101.4478), ("Batam", 1.1301, 104.0530),
    ("Manado", 1.4748, 124.8421), ("Pontianak", -0.0263, 109.3425),
    ("Banjarmasin", -3.3194, 114.5906),
]
CATEGORIES = ["Phishing", "Malware", "Ransomware", "Penipuan Online",
              "Hoaks", "Judi Online", "Kebocoran Data", "Cyber Bullying"]
SEVERITIES = ["Critical", "High", "Medium", "Low"]
SEV_WEIGHTS = [1, 2, 4, 3]
PLATFORMS = ["WhatsApp", "Instagram", "Facebook", "Email", "Website", "Telegram", "TikTok", "SMS"]
STATUSES = ["new", "investigating", "analysis", "resolved"]
STATUS_WEIGHTS = [3, 3, 2, 2]

THREAT_TITLES = {
    "Phishing": ["Situs Palsu Bank BCA", "Email Palsu OJK", "Link Phishing Shopee", "Website Palsu BPJS", "SMS Phishing Mandiri"],
    "Malware": ["Trojan Banking Aktif", "Malware APK Perbankan", "Spyware Perangkat ASN", "Botnet IoT Router"],
    "Ransomware": ["Ransomware Server Pemda", "Enkripsi Data Rumah Sakit", "Serangan Ransomware ISP"],
    "Penipuan Online": ["Penipuan Investasi Bodong", "Modus Kurir Palsu", "Penipuan Undian Berhadiah", "Love Scam Media Sosial"],
    "Hoaks": ["Hoaks Politik Viral", "Hoaks Kesehatan WA", "Disinformasi Pemilu", "Hoaks Bencana Alam"],
    "Judi Online": ["Situs Judi Slot Aktif", "Iklan Judi di TikTok", "Bandar Judi Online Ditemukan"],
    "Kebocoran Data": ["Kebocoran Data ASN", "Data E-Commerce Bocor", "Database Pemda Terpapar", "Kredensial Publik di Dark Web"],
    "Cyber Bullying": ["Bullying Pelajar SMA", "Pelecehan Digital Publik Figur", "Cyber Harassment Aktivis"],
}

async def seed_users():
    users = [
        {"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD, "name": "Super Admin", "role": "super_admin"},
        {"email": "analyst@ceid.id", "password": "Analyst@2026", "name": "Analyst Utama", "role": "analyst"},
        {"email": "executive@ceid.id", "password": "Executive@2026", "name": "Pimpinan CEID", "role": "executive"},
    ]
    for u in users:
        existing = await db.users.find_one({"email": u["email"]})
        if not existing:
            await db.users.insert_one({
                "id": str(uuid.uuid4()),
                "email": u["email"],
                "name": u["name"],
                "role": u["role"],
                "password_hash": hash_password(u["password"]),
                "created_at": now_utc().isoformat(),
            })
            logger.info(f"Seeded user: {u['email']}")
        elif not verify_password(u["password"], existing["password_hash"]):
            await db.users.update_one(
                {"email": u["email"]},
                {"$set": {"password_hash": hash_password(u["password"])}}
            )

async def seed_threats():
    count = await db.threats.count_documents({})
    if count >= 80:
        return
    await db.threats.delete_many({})
    docs = []
    for i in range(120):
        cat = random.choice(CATEGORIES)
        sev = random.choices(SEVERITIES, weights=SEV_WEIGHTS)[0]
        status = random.choices(STATUSES, weights=STATUS_WEIGHTS)[0]
        loc = random.choice(INDO_LOCATIONS)
        # Add slight jitter to lat/lng
        lat = loc[1] + random.uniform(-0.15, 0.15)
        lng = loc[2] + random.uniform(-0.15, 0.15)
        # More recent threats
        days_ago = random.choices(range(30), weights=[max(30 - x, 1) for x in range(30)])[0]
        created = (now_utc() - timedelta(days=days_ago, hours=random.randint(0, 23))).isoformat()
        title = random.choice(THREAT_TITLES[cat])
        docs.append({
            "id": str(uuid.uuid4()),
            "title": f"{title} - {loc[0]}",
            "category": cat,
            "severity": sev,
            "region": loc[0],
            "platform": random.choice(PLATFORMS),
            "description": f"Laporan terkait {cat.lower()} yang teridentifikasi di wilayah {loc[0]}.",
            "latitude": lat,
            "longitude": lng,
            "reporter": random.choice(["Siber POLRI", "CSIRT-ID", "Publik", "BSSN Watch", "Reporter Lokal"]),
            "status": status,
            "created_at": created,
            "created_by": "system-seed",
        })
    await db.threats.insert_many(docs)
    logger.info(f"Seeded {len(docs)} threats")

async def create_indexes():
    await db.users.create_index("email", unique=True)
    await db.users.create_index("id")
    await db.threats.create_index("id")
    await db.threats.create_index("created_at")
    await db.threats.create_index("category")
    await db.timeline_events.create_index("threat_id")
    await db.timeline_events.create_index("created_at")
    await db.documents.create_index("id")
    await db.documents.create_index("threat_id")

@app.on_event("startup")
async def startup():
    await create_indexes()
    await seed_users()
    await seed_threats()
    logger.info("CEID startup complete")

@app.on_event("shutdown")
async def shutdown():
    client.close()

@api.get("/")
async def root():
    return {"app": "CEID", "status": "online"}

app.include_router(api)

app.add_middleware(
    CORSMiddleware,
    allow_credentials=True,
    allow_origins=os.environ.get('CORS_ORIGINS', '*').split(','),
    allow_methods=["*"],
    allow_headers=["*"],
)
