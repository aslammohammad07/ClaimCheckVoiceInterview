import io
from pathlib import Path

from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import db, engine, limits, speech
from .parser import extract_claims, extract_text
from .scoring import rank_claims

app = FastAPI(title="ClaimCheck - Resume Interview Simulator")
db.init_db()  # creates claimcheck.db and its tables on first run


class StartRequest(BaseModel):
    claims: list[dict]
    persona: str = "friendly"
    depth: str = "standard"


class AnswerRequest(BaseModel):
    answer: str
    speech: dict | None = None  # timing metrics from /transcribe, when spoken


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/options")
def options():
    """Everything the UI needs to draw the setup screen."""
    return {
        "personas": [{"id": k, "info": engine.PERSONA_INFO[k]} for k in engine.PERSONAS],
        "depths": [{"id": k, "label": v["label"], "info": v["info"], "turns": v["turns"]}
                   for k, v in engine.DEPTH_PRESETS.items()],
    }


@app.post("/resume", dependencies=[Depends(limits.check_rate)])
async def upload_resume(file: UploadFile = File(...)):
    if not (file.filename or "").lower().endswith(".pdf"):
        raise HTTPException(400, "Please upload a PDF resume.")
    data = await file.read(limits.MAX_RESUME_BYTES + 1)
    if len(data) > limits.MAX_RESUME_BYTES:
        raise HTTPException(413, "This PDF is too large (limit 5 MB).")
    try:
        text = extract_text(io.BytesIO(data), max_pages=limits.MAX_PDF_PAGES)
    except Exception:
        raise HTTPException(422, "Could not open this PDF. Is it a valid, unlocked PDF?")
    if len(text.strip()) < 50:
        raise HTTPException(
            422, "Could not read text from this PDF (it may be a scanned image)."
        )
    try:
        claims = extract_claims(text)
    except RuntimeError as e:
        raise HTTPException(500, str(e))
    return {"claims": rank_claims(claims)}


@app.post("/session/start", dependencies=[Depends(limits.check_rate)])
def start(req: StartRequest, request: Request):
    claims = limits.clean_claims(req.claims)
    try:
        return engine.start_session(claims, req.persona, req.depth,
                                    owner=limits.client_id(request))
    except ValueError as e:
        raise HTTPException(400, str(e))
    except RuntimeError as e:
        raise HTTPException(500, str(e))


@app.post("/session/{sid}/answer", dependencies=[Depends(limits.check_rate)])
def answer(sid: str, req: AnswerRequest, request: Request):
    _require(sid, request)
    if not req.answer.strip():
        raise HTTPException(400, "Empty answer")
    if len(req.answer) > limits.MAX_ANSWER_CHARS:
        raise HTTPException(413, f"That answer is too long (limit {limits.MAX_ANSWER_CHARS} characters).")
    try:
        return engine.submit_answer(sid, req.answer, req.speech)
    except RuntimeError as e:
        raise HTTPException(500, str(e))


@app.post("/transcribe", dependencies=[Depends(limits.check_rate)])
async def transcribe_audio(request: Request, audio: UploadFile = File(...), session_id: str = Form("")):
    """Turn a recorded answer into text plus pace and pause metrics.
    The text goes back to the browser so the candidate can fix mistakes
    before sending it to /session/{id}/answer."""
    data = await audio.read()
    if len(data) < 1000:
        raise HTTPException(400, "The recording was empty. Hold the mic button and speak.")
    if len(data) > speech.MAX_AUDIO_BYTES:
        raise HTTPException(413, "The recording is too large. Record a shorter answer.")

    # A prompt hint helps Whisper spell tech terms correctly. The filler words at the
    # end nudge it to keep "um" and "uh" instead of silently deleting them, which
    # the filler counter in the report depends on.
    hint = "Umm, let me think, like, hmm... okay, so, you know, uh, I built it."
    s = engine.get_session(session_id) if session_id else None
    if s:
        limits.require_owner(request, s)
    if s and not s["done"]:
        topic = s["queue"][s["idx"]]["text"][:200]
        hint = f"Technical interview answer. Topic: {topic}. " + hint
    try:
        result = await run_in_threadpool(
            speech.transcribe, data, audio.filename or "answer.webm",
            audio.content_type or "audio/webm", hint)
    except RuntimeError as e:
        raise HTTPException(500, str(e))
    if not result["text"]:
        raise HTTPException(422, "No speech was detected. Check your microphone and try again.")
    return {"text": result["text"], "speech": result["metrics"]}


def _require(sid: str, request: Request) -> dict:
    s = engine.get_session(sid)
    if s is None:
        raise HTTPException(404, "Interview not found. It may have been deleted.")
    limits.require_owner(request, s)
    return s


@app.get("/session/{sid}/state")
def session_state(sid: str, request: Request):
    """Lets the website continue an interview after a page refresh or server restart."""
    _require(sid, request)
    return engine.session_state(sid)


@app.get("/session/{sid}/report")
def report(sid: str, request: Request):
    return engine.build_report(_require(sid, request))


@app.post("/session/{sid}/end")
def end(sid: str, request: Request):
    """Finish an interview early and save its report."""
    _require(sid, request)
    return engine.end_session(sid)


@app.get("/sessions")
def sessions(request: Request):
    """Past interviews, newest first, for the History page."""
    if limits.isolate():
        return {"sessions": db.list_sessions(owner=limits.client_id(request), isolate=True)}
    return {"sessions": db.list_sessions()}


@app.delete("/sessions/{sid}")
def delete_session(sid: str, request: Request):
    s = engine.get_session(sid)
    if s is None:
        raise HTTPException(404, "Interview not found.")
    limits.require_owner(request, s)
    if not db.delete_session(sid):
        raise HTTPException(404, "Interview not found.")
    engine.SESSIONS.pop(sid, None)
    return {"deleted": sid}


# ---- Frontend ----
# If you ran `npm run build` in /frontend, serve that site from "/".
# Otherwise fall back to the simple built-in page in app/static.
ROOT = Path(__file__).resolve().parent.parent.parent
DIST = ROOT / "frontend" / "dist"
FALLBACK = Path(__file__).parent / "static"

if DIST.exists():
    app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")

    @app.get("/{path:path}")
    def spa(path: str):
        """Serve real files from dist, otherwise index.html (React Router handles the page)."""
        candidate = (DIST / path).resolve()
        if path and candidate.is_file() and DIST in candidate.parents:
            return FileResponse(candidate)
        return FileResponse(DIST / "index.html")
else:
    app.mount("/", StaticFiles(directory=FALLBACK, html=True), name="static")
