"""Phase 3: saving interviews to a database.

Uses SQLite by default (a single file, no installation). To use PostgreSQL or
another database later, set DATABASE_URL in backend/.env, for example:
    DATABASE_URL=postgresql+psycopg://user:password@localhost/claimcheck
(and pip install the matching driver). Nothing else in the code changes.

What is stored:
  interview_sessions  one row per interview: settings, scores, and the full engine
                      state as JSON, so an interview can continue after a restart
  turns               one row per answered question, for queries and charts

The resume PDF itself is never stored, only the claims extracted from it.
"""
import json
import os
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import (Boolean, Column, DateTime, Float, ForeignKey, Integer,
                        String, Text, create_engine, select)
from sqlalchemy.orm import declarative_base, relationship, sessionmaker

load_dotenv()

BACKEND_DIR = Path(__file__).resolve().parent.parent
DEFAULT_URL = "sqlite:///" + (BACKEND_DIR / "claimcheck.db").as_posix()
DATABASE_URL = os.getenv("DATABASE_URL") or DEFAULT_URL

_connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(DATABASE_URL, connect_args=_connect_args)
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)
Base = declarative_base()


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class InterviewSession(Base):
    __tablename__ = "interview_sessions"

    id = Column(String(16), primary_key=True)
    created_at = Column(DateTime, default=_now, nullable=False)
    updated_at = Column(DateTime, default=_now, onupdate=_now, nullable=False)
    persona = Column(String(20), nullable=False)
    depth = Column(String(20), nullable=False)
    done = Column(Boolean, default=False, nullable=False)
    owner_id = Column(String(64), index=True)   # visitor id (public deployments); null = shared

    # scores, kept in plain columns so the history page and charts are cheap to query
    turns_count = Column(Integer, default=0, nullable=False)
    avg_correctness = Column(Float)
    avg_depth = Column(Float)
    avg_specificity = Column(Float)
    avg_wpm = Column(Float)
    claims_total = Column(Integer, default=0)
    claims_defended = Column(Integer, default=0)
    total_fillers = Column(Integer, default=0)
    total_hedges = Column(Integer, default=0)

    state_json = Column(Text, nullable=False)   # full engine state, to continue later
    report_json = Column(Text)                   # final report, once finished

    turns = relationship("Turn", cascade="all, delete-orphan",
                         order_by="Turn.idx", passive_deletes=False)


class Turn(Base):
    __tablename__ = "turns"

    id = Column(Integer, primary_key=True, autoincrement=True)
    session_id = Column(String(16), ForeignKey("interview_sessions.id"), nullable=False, index=True)
    idx = Column(Integer, nullable=False)
    claim = Column(Text)
    question = Column(Text)
    answer = Column(Text)
    level = Column(Integer)
    correctness = Column(Float)
    depth = Column(Float)
    specificity = Column(Float)
    feedback = Column(Text)
    words = Column(Integer)
    fillers = Column(Integer)
    hedges = Column(Integer)
    # voice only (null for typed answers)
    wpm = Column(Float)
    long_pauses = Column(Integer)
    longest_pause = Column(Float)
    first_word_delay = Column(Float)
    duration = Column(Float)


def init_db() -> None:
    """Create the tables if they do not exist yet."""
    Base.metadata.create_all(engine)
    _add_missing_columns()


def _add_missing_columns() -> None:
    """create_all never alters an existing table, so databases made before
    Phase 4 get the new owner_id column added here."""
    from sqlalchemy import inspect, text
    cols = {c["name"] for c in inspect(engine).get_columns("interview_sessions")}
    if "owner_id" not in cols:
        with engine.begin() as conn:
            conn.execute(text("ALTER TABLE interview_sessions ADD COLUMN owner_id VARCHAR(64)"))
            conn.execute(text("CREATE INDEX IF NOT EXISTS ix_interview_sessions_owner_id "
                              "ON interview_sessions (owner_id)"))


# ---------- helpers ----------

def _iso(dt: datetime | None) -> str | None:
    return dt.replace(tzinfo=timezone.utc).isoformat().replace("+00:00", "Z") if dt else None


def _restore_state(raw: str) -> dict:
    """JSON turns integer dict keys into strings; turn them back."""
    s = json.loads(raw)
    for key in ("best", "max_level"):
        s[key] = {int(k): v for k, v in s.get(key, {}).items()}
    return s


# ---------- save ----------

def save_state(s: dict, report: dict | None = None) -> None:
    """Insert or update the interview and any answers not stored yet.
    `report` is the current report; its numbers go into the summary columns."""
    with SessionLocal() as db:
        row = db.get(InterviewSession, s["id"])
        if row is None:
            row = InterviewSession(
                id=s["id"], persona=s["persona"], depth=s["depth"],
                created_at=_parse_iso(s.get("created_at")) or _now(),
                state_json="{}",
            )
            db.add(row)

        row.done = bool(s["done"])
        row.owner_id = s.get("owner")
        row.state_json = json.dumps(s)
        if report is not None:
            speech = report.get("speech") or {}
            row.turns_count = report["turns"]
            row.avg_correctness = report["avg_correctness"]
            row.avg_depth = report["avg_depth"]
            row.avg_specificity = report["avg_specificity"]
            row.avg_wpm = speech.get("avg_wpm")
            row.claims_total = len(report["claims"])
            row.claims_defended = sum(1 for c in report["claims"] if c["defended"])
            row.total_fillers = report["total_fillers"]
            row.total_hedges = report["total_hedges"]
            row.report_json = json.dumps(report) if s["done"] else None

        have = len(row.turns) if row.id else 0
        for i, t in enumerate(s["turns"]):
            if i < have:
                continue
            sp = t.get("speech") or {}
            row.turns.append(Turn(
                idx=i, claim=t["claim"], question=t["question"], answer=t["answer"],
                level=t.get("level"), correctness=t["eval"]["correctness"],
                depth=t["eval"]["depth"], specificity=t["eval"]["specificity"],
                feedback=t["eval"]["feedback"], words=t["metrics"]["words"],
                fillers=t["metrics"]["fillers"], hedges=t["metrics"]["hedges"],
                wpm=sp.get("wpm"), long_pauses=sp.get("long_pauses"),
                longest_pause=sp.get("longest_pause"),
                first_word_delay=sp.get("first_word_delay"), duration=sp.get("duration"),
            ))
        db.commit()


def _parse_iso(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return dt.astimezone(timezone.utc).replace(tzinfo=None) if dt.tzinfo else dt


# ---------- load ----------

def load_state(sid: str) -> dict | None:
    with SessionLocal() as db:
        row = db.get(InterviewSession, sid)
        return _restore_state(row.state_json) if row else None


def load_report(sid: str) -> dict | None:
    with SessionLocal() as db:
        row = db.get(InterviewSession, sid)
        return json.loads(row.report_json) if row and row.report_json else None


def list_sessions(limit: int = 100, owner: str | None = None, isolate: bool = False) -> list[dict]:
    """Newest first. Interviews with no answers yet are hidden (abandoned setups).
    With isolate=True only this visitor's interviews are returned."""
    with SessionLocal() as db:
        q = select(InterviewSession).where(InterviewSession.turns_count > 0)
        if isolate:
            if not owner:
                return []
            q = q.where(InterviewSession.owner_id == owner)
        rows = db.execute(
            q.order_by(InterviewSession.created_at.desc()).limit(limit)
        ).scalars().all()
        return [{
            "id": r.id, "created_at": _iso(r.created_at), "persona": r.persona,
            "depth": r.depth, "done": r.done, "turns": r.turns_count,
            "avg_correctness": r.avg_correctness, "avg_depth": r.avg_depth,
            "avg_specificity": r.avg_specificity, "avg_wpm": r.avg_wpm,
            "claims_total": r.claims_total, "claims_defended": r.claims_defended,
            "total_fillers": r.total_fillers, "total_hedges": r.total_hedges,
        } for r in rows]


def delete_session(sid: str) -> bool:
    with SessionLocal() as db:
        row = db.get(InterviewSession, sid)
        if row is None:
            return False
        db.delete(row)
        db.commit()
        return True
