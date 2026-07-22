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

from fastapi import FastAPI, APIRouter, HTTPException, Depends, Request, Response, Query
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
    return doc

@api.put("/threats/{threat_id}")
async def update_threat(threat_id: str, body: ThreatUpdate, _user: dict = Depends(require_roles("super_admin", "analyst"))):
    updates = {k: v for k, v in body.model_dump().items() if v is not None}
    if not updates:
        raise HTTPException(status_code=400, detail="No fields to update")
    result = await db.threats.update_one({"id": threat_id}, {"$set": updates})
    if result.matched_count == 0:
        raise HTTPException(status_code=404, detail="Threat not found")
    doc = await db.threats.find_one({"id": threat_id}, {"_id": 0})
    return doc

@api.delete("/threats/{threat_id}")
async def delete_threat(threat_id: str, _user: dict = Depends(require_roles("super_admin", "analyst"))):
    result = await db.threats.delete_one({"id": threat_id})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Threat not found")
    return {"ok": True}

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
