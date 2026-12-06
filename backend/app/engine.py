"""The adaptive interview engine.

Flow per turn:
  1. evaluate the candidate's answer (LLM, fixed rubric)
  2. compute delivery metrics (pure Python: fillers, hedges, length)
  3. update the difficulty level and choose the next move (plain rules)
  4. ask the LLM to phrase the next question for that move and level

"Going deep" works through two knobs:
  - DEPTH_PRESETS: how many claims, follow-ups per claim and total questions
  - difficulty LEVELS 1-5: strong answers push the next question harder
"""
import copy
import logging
import re
import uuid
from datetime import datetime, timezone

from . import db
from .llm import ask_json
from .scoring import rank_claims
from .speech import is_hesitant, pace_label

PERSONAS = {
    "friendly": "a warm HR interviewer who encourages the candidate but still asks for specifics",
    "technical": "a senior engineer who digs into implementation details, trade-offs and failure cases",
    "stress": "a blunt, skeptical interviewer who challenges every claim and pushes back on vague answers",
}

PERSONA_INFO = {
    "friendly": "Warm and encouraging, but still asks for specifics.",
    "technical": "Digs into implementation details, trade-offs and failure cases.",
    "stress": "Blunt and skeptical. Challenges every claim.",
}

# claims = how many resume claims get covered, probes = max questions per claim,
# turns = hard cap on total questions.
DEPTH_PRESETS = {
    "quick": {"claims": 4, "probes": 2, "turns": 8, "label": "Quick",
              "info": "About 8 questions. A fast warm-up."},
    "standard": {"claims": 6, "probes": 3, "turns": 16, "label": "Standard",
                 "info": "About 16 questions. Follow-ups get harder."},
    "deep": {"claims": 8, "probes": 5, "turns": 30, "label": "Deep",
             "info": "Up to 30 questions. Pushes to design and trade-off level."},
}

LEVEL_GUIDE = {
    1: "Level 1 of 5: basic definition or what they did.",
    2: "Level 2 of 5: how they actually used it, step by step.",
    3: "Level 3 of 5: implementation details, tools, and why those choices.",
    4: "Level 4 of 5: trade-offs, edge cases, failure modes, debugging.",
    5: "Level 5 of 5: design and scale. Alternatives, what they would redesign, limits.",
}
MAX_LEVEL = 5

DEFENDED_THRESHOLD = 6  # best correctness score needed to count a claim as defended

FILLERS = ["um", "uh", "like", "basically", "actually", "you know", "kind of", "sort of"]
HEDGES = ["i think", "maybe", "i guess", "probably", "not sure", "i believe", "sort of", "kind of"]

ACTION_PROMPTS = {
    "open": "Ask an opening question that tests whether the candidate really did this.",
    "harder": "The candidate answered well. Ask a harder follow-up on the same topic.",
    "why": "The answer was correct but hesitant. Ask why they chose that approach and what the trade-offs were.",
    "example": "The answer was vague. Ask for one concrete example with numbers or tool names.",
    "deepen": "Ask a follow-up that goes one level deeper on the same topic.",
    "new_claim": "Move on. Ask an opening question about this new topic.",
}

BEHAVIORAL_CLAIM = {
    "text": "A challenge you faced in a project and how you handled it",
    "type": "behavioral", "has_evidence": False, "vague": False, "scrutiny": 0,
}

log = logging.getLogger("claimcheck")

# Live interviews are kept in memory for speed and saved to the database after every
# answer. get_session() reloads one from the database after a server restart.
SESSIONS: dict[str, dict] = {}


# ---------- delivery metrics (no LLM needed) ----------

def delivery_metrics(answer: str) -> dict:
    text = answer.lower()
    words = re.findall(r"[a-z']+", text)
    filler_count = sum(len(re.findall(rf"\b{re.escape(f)}\b", text)) for f in FILLERS)
    hedge_count = sum(len(re.findall(rf"\b{re.escape(h)}\b", text)) for h in HEDGES)
    return {"words": len(words), "fillers": filler_count, "hedges": hedge_count}


# ---------- LLM calls ----------

EVAL_SYSTEM = """You grade a candidate's interview answer. Be strict and fair.
Return JSON exactly like:
{"correctness": 0-10, "depth": 0-10, "specificity": 0-10,
 "hedging": bool, "feedback": "one short sentence"}
correctness = is it technically right and does it match what the resume claims?
depth = surface definition (low) vs real implementation detail (high).
specificity = concrete numbers, tool names, trade-offs (high) vs generic (low).
For behavioral questions, correctness = how clear, honest and relevant the story is."""


def evaluate_answer(claim: dict, question: str, answer: str) -> dict:
    mock = {"correctness": 7, "depth": 6, "specificity": 5,
            "hedging": False, "feedback": "Decent answer, add a concrete example."}
    user = (f"Resume claim: {claim['text']}\n"
            f"Question asked: {question}\n"
            f"Candidate answer: {answer}")
    return ask_json(EVAL_SYSTEM, user, mock=mock)


def generate_question(persona: str, claim: dict, action: str,
                      last_answer: str = "", level: int = 1) -> str:
    system = (f"You are {PERSONAS[persona]}. You are interviewing a fresher for a "
              "software / AI role using their resume. Ask exactly ONE short, "
              "spoken-style question (max 2 sentences). Do not repeat earlier "
              "questions. " 'Return JSON: {"question": "..."}')
    user = (f"Resume claim being tested: {claim['text']}\n"
            f"Instruction: {ACTION_PROMPTS[action]}\n"
            f"Difficulty: {LEVEL_GUIDE[level]}\n"
            f"Candidate's last answer (may be empty): {last_answer}")
    mock = {"question": f"(mock, level {level}, {action}) Question about: {claim['text']}"}
    return ask_json(system, user, mock=mock)["question"]


# ---------- the adaptive policy ----------

def choose_action(ev: dict, metrics: dict, speech: dict | None = None) -> str:
    # Voice answers add a second hesitation signal: long pauses or a slow start.
    hedgy = ev.get("hedging") or metrics["hedges"] >= 2 or is_hesitant(speech)
    if ev["correctness"] >= 7 and ev["depth"] >= 7:
        return "harder"
    if ev["correctness"] >= 7 and hedgy:
        return "why"
    if ev["specificity"] <= 4:
        return "example"
    return "deepen"


def next_level(level: int, ev: dict) -> int:
    """Strong answers raise the difficulty; weak answers keep it where it is."""
    if ev["correctness"] >= 7:
        return min(MAX_LEVEL, level + 1)
    return level


# ---------- session lifecycle ----------

def _progress(s: dict) -> dict:
    return {
        "turn": len(s["turns"]) + 1,
        "max_turns": s["limits"]["turns"],
        "claim_number": min(s["idx"] + 1, len(s["queue"])),
        "claims_total": len(s["queue"]),
        "level": s["level"],
        "max_level": MAX_LEVEL,
    }


def get_session(sid: str) -> dict | None:
    """The live session, or one reloaded from the database (e.g. after a restart)."""
    s = SESSIONS.get(sid)
    if s is None:
        try:
            s = db.load_state(sid)
        except Exception:
            log.exception("could not load session %s from the database", sid)
            s = None
        if s is not None:
            SESSIONS[sid] = s
    return s


def _persist(s: dict) -> dict:
    """Save to the database. A database problem must never break a live interview,
    so it is logged and the interview carries on from memory."""
    report = build_report(s)
    try:
        db.save_state(s, report)
    except Exception:
        log.exception("could not save session %s to the database", s["id"])
    return report


def start_session(claims: list[dict], persona: str = "friendly",
                  depth: str = "standard", owner: str | None = None) -> dict:
    if persona not in PERSONAS:
        raise ValueError(f"persona must be one of {list(PERSONAS)}")
    if depth not in DEPTH_PRESETS:
        raise ValueError(f"depth must be one of {list(DEPTH_PRESETS)}")
    limits = DEPTH_PRESETS[depth]

    queue = rank_claims(claims)[: limits["claims"]]
    if not queue:
        raise ValueError("no claims to interview on")
    if depth != "quick":
        queue.append(dict(BEHAVIORAL_CLAIM))  # finish with a behavioral round

    sid = uuid.uuid4().hex[:8]
    s = {
        "id": sid, "persona": persona, "depth": depth, "limits": limits,
        "created_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "queue": queue, "idx": 0, "probes": 0, "level": 1,
        "turns": [], "done": False,
        "best": {i: 0 for i in range(len(queue))},        # best correctness per claim
        "max_level": {i: 1 for i in range(len(queue))},   # deepest level reached per claim
        "current_question": "",
        "owner": owner,   # visitor id; only used when ISOLATE_VISITORS=1
    }
    s["current_question"] = generate_question(persona, queue[0], "open", level=1)
    SESSIONS[sid] = s
    _persist(s)
    return {"session_id": sid, "question": s["current_question"],
            "claim": queue[0]["text"], "progress": _progress(s)}


def _apply_answer(s: dict, answer: str, speech: dict | None) -> dict:
    """Do all the work for one answer on `s`. May raise if the LLM fails, which is
    why submit_answer runs it on a copy."""
    claim = s["queue"][s["idx"]]
    ev = evaluate_answer(claim, s["current_question"], answer)
    metrics = delivery_metrics(answer)

    s["turns"].append({
        "claim": claim["text"], "question": s["current_question"],
        "answer": answer, "eval": ev, "metrics": metrics, "level": s["level"],
        "speech": speech,
    })
    s["best"][s["idx"]] = max(s["best"][s["idx"]], ev["correctness"])
    s["probes"] += 1

    out_of_turns = len(s["turns"]) >= s["limits"]["turns"]
    move_on = s["probes"] >= s["limits"]["probes"] or ev["correctness"] <= 4

    if not move_on:
        s["level"] = next_level(s["level"], ev)
        s["max_level"][s["idx"]] = max(s["max_level"][s["idx"]], s["level"])
    else:
        s["idx"] += 1
        s["probes"] = 0
        s["level"] = 1

    if out_of_turns or s["idx"] >= len(s["queue"]):
        s["done"] = True
        return {"done": True, "feedback": ev["feedback"]}

    action = "new_claim" if move_on else choose_action(ev, metrics, speech)
    next_claim = s["queue"][s["idx"]]
    s["current_question"] = generate_question(
        s["persona"], next_claim, action, answer, s["level"])
    return {
        "done": False, "feedback": ev["feedback"], "action": action,
        "question": s["current_question"], "claim": next_claim["text"],
        "scores": {k: ev[k] for k in ("correctness", "depth", "specificity")},
        "metrics": metrics, "speech": speech, "progress": _progress(s),
    }


def submit_answer(sid: str, answer: str, speech: dict | None = None) -> dict:
    """speech = timing metrics from /transcribe when the answer was spoken, else None.

    All-or-nothing: the answer is applied to a copy, and the live session is only
    replaced when every step (including the LLM calls) succeeded. If the LLM fails,
    nothing is recorded and the candidate can simply send the same answer again."""
    s = get_session(sid)
    if s["done"]:
        return {"done": True, "report": build_report(s)}

    work = copy.deepcopy(s)
    result = _apply_answer(work, answer, speech)   # may raise; s is untouched
    s.clear()
    s.update(work)
    report = _persist(s)
    if s["done"]:
        result["report"] = report
    return result


def end_session(sid: str) -> dict:
    """Finish an interview early and return its report."""
    s = get_session(sid)
    s["done"] = True
    return _persist(s)


def session_state(sid: str) -> dict:
    """Everything the website needs to continue an interview after a refresh."""
    s = get_session(sid)
    if s["done"]:
        return {"session_id": sid, "done": True}
    return {
        "session_id": sid, "done": False, "persona": s["persona"], "depth": s["depth"],
        "question": s["current_question"],
        "claim": s["queue"][s["idx"]]["text"],
        "progress": _progress(s),
        "turns": [{
            "claim": t["claim"], "question": t["question"], "answer": t["answer"],
            "level": t["level"], "feedback": t["eval"]["feedback"],
            "scores": {k: t["eval"][k] for k in ("correctness", "depth", "specificity")},
            "speech": t.get("speech"),
        } for t in s["turns"]],
    }


def build_report(s: dict) -> dict:
    turns = s["turns"]
    n = max(len(turns), 1)
    claims = []
    for i, c in enumerate(s["queue"]):
        if not any(t["claim"] == c["text"] for t in turns):
            continue
        claims.append({
            "claim": c["text"],
            "type": c.get("type", ""),
            "best_correctness": s["best"][i],
            "defended": s["best"][i] >= DEFENDED_THRESHOLD,
            "deepest_level": s["max_level"][i],
        })
    total_fillers = sum(t["metrics"]["fillers"] for t in turns)
    total_hedges = sum(t["metrics"]["hedges"] for t in turns)
    tips = []
    if total_fillers >= 5:
        tips.append("You used many filler words. Pause silently instead of saying 'um' or 'like'.")
    if total_hedges >= 4:
        tips.append("You hedged a lot ('I think', 'maybe'). State what you know with confidence.")
    if any(not c["defended"] for c in claims):
        tips.append("Some resume claims were not defended. Prepare real examples, or remove them.")
    speech = build_speech_summary(turns)
    if speech:
        if speech["avg_wpm"] and speech["avg_wpm"] > 180:
            tips.append(f"You spoke fast (about {speech['avg_wpm']} words per minute). "
                        "Slow down so each point lands. Around 120 to 160 is comfortable.")
        elif speech["avg_wpm"] and speech["avg_wpm"] < 100:
            tips.append(f"Your pace was slow (about {speech['avg_wpm']} words per minute). "
                        "Prepare your key points so you can say them more smoothly.")
        if speech["long_pauses"] >= 3:
            tips.append(f"You had {speech['long_pauses']} long pauses (1.5 seconds or more) "
                        "mid-answer. Practice a structure such as claim, how, result.")
        if speech["slow_starts"] >= 2:
            tips.append("You often took a long time to begin answering. "
                        "It is fine to say 'let me think for a second' and then start.")
    shallow = [c["claim"] for c in claims if c["defended"] and c["deepest_level"] <= 2]
    if shallow:
        tips.append("You answered basics well but did not go past level 2 on: "
                    + "; ".join(shallow[:3]) + ". Practice trade-offs and failure cases.")
    return {
        "session_id": s["id"],
        "created_at": s.get("created_at"),
        "done": s["done"],
        "turns": len(turns),
        "depth": s["depth"],
        "persona": s["persona"],
        "avg_correctness": round(sum(t["eval"]["correctness"] for t in turns) / n, 1),
        "avg_depth": round(sum(t["eval"]["depth"] for t in turns) / n, 1),
        "avg_specificity": round(sum(t["eval"]["specificity"] for t in turns) / n, 1),
        "total_fillers": total_fillers,
        "total_hedges": total_hedges,
        "claims": claims,
        "tips": tips,
        "speech": speech,
        "transcript": [{
            "claim": t["claim"], "question": t["question"], "answer": t["answer"],
            "level": t["level"], "feedback": t["eval"]["feedback"],
            "correctness": t["eval"]["correctness"], "depth": t["eval"]["depth"],
            "specificity": t["eval"]["specificity"],
            "speech": t.get("speech"),
        } for t in turns],
    }


def build_speech_summary(turns: list[dict]) -> dict | None:
    """Combine per-answer speech metrics. Returns None if every answer was typed."""
    spoken = [t["speech"] for t in turns if t.get("speech")]
    if not spoken:
        return None
    wpms = [x["wpm"] for x in spoken if x.get("wpm")]
    avg_wpm = round(sum(wpms) / len(wpms)) if wpms else None
    return {
        "spoken_answers": len(spoken),
        "typed_answers": len(turns) - len(spoken),
        "avg_wpm": avg_wpm,
        "pace": pace_label(avg_wpm),
        "total_seconds": round(sum(x.get("duration", 0) for x in spoken)),
        "long_pauses": sum(x.get("long_pauses", 0) for x in spoken),
        "longest_pause": max((x.get("longest_pause", 0) for x in spoken), default=0),
        "slow_starts": sum(1 for x in spoken if is_hesitant({"first_word_delay": x.get("first_word_delay")})),
    }
