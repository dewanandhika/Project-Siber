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
import csv
import io
import httpx
import asyncio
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
    # SEC-001: role is NOT accepted from client input.
    # All self-registrations create a least-privilege 'executive' account.
    # Role elevation must be performed by an existing super_admin via
    # POST /api/users/{id}/role.

class RoleChangeInput(BaseModel):
    role: str  # super_admin | analyst | executive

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

class TakedownInput(BaseModel):
    reporter: str
    platform: str
    category: str  # Judi Online | Pornografi | Penipuan | Hoaks | SARA | Radikalisme | Kekerasan Anak | Pelanggaran HKI | Konten Ilegal Lainnya
    content_url: str
    komdigi_ticket: Optional[str] = ""
    description: Optional[str] = ""
    status: Optional[str] = "draft"  # draft | submitted | in_progress | taken_down | rejected | needs_retry
    notes: Optional[str] = ""

class TakedownUpdate(BaseModel):
    reporter: Optional[str] = None
    platform: Optional[str] = None
    category: Optional[str] = None
    content_url: Optional[str] = None
    komdigi_ticket: Optional[str] = None
    description: Optional[str] = None
    status: Optional[str] = None
    notes: Optional[str] = None

TAKEDOWN_STATUSES = ["draft", "submitted", "in_progress", "taken_down", "rejected", "needs_retry"]
TAKEDOWN_CATEGORIES = [
    "Judi Online", "Pornografi", "Penipuan", "Hoaks", "SARA",
    "Radikalisme", "Kekerasan Anak", "Pelanggaran HKI", "Konten Ilegal Lainnya"
]
TAKEDOWN_PLATFORMS = ["WhatsApp", "Instagram", "Facebook", "TikTok", "Twitter/X",
                     "YouTube", "Telegram", "Website", "Shopee", "Tokopedia"]

SLA_DAYS = 7  # overdue threshold

# ---------- URL Verification (auto-takedown detection) ----------
VERIFY_TIMEOUT_SEC = 12.0
VERIFY_USER_AGENT = "Mozilla/5.0 (compatible; CEID-Verifier/1.0; +https://cyber-intel-hub.id)"
# HTTP codes that strongly indicate the content is gone
DEAD_CODES = {404, 410, 451}
# HTTP codes that suggest access blocked (still counts as taken down)
BLOCKED_CODES = {403}


async def probe_url(url: str) -> dict:
    """Probe a URL. Return {is_down, http_code, reason, method}."""
    if not url or not (url.startswith("http://") or url.startswith("https://")):
        return {"is_down": False, "http_code": None, "reason": "URL tidak valid", "method": "skip"}
    headers = {"User-Agent": VERIFY_USER_AGENT, "Accept": "*/*"}
    try:
        async with httpx.AsyncClient(
            follow_redirects=True,
            timeout=VERIFY_TIMEOUT_SEC,
            verify=False,  # allow self-signed to avoid false-positive down
            limits=httpx.Limits(max_connections=10),
        ) as client:
            try:
                r = await client.head(url, headers=headers)
                method = "HEAD"
                if r.status_code == 405 or r.status_code == 501:
                    r = await client.get(url, headers=headers)
                    method = "GET"
            except httpx.HTTPError:
                r = await client.get(url, headers=headers)
                method = "GET"
        code = r.status_code
        if code in DEAD_CODES:
            return {"is_down": True, "http_code": code, "reason": f"HTTP {code} — konten dihapus/diblokir", "method": method}
        if code in BLOCKED_CODES:
            return {"is_down": True, "http_code": code, "reason": f"HTTP {code} — akses ditolak (kemungkinan diblokir)", "method": method}
        if 400 <= code < 500:
            return {"is_down": True, "http_code": code, "reason": f"HTTP {code} — konten tidak dapat diakses", "method": method}
        if 500 <= code < 600:
            return {"is_down": False, "http_code": code, "reason": f"HTTP {code} — server error (inconclusive)", "method": method}
        return {"is_down": False, "http_code": code, "reason": f"HTTP {code} — masih online", "method": method}
    except httpx.TimeoutException:
        return {"is_down": True, "http_code": None, "reason": "Timeout — URL tidak merespons", "method": "timeout"}
    except (httpx.ConnectError, httpx.NetworkError):
        return {"is_down": True, "http_code": None, "reason": "Connection error — DNS/host tidak dapat dijangkau", "method": "network"}
    except Exception as e:
        return {"is_down": False, "http_code": None, "reason": f"Error: {str(e)[:80]}", "method": "error"}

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
COOKIE_SECURE = os.environ.get("SESSION_COOKIE_SECURE", "false").lower() == "true"

def set_auth_cookie(response: Response, token: str):
    response.set_cookie(
        key="access_token", value=token, httponly=True,
        secure=COOKIE_SECURE, samesite="lax", max_age=12*3600, path="/"
    )

@api.post("/auth/register")
async def register(body: RegisterInput, response: Response):
    email = body.email.lower()
    if await db.users.find_one({"email": email}):
        raise HTTPException(status_code=400, detail="Email already registered")
    # SEC-001: Always create least-privilege 'executive' account.
    # Role from client input is IGNORED. Elevation requires an admin action.
    role = "executive"
    user_id = str(uuid.uuid4())
    doc = {
        "id": user_id, "email": email, "name": body.name,
        "role": role, "password_hash": hash_password(body.password),
        "created_at": now_utc().isoformat(),
    }
    await db.users.insert_one(doc)
    token = create_access_token(user_id, email, role)
    set_auth_cookie(response, token)
    return {"id": user_id, "email": email, "name": body.name, "role": role, "token": token}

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

# ---------- User Management (admin-only) ----------
@api.get("/users")
async def list_users(_admin: dict = Depends(require_roles("super_admin"))):
    users = await db.users.find({}, {"_id": 0, "password_hash": 0}).to_list(1000)
    return users

@api.post("/users/{user_id}/role")
async def change_user_role(
    user_id: str,
    body: RoleChangeInput,
    admin: dict = Depends(require_roles("super_admin")),
):
    """Admin-only: promote/demote a user's role."""
    if body.role not in ("super_admin", "analyst", "executive"):
        raise HTTPException(status_code=400, detail="Invalid role")
    if user_id == admin["id"] and body.role != "super_admin":
        raise HTTPException(status_code=400, detail="Tidak dapat menurunkan role diri sendiri")
    result = await db.users.update_one({"id": user_id}, {"$set": {"role": body.role}})
    if result.matched_count == 0:
        raise HTTPException(status_code=404, detail="User not found")
    user = await db.users.find_one({"id": user_id}, {"_id": 0, "password_hash": 0})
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
# ---------- Takedowns (Cyber Takedown Monitoring) ----------
def _tk_duration_days(t: dict) -> Optional[float]:
    """Return duration in days from submitted_at → completed_at (or now if pending)."""
    submitted = t.get("submitted_at")
    if not submitted:
        return None
    try:
        start = datetime.fromisoformat(submitted.replace("Z", "+00:00"))
    except Exception:
        return None
    end_iso = t.get("completed_at")
    if end_iso:
        try:
            end = datetime.fromisoformat(end_iso.replace("Z", "+00:00"))
        except Exception:
            end = now_utc()
    else:
        end = now_utc()
    delta = end - start
    return round(delta.total_seconds() / 86400, 1)


def _tk_enrich(t: dict) -> dict:
    t = {k: v for k, v in t.items() if k != "_id"}
    t["duration_days"] = _tk_duration_days(t)
    t["is_overdue"] = (
        t.get("status") in ("submitted", "in_progress", "needs_retry")
        and t["duration_days"] is not None
        and t["duration_days"] > SLA_DAYS
    )
    return t


async def _next_report_number() -> str:
    prefix = f"TD-{now_utc().strftime('%Y%m%d')}-"
    count = await db.takedowns.count_documents({"report_number": {"$regex": f"^{prefix}"}})
    return f"{prefix}{count + 1:03d}"


@api.get("/takedowns")
async def list_takedowns(
    status: Optional[str] = None,
    platform: Optional[str] = None,
    category: Optional[str] = None,
    overdue: Optional[bool] = None,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    _user: dict = Depends(get_current_user),
):
    q = {}
    if status and status != "all":
        q["status"] = status
    if platform and platform != "all":
        q["platform"] = platform
    if category and category != "all":
        q["category"] = category
    if start_date:
        q.setdefault("created_at", {})["$gte"] = start_date
    if end_date:
        q.setdefault("created_at", {})["$lte"] = end_date
    docs = await db.takedowns.find(q, {"_id": 0}).sort("created_at", -1).to_list(2000)
    docs = [_tk_enrich(d) for d in docs]
    if overdue:
        docs = [d for d in docs if d["is_overdue"]]
    return docs


@api.get("/takedowns/dashboard/stats")
async def takedowns_stats(_user: dict = Depends(get_current_user)):
    docs = await db.takedowns.find({}, {"_id": 0}).to_list(5000)
    docs = [_tk_enrich(d) for d in docs]

    total = len(docs)
    submitted_or_more = sum(1 for d in docs if d["status"] != "draft")
    processed_by_komdigi = sum(1 for d in docs if d["status"] in ("in_progress", "taken_down", "rejected", "needs_retry"))
    taken_down = sum(1 for d in docs if d["status"] == "taken_down")
    rejected = sum(1 for d in docs if d["status"] == "rejected")
    pending = sum(1 for d in docs if d["status"] in ("submitted", "in_progress", "needs_retry"))
    draft = sum(1 for d in docs if d["status"] == "draft")
    overdue = sum(1 for d in docs if d["is_overdue"])

    # Average completion days (only completed)
    completed_durations = [d["duration_days"] for d in docs
                          if d["status"] in ("taken_down", "rejected") and d["duration_days"] is not None]
    avg_duration = round(sum(completed_durations) / len(completed_durations), 1) if completed_durations else 0

    # Platform breakdown
    plat_counts = {}
    for d in docs:
        plat_counts[d["platform"]] = plat_counts.get(d["platform"], 0) + 1
    platforms = sorted([{"name": k, "value": v} for k, v in plat_counts.items()], key=lambda x: -x["value"])

    # Category breakdown
    cat_counts = {}
    for d in docs:
        cat_counts[d["category"]] = cat_counts.get(d["category"], 0) + 1
    categories = sorted([{"name": k, "value": v} for k, v in cat_counts.items()], key=lambda x: -x["value"])

    # Status breakdown
    stat_counts = {s: 0 for s in TAKEDOWN_STATUSES}
    for d in docs:
        if d["status"] in stat_counts:
            stat_counts[d["status"]] += 1
    status_breakdown = [{"name": k, "value": v} for k, v in stat_counts.items()]

    # Success rate
    resolved_count = taken_down + rejected
    success_rate = round((taken_down / resolved_count * 100)) if resolved_count else 0

    # Trend last 14 days (submissions per day)
    trend = []
    for i in range(13, -1, -1):
        day = (now_utc() - timedelta(days=i)).date().isoformat()
        submissions = sum(1 for d in docs if (d.get("submitted_at") or "").startswith(day))
        completions = sum(1 for d in docs if (d.get("completed_at") or "").startswith(day))
        trend.append({"date": day[5:], "submitted": submissions, "completed": completions})

    return {
        "total": total,
        "submitted": submitted_or_more,
        "processed_by_komdigi": processed_by_komdigi,
        "taken_down": taken_down,
        "rejected": rejected,
        "pending": pending,
        "draft": draft,
        "overdue": overdue,
        "avg_duration_days": avg_duration,
        "success_rate": success_rate,
        "platforms": platforms,
        "categories": categories,
        "status_breakdown": status_breakdown,
        "trend": trend,
        "top_platform": platforms[0]["name"] if platforms else None,
    }


@api.get("/takedowns/dashboard/alerts")
async def takedowns_alerts(_user: dict = Depends(get_current_user)):
    alerts = []
    docs = await db.takedowns.find({}, {"_id": 0}).to_list(5000)
    docs = [_tk_enrich(d) for d in docs]

    overdue = [d for d in docs if d["is_overdue"]]
    if overdue:
        alerts.append({
            "id": "overdue-sla",
            "level": "critical" if len(overdue) >= 20 else "high",
            "title": "PERINGATAN BATAS WAKTU",
            "message": f"{len(overdue)} laporan takedown melewati batas waktu penyelesaian ({SLA_DAYS} hari).",
            "count": len(overdue),
        })

    # Platform surge (24h vs prior 24h) using submitted_at
    now = now_utc()
    day_ago = (now - timedelta(days=1)).isoformat()
    two_day_ago = (now - timedelta(days=2)).isoformat()
    plat_recent, plat_prev = {}, {}
    for d in docs:
        sub = d.get("submitted_at") or ""
        if sub >= day_ago:
            plat_recent[d["platform"]] = plat_recent.get(d["platform"], 0) + 1
        elif sub >= two_day_ago:
            plat_prev[d["platform"]] = plat_prev.get(d["platform"], 0) + 1

    for plat, count in plat_recent.items():
        prev = plat_prev.get(plat, 0)
        if prev > 0 and count > prev:
            pct = round(((count - prev) / prev) * 100)
            if pct >= 30:
                alerts.append({
                    "id": f"surge-{plat}",
                    "level": "high",
                    "title": f"LONJAKAN LAPORAN — {plat.upper()}",
                    "message": f"Peningkatan signifikan laporan konten ilegal pada platform {plat} sebesar {pct}% dalam 24 jam terakhir.",
                    "count": count,
                })
        elif prev == 0 and count >= 5:
            alerts.append({
                "id": f"new-plat-{plat}",
                "level": "medium",
                "title": f"AKTIVITAS TINGGI — {plat.upper()}",
                "message": f"Terdeteksi {count} laporan konten ilegal baru pada platform {plat} dalam 24 jam terakhir.",
                "count": count,
            })

    return {"alerts": alerts, "count": len(alerts)}


TAKEDOWN_CSV_HEADERS = ["reporter", "platform", "category", "content_url",
                        "komdigi_ticket", "status", "description", "notes"]
TAKEDOWN_SAMPLE_ROWS = [
    ["Siber Polda Metro", "TikTok", "Judi Online",
     "https://tiktok.com/@user/video/12345", "KMDG-99001",
     "submitted", "Konten judi online terdeteksi", "Prioritas tinggi"],
    ["CSIRT-ID", "Instagram", "Penipuan",
     "https://instagram.com/p/abc123", "",
     "draft", "Akun penipuan investasi", ""],
]


def _parse_xlsx(raw: bytes) -> tuple[list[str], list[dict]]:
    """Parse XLSX bytes → (headers, rows). Rows are DictReader-style."""
    try:
        from openpyxl import load_workbook
    except ImportError:
        raise HTTPException(status_code=500, detail="openpyxl not installed")
    try:
        wb = load_workbook(io.BytesIO(raw), read_only=True, data_only=True)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"File XLSX tidak valid: {str(e)[:100]}")
    ws = wb.active
    if ws is None:
        raise HTTPException(status_code=400, detail="Workbook kosong")
    rows_iter = ws.iter_rows(values_only=True)
    try:
        header_row = next(rows_iter)
    except StopIteration:
        raise HTTPException(status_code=400, detail="XLSX tidak memiliki header")
    headers = [str(h).strip() if h is not None else "" for h in header_row]
    if not any(headers):
        raise HTTPException(status_code=400, detail="XLSX tidak memiliki header")
    rows = []
    for r in rows_iter:
        if r is None or all(v is None or (isinstance(v, str) and not v.strip()) for v in r):
            continue
        row_dict = {}
        for i, val in enumerate(r):
            if i >= len(headers) or not headers[i]:
                continue
            row_dict[headers[i]] = "" if val is None else str(val).strip()
        rows.append(row_dict)
    wb.close()
    return headers, rows


async def _apply_verify_result(tk: dict, result: dict, actor_email: str) -> dict:
    """Persist verification result. Auto-flip to taken_down if URL inaccessible."""
    now_iso = now_utc().isoformat()
    updates = {
        "last_verified_at": now_iso,
        "last_verify_code": result.get("http_code"),
        "last_verify_reason": result.get("reason", ""),
        "last_verify_is_down": bool(result.get("is_down")),
        "last_verify_method": result.get("method", ""),
        "last_verified_by": actor_email,
        "updated_at": now_iso,
    }
    status_changed = False
    if result.get("is_down") and tk.get("status") in ("submitted", "in_progress", "needs_retry"):
        updates["status"] = "taken_down"
        updates["completed_at"] = now_iso
        prev_notes = (tk.get("notes") or "").strip()
        auto_note = f"[AUTO-VERIFY {now_iso[:19]}Z] Status di-set ke Berhasil Ditakedown otomatis — {result.get('reason', '')}"
        updates["notes"] = f"{auto_note}\n{prev_notes}" if prev_notes else auto_note
        status_changed = True
    await db.takedowns.update_one({"id": tk["id"]}, {"$set": updates})
    doc = await db.takedowns.find_one({"id": tk["id"]}, {"_id": 0})
    if not doc:
        # Concurrent delete — fall back to merged in-memory view so batch stays consistent
        doc = {**tk, **updates}
        doc.pop("_id", None)
    enriched = _tk_enrich(doc)
    enriched["_status_auto_changed"] = status_changed
    return enriched


@api.post("/takedowns/verify-batch")
async def verify_takedowns_batch(
    limit: int = 30,
    user: dict = Depends(require_roles("super_admin", "analyst")),
):
    """Batch-verify all takedowns with pending statuses. Auto-flip to taken_down
    where URL is confirmed inaccessible. Skips draft & resolved."""
    limit = max(1, min(int(limit), 100))
    pending = await db.takedowns.find(
        {"status": {"$in": ["submitted", "in_progress", "needs_retry"]}},
        {"_id": 0},
    ).sort("created_at", 1).to_list(limit)

    if not pending:
        return {"checked": 0, "auto_taken_down": 0, "still_online": 0, "results": []}

    sem = asyncio.Semaphore(6)

    async def _one(tk):
        async with sem:
            r = await probe_url(tk["content_url"])
            updated = await _apply_verify_result(tk, r, user["email"])
            return {
                "id": tk["id"],
                "report_number": tk.get("report_number"),
                "url": tk["content_url"],
                "http_code": r["http_code"],
                "reason": r["reason"],
                "is_down": r["is_down"],
                "new_status": updated["status"],
                "auto_taken_down": updated.get("_status_auto_changed", False),
            }

    results = await asyncio.gather(*[_one(t) for t in pending])
    return {
        "checked": len(results),
        "auto_taken_down": sum(1 for r in results if r["auto_taken_down"]),
        "still_online": sum(1 for r in results if not r["is_down"]),
        "results": results,
    }


@api.post("/takedowns/{tk_id}/verify")
async def verify_single_takedown(
    tk_id: str,
    user: dict = Depends(require_roles("super_admin", "analyst")),
):
    """Verify one takedown's URL. Auto-flip status if inaccessible."""
    tk = await db.takedowns.find_one({"id": tk_id}, {"_id": 0})
    if not tk:
        raise HTTPException(status_code=404, detail="Takedown not found")
    result = await probe_url(tk["content_url"])
    updated = await _apply_verify_result(tk, result, user["email"])
    return {
        "takedown": updated,
        "probe": result,
        "auto_taken_down": updated.get("_status_auto_changed", False),
    }



@api.get("/takedowns/template")
async def takedowns_csv_template(_user: dict = Depends(get_current_user)):
    """Return a CSV template for bulk upload."""
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(TAKEDOWN_CSV_HEADERS)
    for row in TAKEDOWN_SAMPLE_ROWS:
        writer.writerow(row)
    return FastAPIResponse(
        content=output.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="ceid-takedowns-template.csv"'},
    )


@api.get("/takedowns/template-xlsx")
async def takedowns_xlsx_template(_user: dict = Depends(get_current_user)):
    """Return an XLSX template for bulk upload."""
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Font, PatternFill, Alignment
    except ImportError:
        raise HTTPException(status_code=500, detail="openpyxl not installed")
    wb = Workbook()
    ws = wb.active
    ws.title = "Takedowns"
    # Header row styling
    header_font = Font(bold=True, color="FFFFFF")
    header_fill = PatternFill(start_color="0F172A", end_color="0F172A", fill_type="solid")
    for col_idx, h in enumerate(TAKEDOWN_CSV_HEADERS, 1):
        cell = ws.cell(row=1, column=col_idx, value=h)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal="left", vertical="center")
    # Sample rows
    for row_idx, row in enumerate(TAKEDOWN_SAMPLE_ROWS, 2):
        for col_idx, val in enumerate(row, 1):
            ws.cell(row=row_idx, column=col_idx, value=val)
    # Column widths
    widths = [20, 14, 20, 45, 18, 14, 40, 30]
    for col_idx, w in enumerate(widths, 1):
        ws.column_dimensions[chr(64 + col_idx)].width = w
    ws.freeze_panes = "A2"
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return FastAPIResponse(
        content=buf.getvalue(),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="ceid-takedowns-template.xlsx"'},
    )


@api.post("/takedowns/import")
async def import_takedowns(
    file: UploadFile = File(...),
    dry_run: bool = Form(False),
    user: dict = Depends(require_roles("super_admin", "analyst")),
):
    """Bulk import takedowns from CSV or XLSX. If dry_run=true, only validate."""
    filename_lower = (file.filename or "").lower()
    if not (filename_lower.endswith(".csv") or filename_lower.endswith(".xlsx")):
        raise HTTPException(status_code=400, detail="File harus berformat .csv atau .xlsx")
    raw = await file.read()
    if len(raw) > 10 * 1024 * 1024:  # 10MB for xlsx
        raise HTTPException(status_code=413, detail="File melebihi 10MB")
    if len(raw) == 0:
        raise HTTPException(status_code=400, detail="File kosong")

    is_xlsx = filename_lower.endswith(".xlsx")

    if is_xlsx:
        fieldnames, raw_rows = _parse_xlsx(raw)
    else:
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            try:
                text = raw.decode("latin-1")
            except Exception:
                raise HTTPException(status_code=400, detail="Encoding file tidak didukung (gunakan UTF-8)")
        reader = csv.DictReader(io.StringIO(text))
        fieldnames = reader.fieldnames or []
        raw_rows = list(reader)

    if not fieldnames:
        raise HTTPException(status_code=400, detail="File tidak memiliki header")

    required = {"reporter", "platform", "category", "content_url"}
    header_set = {h.strip() for h in fieldnames if h}
    missing = required - header_set
    if missing:
        raise HTTPException(
            status_code=400,
            detail=f"Kolom wajib hilang: {', '.join(sorted(missing))}. Wajib: {', '.join(sorted(required))}"
        )

    errors = []
    valid_docs = []
    now_iso = now_utc().isoformat()

    for row_idx, raw_row in enumerate(raw_rows, start=2):
        row = {(k.strip() if k else ""): (str(v).strip() if v is not None else "")
               for k, v in raw_row.items() if k}
        row_errors = []

        reporter = row.get("reporter", "")
        platform = row.get("platform", "")
        category = row.get("category", "")
        content_url = row.get("content_url", "")
        komdigi_ticket = row.get("komdigi_ticket", "")
        status = row.get("status", "draft") or "draft"
        description = row.get("description", "")
        notes = row.get("notes", "")

        if not reporter:
            row_errors.append("reporter wajib diisi")
        if not platform:
            row_errors.append("platform wajib diisi")
        elif platform not in TAKEDOWN_PLATFORMS:
            row_errors.append(f"platform '{platform}' tidak dikenal")
        if not category:
            row_errors.append("category wajib diisi")
        elif category not in TAKEDOWN_CATEGORIES:
            row_errors.append(f"category '{category}' tidak valid")
        if not content_url:
            row_errors.append("content_url wajib diisi")
        elif not (content_url.startswith("http://") or content_url.startswith("https://")):
            row_errors.append("content_url harus dimulai dengan http:// atau https://")
        if status not in TAKEDOWN_STATUSES:
            row_errors.append(f"status '{status}' tidak valid")

        if row_errors:
            errors.append({"row": row_idx, "reporter": reporter, "url": content_url, "errors": row_errors})
            continue

        valid_docs.append({
            "id": str(uuid.uuid4()),
            "report_number": None,
            "reporter": reporter,
            "platform": platform,
            "category": category,
            "content_url": content_url,
            "komdigi_ticket": komdigi_ticket,
            "description": description,
            "notes": notes,
            "status": status,
            "submitted_at": now_iso if status != "draft" else None,
            "completed_at": now_iso if status in ("taken_down", "rejected") else None,
            "created_at": now_iso,
            "updated_at": now_iso,
            "created_by": user["email"],
        })

    if not valid_docs and not errors:
        raise HTTPException(status_code=400, detail="Tidak ada baris data yang ditemukan")

    created = 0
    if valid_docs and not dry_run:
        prefix = f"TD-{now_utc().strftime('%Y%m%d')}-"
        existing = await db.takedowns.count_documents({"report_number": {"$regex": f"^{prefix}"}})
        for i, doc in enumerate(valid_docs):
            doc["report_number"] = f"{prefix}{existing + i + 1:03d}"
        await db.takedowns.insert_many(valid_docs)
        created = len(valid_docs)

    return {
        "created": created,
        "valid_count": len(valid_docs),
        "skipped": len(errors),
        "errors": errors[:50],
        "total_errors": len(errors),
        "dry_run": dry_run,
        "file_type": "xlsx" if is_xlsx else "csv",
    }


@api.get("/takedowns/{tk_id}")
async def get_takedown(tk_id: str, _user: dict = Depends(get_current_user)):
    doc = await db.takedowns.find_one({"id": tk_id}, {"_id": 0})
    if not doc:
        raise HTTPException(status_code=404, detail="Takedown not found")
    return _tk_enrich(doc)


@api.post("/takedowns")
async def create_takedown(body: TakedownInput, user: dict = Depends(require_roles("super_admin", "analyst"))):
    if body.status not in TAKEDOWN_STATUSES:
        raise HTTPException(status_code=400, detail="Invalid status")
    if body.category not in TAKEDOWN_CATEGORIES:
        raise HTTPException(status_code=400, detail="Invalid category")
    doc = body.model_dump()
    doc["id"] = str(uuid.uuid4())
    doc["report_number"] = await _next_report_number()
    ts = now_utc().isoformat()
    doc["created_at"] = ts
    doc["updated_at"] = ts
    doc["created_by"] = user["email"]
    doc["submitted_at"] = ts if body.status != "draft" else None
    doc["completed_at"] = ts if body.status in ("taken_down", "rejected") else None
    await db.takedowns.insert_one(doc)
    return _tk_enrich(doc)


@api.put("/takedowns/{tk_id}")
async def update_takedown(tk_id: str, body: TakedownUpdate, _user: dict = Depends(require_roles("super_admin", "analyst"))):
    updates = {k: v for k, v in body.model_dump().items() if v is not None}
    if not updates:
        raise HTTPException(status_code=400, detail="No fields to update")
    if "status" in updates and updates["status"] not in TAKEDOWN_STATUSES:
        raise HTTPException(status_code=400, detail="Invalid status")
    if "category" in updates and updates["category"] not in TAKEDOWN_CATEGORIES:
        raise HTTPException(status_code=400, detail="Invalid category")
    existing = await db.takedowns.find_one({"id": tk_id})
    if not existing:
        raise HTTPException(status_code=404, detail="Takedown not found")

    # Auto-manage submitted_at / completed_at based on status transition
    if "status" in updates:
        new_status = updates["status"]
        old_status = existing.get("status")
        if new_status != old_status:
            if new_status != "draft" and not existing.get("submitted_at"):
                updates["submitted_at"] = now_utc().isoformat()
            if new_status in ("taken_down", "rejected"):
                updates["completed_at"] = now_utc().isoformat()
            elif new_status in ("submitted", "in_progress", "needs_retry", "draft"):
                # Re-open: clear completed_at
                updates["completed_at"] = None

    updates["updated_at"] = now_utc().isoformat()
    await db.takedowns.update_one({"id": tk_id}, {"$set": updates})
    doc = await db.takedowns.find_one({"id": tk_id}, {"_id": 0})
    return _tk_enrich(doc)


@api.delete("/takedowns/{tk_id}")
async def delete_takedown(tk_id: str, _user: dict = Depends(require_roles("super_admin", "analyst"))):
    result = await db.takedowns.delete_one({"id": tk_id})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Takedown not found")
    return {"ok": True}


@api.get("/reference/options")
async def reference_options():
    return {
        "categories": ["Phishing", "Malware", "Ransomware", "Penipuan Online",
                       "Hoaks", "Judi Online", "Kebocoran Data", "Cyber Bullying"],
        "severities": ["Critical", "High", "Medium", "Low"],
        "platforms": ["WhatsApp", "Instagram", "Facebook", "Email", "Website", "Telegram", "TikTok", "SMS"],
        "statuses": ["new", "investigating", "analysis", "resolved"],
        "takedown_statuses": TAKEDOWN_STATUSES,
        "takedown_categories": TAKEDOWN_CATEGORIES,
        "takedown_platforms": TAKEDOWN_PLATFORMS,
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
    """Seed the primary super_admin (from env) if it doesn't already exist.
    SEC-002: We do NOT reset passwords on restart, and we do NOT hard-seed
    analyst/executive accounts. Additional users should be created via the
    registration flow and promoted by an admin via POST /api/users/{id}/role.
    Demo seeding (analyst/executive test accounts) is opt-in via SEED_DEMO_USERS=true
    for local development only.
    """
    # Primary admin
    if not await db.users.find_one({"email": ADMIN_EMAIL}):
        await db.users.insert_one({
            "id": str(uuid.uuid4()),
            "email": ADMIN_EMAIL,
            "name": "Super Admin",
            "role": "super_admin",
            "password_hash": hash_password(ADMIN_PASSWORD),
            "created_at": now_utc().isoformat(),
        })
        logger.info(f"Seeded primary admin: {ADMIN_EMAIL}")

    # Demo users (opt-in — dev/testing only)
    if os.environ.get("SEED_DEMO_USERS", "false").lower() != "true":
        return
    demo_users = [
        {"email": "analyst@ceid.id", "password": "Analyst@2026", "name": "Analyst Utama", "role": "analyst"},
        {"email": "executive@ceid.id", "password": "Executive@2026", "name": "Pimpinan CEID", "role": "executive"},
    ]
    for u in demo_users:
        if not await db.users.find_one({"email": u["email"]}):
            await db.users.insert_one({
                "id": str(uuid.uuid4()),
                "email": u["email"],
                "name": u["name"],
                "role": u["role"],
                "password_hash": hash_password(u["password"]),
                "created_at": now_utc().isoformat(),
            })
            logger.info(f"Seeded demo user: {u['email']}")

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

async def seed_takedowns():
    count = await db.takedowns.count_documents({})
    if count >= 40:
        return
    await db.takedowns.delete_many({})

    reporters = ["Siber Polda Metro", "Siber Polda Jabar", "Siber Polda Jatim",
                 "Direktorat Siber Bareskrim", "CSIRT-ID", "Reporter Independen"]
    url_templates = {
        "Judi Online": "https://slotgacor{n}.win",
        "Pornografi": "https://xxxsite{n}.net",
        "Penipuan": "https://tokopedia-promo{n}.co",
        "Hoaks": "https://viral-news{n}.com",
        "SARA": "https://post.example/sara-{n}",
        "Radikalisme": "https://post.example/radikal-{n}",
        "Kekerasan Anak": "https://tiktok.com/@user{n}/video/{n}",
        "Pelanggaran HKI": "https://tokopedia.com/produk-palsu-{n}",
        "Konten Ilegal Lainnya": "https://post.example/ilegal-{n}",
    }
    STATUS_WEIGHTS_TK = [1, 3, 5, 6, 2, 2]  # draft/submitted/in_progress/taken_down/rejected/needs_retry

    docs = []
    for i in range(1, 65):
        cat = random.choice(TAKEDOWN_CATEGORIES)
        plat = random.choice(TAKEDOWN_PLATFORMS)
        status = random.choices(TAKEDOWN_STATUSES, weights=STATUS_WEIGHTS_TK)[0]

        days_ago_created = random.choices(range(30), weights=[max(30 - x, 1) for x in range(30)])[0]
        created_dt = now_utc() - timedelta(days=days_ago_created, hours=random.randint(0, 23))
        created_iso = created_dt.isoformat()
        report_no = f"TD-{created_dt.strftime('%Y%m%d')}-{i:03d}"

        submitted_at = None
        completed_at = None
        if status != "draft":
            submitted_at = (created_dt + timedelta(hours=random.randint(1, 12))).isoformat()
        if status in ("taken_down", "rejected"):
            # Completion between 1-14 days after submission
            comp_dt = datetime.fromisoformat(submitted_at) + timedelta(days=random.randint(1, 14), hours=random.randint(0, 23))
            comp_dt = min(comp_dt, now_utc())
            completed_at = comp_dt.isoformat()

        docs.append({
            "id": str(uuid.uuid4()),
            "report_number": report_no,
            "reporter": random.choice(reporters),
            "platform": plat,
            "category": cat,
            "content_url": url_templates.get(cat, "https://example.com/{n}").replace("{n}", str(random.randint(1000, 9999))),
            "komdigi_ticket": f"KMDG-{random.randint(10000, 99999)}" if status != "draft" else "",
            "description": f"Konten {cat.lower()} teridentifikasi di platform {plat} — perlu tindakan pemblokiran.",
            "status": status,
            "notes": "" if status != "rejected" else "Komdigi menolak: bukti tidak mencukupi.",
            "submitted_at": submitted_at,
            "completed_at": completed_at,
            "created_at": created_iso,
            "updated_at": created_iso,
            "created_by": "system-seed",
        })
    await db.takedowns.insert_many(docs)
    logger.info(f"Seeded {len(docs)} takedowns")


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
    await db.takedowns.create_index("id")
    await db.takedowns.create_index("status")
    await db.takedowns.create_index("platform")
    await db.takedowns.create_index("created_at")

@app.on_event("startup")
async def startup():
    await create_indexes()
    await seed_users()
    await seed_threats()
    await seed_takedowns()
    logger.info("CEID startup complete")

@app.on_event("shutdown")
async def shutdown():
    client.close()

@api.get("/")
async def root():
    return {"app": "CEID", "status": "online"}

app.include_router(api)

# CORS: never allow wildcard origins together with credentials.
_cors_origins_raw = os.environ.get('CORS_ORIGINS', '*')
_cors_origins = [o.strip() for o in _cors_origins_raw.split(',') if o.strip()]
if _cors_origins == ["*"]:
    # Wildcard with credentials is rejected by browsers and unsafe.
    app.add_middleware(
        CORSMiddleware,
        allow_credentials=False,
        allow_origins=["*"],
        allow_methods=["*"],
        allow_headers=["*"],
    )
else:
    app.add_middleware(
        CORSMiddleware,
        allow_credentials=True,
        allow_origins=_cors_origins,
        allow_methods=["*"],
        allow_headers=["*"],
    )
