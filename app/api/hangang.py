"""Opt-in Hangang tickets, isolated from Afterparty records."""
import io
import re
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime

import qrcode
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, StrictBool, Field

from app.api.buddy_matching import load_buddy_data
from app.auth.dependencies import User, get_current_user
from app.config import BASE_DIR, DATA_DIR

router = APIRouter(tags=["hangang"])
DB_PATH = DATA_DIR / "hangang.sqlite3"
templates = Jinja2Templates(directory=str(BASE_DIR / "app/templates"))


@contextmanager
def database():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(DB_PATH, timeout=15)
    connection.row_factory = sqlite3.Row
    try:
        connection.execute("PRAGMA journal_mode=WAL")
        connection.execute("CREATE TABLE IF NOT EXISTS registrations (name_key TEXT PRIMARY KEY, name TEXT NOT NULL, korean_buddy TEXT NOT NULL, vegetarian INTEGER NOT NULL, token TEXT UNIQUE NOT NULL, submitted_at TEXT NOT NULL, checked_in_at TEXT, checked_in_by TEXT)")
        connection.execute("CREATE TABLE IF NOT EXISTS audit (at TEXT, action TEXT, name TEXT, actor TEXT)")
        yield connection
        connection.commit()
    finally:
        connection.close()


def source_roster():
    roster = {}
    for member, buddies in load_buddy_data().items():
        for buddy in buddies:
            name = str(buddy.get("name", "")).strip()
            if name and buddy.get("matched_group") == "7조":
                roster.setdefault(name.casefold(), {"name": name, "korean_buddy": member})
    return roster


def english_member_name(name):
    """Prefer the saved English name; otherwise display a romanized Korean name."""
    if not name:
        return "Not assigned yet"
    from app.api.kubammunity import get_english_name_from_profile
    clean = re.sub(r"(?:\(\d{2}\)|\d{2})$", "", name).strip()
    saved = get_english_name_from_profile(clean)
    if saved and not re.search(r"[가-힣]", saved):
        return saved
    initials = ('g','kk','n','d','tt','r','m','b','pp','s','ss','','j','jj','ch','k','t','p','h')
    vowels = ('a','ae','ya','yae','eo','e','yeo','ye','o','wa','wae','oe','yo','u','wo','we','wi','yu','eu','ui','i')
    finals = ('','k','k','k','n','n','n','t','l','k','m','p','l','l','p','l','m','p','p','t','t','ng','t','t','k','t','p','t')
    syllables = []
    for char in clean:
        value = ord(char) - 0xAC00
        if 0 <= value < 11172:
            syllables.append(initials[value//588] + vowels[(value%588)//28] + finals[value%28])
        else:
            syllables.append(char)
    surname = {'김':'Kim','이':'Lee','박':'Park','최':'Choi','정':'Jung','강':'Kang','송':'Song','오':'Oh','유':'Yoo','황':'Hwang','손':'Son','나':'Na'}.get(clean[:1], syllables[0].title() if syllables else '')
    return surname + (' ' + '-'.join(syllables[1:]).title() if len(syllables)>1 else '')


def staff_allowed(user):
    return bool(user and not user.is_buddy and (user.is_admin or (user.group == "7조" and (user.is_member or user.is_leader or user.is_deputy))))


def require_staff(user: User = Depends(get_current_user)):
    if not staff_allowed(user):
        raise HTTPException(403, "7조 한국인 조원·조장·부장 또는 관리자만 이용할 수 있습니다.")
    return user


def ticket_payload(row):
    return {**dict(row), "korean_buddy_en": english_member_name(row["korean_buddy"]), "vegetarian": bool(row["vegetarian"]), "checked_in": bool(row["checked_in_at"])}


@router.get("/hangang")
@router.get("/hangang/ticket/{token}")
def page(request: Request, token: str = "", user: User = Depends(get_current_user)):
    return templates.TemplateResponse("hangang.html", {"request": request, "staff": False, "token": token})


@router.get("/hangang/manage")
def management_page(request: Request, user: User = Depends(require_staff)):
    return templates.TemplateResponse("hangang.html", {"request": request, "staff": True, "token": ""})


@router.get("/api/hangang/members")
def members():
    names = sorted({x["korean_buddy"] for x in source_roster().values()})
    return {"members": [{"value": n, "label": english_member_name(n)} for n in names]}


@router.get("/api/hangang/search")
def search(q: str = Query("", max_length=150)):
    query = q.strip().casefold()
    names = [x for x in source_roster().values() if query and query in x["name"].casefold()]
    names.sort(key=lambda x: (not x["name"].casefold().startswith(query), x["name"].casefold()))
    return {"results": names[:20]}


@router.get("/api/hangang/lookup")
def lookup(name: str = Query(..., min_length=1, max_length=150)):
    key = name.strip().casefold()
    source = source_roster().get(key)
    with database() as db:
        row = db.execute("SELECT * FROM registrations WHERE name_key=?", (key,)).fetchone()
    source = source or {"name": row["name"] if row else name.strip(), "korean_buddy": row["korean_buddy"] if row else ""}
    return {**source, "unlisted": key not in source_roster(), "korean_buddy_en": english_member_name(source["korean_buddy"]), "registration": ticket_payload(row) if row else None}


class Registration(BaseModel):
    name: str = Field(min_length=1, max_length=150)
    korean_buddy: str = Field(default="", max_length=100)
    vegetarian: StrictBool
    agreed: StrictBool


@router.post("/api/hangang/register")
def register(body: Registration):
    name = body.name.strip()
    source = source_roster().get(name.casefold())
    if not name or not body.agreed:
        raise HTTPException(400, "Please select your name and agree to the event details.")
    if not source:
        allowed_members = {x["korean_buddy"] for x in source_roster().values()}
        if body.korean_buddy and body.korean_buddy not in allowed_members:
            raise HTTPException(400, "Please choose a Korean buddy from the list.")
        source = {"name": name, "korean_buddy": body.korean_buddy}
    key = source["name"].casefold()
    with database() as db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("INSERT INTO registrations (name_key,name,korean_buddy,vegetarian,token,submitted_at) VALUES (?,?,?,?,?,?) ON CONFLICT(name_key) DO UPDATE SET vegetarian=excluded.vegetarian,korean_buddy=excluded.korean_buddy", (key, source["name"], source["korean_buddy"], body.vegetarian, str(uuid.uuid4()), datetime.now().isoformat(timespec="seconds")))
        row = db.execute("SELECT * FROM registrations WHERE name_key=?", (key,)).fetchone()
        db.execute("INSERT INTO audit VALUES (?,?,?,?)", (datetime.now().isoformat(), "register", source["name"], source["name"]))
    return ticket_payload(row)


class Cancellation(BaseModel):
    name: str
    confirmation_name: str


@router.post("/api/hangang/cancel")
def cancel(body: Cancellation):
    key = body.name.strip().casefold()
    if body.confirmation_name.strip().casefold() != key:
        raise HTTPException(400, "Type your full name again to cancel.")
    with database() as db:
        db.execute("DELETE FROM registrations WHERE name_key=?", (key,))
        db.execute("INSERT INTO audit VALUES (?,?,?,?)", (datetime.now().isoformat(), "cancel", body.name, body.confirmation_name))
    return {"success": True}


@router.get("/api/hangang/ticket/{token}")
def ticket(token: str):
    with database() as db:
        row = db.execute("SELECT * FROM registrations WHERE token=?", (token,)).fetchone()
    if not row:
        raise HTTPException(404, "This QR is invalid or the registration was cancelled.")
    return ticket_payload(row)


@router.get("/api/hangang/qr/{token}")
def qr(token: str, request: Request):
    ticket(token)
    image = qrcode.make(str(request.base_url).rstrip("/") + "/hangang/ticket/" + token)
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    buffer.seek(0)
    return StreamingResponse(buffer, media_type="image/png", headers={"Cache-Control": "no-store"})


@router.get("/api/hangang/roster")
def roster(user: User = Depends(require_staff)):
    with database() as db:
        entries = [ticket_payload(row) for row in db.execute("SELECT * FROM registrations")]
    current = source_roster()
    for entry in entries:
        entry["korean_buddy"] = current.get(entry["name_key"], entry)["korean_buddy"]
    entries.sort(key=lambda x: (x["korean_buddy"], x["name"].casefold()))
    return {"tickets": entries, "stats": {"submitted": len(entries), "vegetarian": sum(x["vegetarian"] for x in entries), "checked_in": sum(x["checked_in"] for x in entries), "total_won": len(entries) * 15000}}


@router.post("/api/hangang/checkin/{token}")
def checkin(token: str, user: User = Depends(require_staff)):
    with database() as db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT * FROM registrations WHERE token=?", (token,)).fetchone()
        if not row:
            raise HTTPException(404, "Invalid or cancelled QR.")
        already = bool(row["checked_in_at"])
        if not already:
            db.execute("UPDATE registrations SET checked_in_at=?,checked_in_by=? WHERE token=?", (datetime.now().isoformat(timespec="seconds"), user.name, token))
            db.execute("INSERT INTO audit VALUES (?,?,?,?)", (datetime.now().isoformat(), "checkin", row["name"], user.name))
        row = db.execute("SELECT * FROM registrations WHERE token=?", (token,)).fetchone()
    return {**ticket_payload(row), "already_checked_in": already}
