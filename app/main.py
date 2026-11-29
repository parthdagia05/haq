import logging
import statistics

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import config, db, dialog, grievance, speech

logging.basicConfig(level=logging.INFO)
app = FastAPI(title="HAQ: voice line for wage rights", version="0.2.0")
app.mount("/static", StaticFiles(directory=config.STATIC_DIR), name="static")
db.conn()  # create + seed on boot

PERSONAS = [
    {"phone": db.DEMO_PHONE, "label": "Sukhdev, 52 · unpaid pond work"},
    {"phone": "9876500003", "label": "Kamla · money stuck at Centre"},
    {"phone": "9000000000", "label": "New caller"},
]


@app.get("/")
def home():
    return FileResponse(config.STATIC_DIR / "index.html")


@app.get("/ops")
def ops():
    return FileResponse(config.STATIC_DIR / "ops.html")


@app.get("/story")
def story():
    """Optional full-screen title cards used when recording the demo video (kept out of the repo)."""
    p = config.STATIC_DIR / "story.html"
    if not p.exists():
        raise HTTPException(404, "story cards are not part of this build")
    return FileResponse(p)


@app.get("/healthz")
def health():
    return {"ok": True}


@app.get("/api/config")
def get_config():
    caps = config.capabilities()
    if config.SARVAM_API_KEY and not speech.sarvam_available():
        caps.update(stt="browser", tts="browser")  # daily budget used up: browser speech
    return {**caps, "personas": PERSONAS, "today": config.today().isoformat()}


class StartReq(BaseModel):
    phone: str = db.DEMO_PHONE


@app.post("/api/call/start")
def start_call(req: StartReq):
    phone = "".join(c for c in req.phone if c.isdigit())[-10:] or db.DEMO_PHONE
    call = dialog.new_call(phone)
    return call.start()


@app.post("/api/call/{sid}/turn")
async def call_turn(sid: str, text: str = Form(""), dtmf: str = Form(""), confidence: float | None = Form(None),
                    language: str | None = Form(None), stt_mode: str = Form(""),
                    audio: UploadFile | None = File(None)):
    call = dialog.SESSIONS.get(sid)
    if not call:
        raise HTTPException(404, "call not found (server restarted?). Start a new call")
    wav = await audio.read() if audio else None
    stt = None
    if wav and not text and not dtmf and stt_mode != "browser":
        stt = await speech.transcribe(wav)
        if stt:
            text, language, confidence = stt["text"], stt["language"], None
        elif config.SARVAM_API_KEY:
            # Sarvam unreachable or out of daily budget: ask the client to switch to browser
            # speech and listen again. This must not count as the caller being misheard.
            return {"stt_failed": True, "session": sid, "state": call.state}
    out = call.turn(text=text, dtmf=dtmf, confidence=confidence, language=language, audio=wav)
    out["heard"] = text
    out["stt"] = "sarvam" if stt else ("browser" if text else None)
    return out


@app.get("/api/call/{sid}/transcript")
def transcript(sid: str):
    call = dialog.SESSIONS.get(sid)
    if not call:
        raise HTTPException(404)
    return {"transcript": call.transcript, "state": call.state}


@app.get("/api/tts")
async def tts(text: str, lang: str = "hi-IN"):
    audio = await speech.synthesize(text, lang)
    if not audio:
        return Response(status_code=204)  # client falls back to browser speechSynthesis
    return Response(audio, media_type="audio/wav")


# ---------- operations dashboard ----------

@app.get("/api/grievances")
def list_grievances():
    return db.q("SELECT g.ref, g.channel_ref, g.phone, g.block_en, g.stage, g.stage_level, g.authority, g.channel, "
                "g.wages_owed, g.compensation, g.days_late, g.status, g.created_at, g.updated_at, "
                "w.name_en, w.jobcard FROM grievances g JOIN workers w ON w.id=g.worker_id ORDER BY g.id DESC")


@app.get("/api/grievances/{ref}")
def get_grievance(ref: str):
    rows = db.q("SELECT * FROM grievances WHERE ref=?", (ref,))
    if not rows:
        raise HTTPException(404)
    return rows[0]


class StatusReq(BaseModel):
    status: str


@app.post("/api/grievances/{ref}/status")
def update_status(ref: str, req: StatusReq):
    if req.status not in grievance.STATUS:
        raise HTTPException(400, f"status must be one of {list(grievance.STATUS)}")
    grievance.set_status(ref, req.status)
    return {"ok": True}


@app.get("/api/escalations")
def escalations():
    return db.q("SELECT * FROM escalations ORDER BY id DESC")


@app.post("/api/escalations/{eid}/resolve")
def resolve(eid: int):
    db.x("UPDATE escalations SET status='called_back' WHERE id=?", (eid,))
    return {"ok": True}


@app.get("/api/recordings/{name}")
def recording(name: str):
    p = (config.DATA_DIR / "recordings" / name).resolve()
    if p.parent != (config.DATA_DIR / "recordings").resolve() or not p.exists():
        raise HTTPException(404)
    return FileResponse(p, media_type="audio/wav")


@app.get("/api/sms")
def sms(phone: str | None = None):
    if phone:
        return db.q("SELECT * FROM sms WHERE phone=? ORDER BY id DESC", (phone,))
    return db.q("SELECT * FROM sms ORDER BY id DESC LIMIT 50")


@app.get("/api/map")
def failure_map():
    """Anonymised: only block, issue type, stuck level, delay and amount bucket are ever stored."""
    events = db.q("SELECT * FROM map_events")
    out = []
    for b_en, b_hi, lat, lon, _ in db.BLOCKS:
        ev = [e for e in events if e["block_en"] == b_en]
        levels = {lv: sum(1 for e in ev if e["stage_level"] == lv) for lv in ("panchayat", "state", "centre", "bank")}
        out.append({
            "block": b_en, "block_hi": b_hi, "lat": lat, "lon": lon, "cases": len(ev),
            "from_calls": sum(1 for e in ev if e["source"] == "call"),
            "median_days_late": statistics.median([e["days_late"] for e in ev]) if ev else 0,
            "levels": levels,
            "worst_level": max(levels, key=levels.get) if ev else None,
        })
    total = len(events)
    return {"blocks": out, "total": total,
            "grievances": db.q("SELECT COUNT(*) n FROM grievances")[0]["n"],
            "escalations_open": db.q("SELECT COUNT(*) n FROM escalations WHERE status='open'")[0]["n"],
            "note": "Seed events are synthetic; events with source='call' come from HAQ calls."}


@app.post("/api/demo/reset")
def demo_reset():
    """Clear call-generated data so a demo can be recorded again from a clean state."""
    for t in ("grievances", "escalations", "sms"):
        db.x(f"DELETE FROM {t}")
    db.x("DELETE FROM map_events WHERE source='call'")
    dialog.SESSIONS.clear()
    return {"ok": True}
