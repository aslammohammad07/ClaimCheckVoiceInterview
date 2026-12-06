"""End-to-end smoke test using the mock LLM (no API key needed).

Run from the backend/ folder:
    MOCK_LLM=1 python tests/smoke_test.py
(on Windows PowerShell:  $env:MOCK_LLM="1"; python tests/smoke_test.py)

It needs a sample PDF. Pass your own resume as an argument, or let the
script create a tiny one if reportlab is installed:
    python tests/smoke_test.py path/to/resume.pdf
"""
import io
import os
import sys

os.environ.setdefault("MOCK_LLM", "1")
# Always test against a throwaway database, never your real claimcheck.db
import tempfile  # noqa: E402
os.environ["DATABASE_URL"] = "sqlite:///" + os.path.join(tempfile.mkdtemp(), "test.db").replace("\\", "/")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402

client = TestClient(app)


def make_pdf() -> bytes:
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas

    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    y = 800
    for line in [
        "Jane Doe - B.Tech AI and Data Science",
        "Projects: Built a MERN stack book website with login and cart.",
        "Improved model accuracy by 12 percent using feature engineering.",
        "Skills: Python, Java, SQL, Machine Learning, Docker.",
    ]:
        c.drawString(50, y, line)
        y -= 24
    c.save()
    return buf.getvalue()


def run_interview(sid: str) -> int:
    turns = 0
    levels = []
    while True:
        r = client.post(f"/session/{sid}/answer",
                        json={"answer": "I think I used Python, um, basically a random forest."})
        assert r.status_code == 200, r.text
        d = r.json()
        turns += 1
        if d["done"]:
            rep = d["report"]
            assert rep["claims"] and rep["transcript"], "report should list claims and transcript"
            assert len(rep["transcript"]) == turns
            assert max(t["level"] for t in rep["transcript"]) >= 2, "difficulty should rise"
            return turns
        levels.append(d["progress"]["level"])
        assert turns < 40, "interview never ended"


def main():
    assert client.get("/health").json() == {"status": "ok"}
    print("OK  /health")

    if len(sys.argv) > 1:
        pdf_bytes = open(sys.argv[1], "rb").read()
    else:
        pdf_bytes = make_pdf()

    r = client.post("/resume", files={"file": ("resume.pdf", pdf_bytes, "application/pdf")})
    assert r.status_code == 200, r.text
    claims = r.json()["claims"]
    assert claims and "scrutiny" in claims[0]
    scores = [c["scrutiny"] for c in claims]
    assert scores == sorted(scores, reverse=True), "claims should be ranked high to low"
    print(f"OK  /resume -> {len(claims)} claims, top: {claims[0]['text']!r} (score {scores[0]})")

    opts = client.get("/options").json()
    assert {d["id"] for d in opts["depths"]} == {"quick", "standard", "deep"}
    print("OK  /options")

    for depth in ("quick", "standard", "deep"):
        r = client.post("/session/start",
                        json={"claims": claims, "persona": "technical", "depth": depth})
        assert r.status_code == 200, r.text
        sid = r.json()["session_id"]
        n = run_interview(sid)
        print(f"OK  depth={depth}: interview finished after {n} answers")

    assert client.post("/session/start",
                       json={"claims": claims, "depth": "insane"}).status_code == 400


    # ---- Phase 2: voice ----
    sid = client.post("/session/start", json={"claims": claims, "depth": "quick"}).json()["session_id"]
    r = client.post("/transcribe", files={"audio": ("a.webm", b"x" * 5000, "audio/webm")},
                    data={"session_id": sid})
    assert r.status_code == 200, r.text
    spoken = r.json()
    assert spoken["text"] and spoken["speech"]["wpm"], "mock transcription should return text and pace"
    assert client.post("/transcribe", files={"audio": ("a.webm", b"x", "audio/webm")}).status_code == 400
    d = client.post(f"/session/{sid}/answer",
                    json={"answer": spoken["text"], "speech": spoken["speech"]}).json()
    while not d["done"]:
        d = client.post(f"/session/{sid}/answer",
                        json={"answer": "I used Express.", "speech": spoken["speech"]}).json()
    assert d["report"]["speech"]["spoken_answers"] >= 2
    print("OK  voice: /transcribe, speech metrics in report")

    # ---- Phase 3: saved interviews ----
    from app import engine

    def answer(sid, text="I used Express with MongoDB and JWT."):
        return client.post(f"/session/{sid}/answer", json={"answer": text})

    sid = client.post("/session/start", json={"claims": claims, "depth": "quick"}).json()["session_id"]
    d1 = answer(sid).json()
    assert not d1["done"]

    engine.SESSIONS.clear()  # pretend the server was restarted
    st = client.get(f"/session/{sid}/state").json()
    assert st["question"] == d1["question"] and len(st["turns"]) == 1 and not st["done"]
    d = answer(sid).json()   # continue after the restart (integer keys must be restored)
    while not d["done"]:
        d = answer(sid).json()
    total_turns = d["report"]["turns"]
    engine.SESSIONS.clear()
    rep = client.get(f"/session/{sid}/report").json()
    assert rep["turns"] == total_turns and rep["done"] and rep["created_at"].endswith("Z")
    assert client.get(f"/session/{sid}/state").json()["done"] is True
    listed = {x["id"]: x for x in client.get("/sessions").json()["sessions"]}
    assert listed[sid]["done"] and listed[sid]["turns"] == total_turns
    print("OK  saved to database, continued and reported after a simulated restart")

    sid2 = client.post("/session/start", json={"claims": claims, "depth": "standard"}).json()["session_id"]
    assert sid2 not in {x["id"] for x in client.get("/sessions").json()["sessions"]}, "unanswered interviews stay hidden"
    answer(sid2)
    ended = client.post(f"/session/{sid2}/end").json()
    assert ended["done"] and ended["turns"] == 1
    assert {x["id"]: x for x in client.get("/sessions").json()["sessions"]}[sid2]["done"]
    assert client.delete(f"/sessions/{sid2}").status_code == 200
    assert client.delete(f"/sessions/{sid2}").status_code == 404
    assert client.get(f"/session/{sid2}/state").status_code == 404
    print("OK  end early, history list, delete")

    # An LLM failure part-way through an answer must leave no trace, so a retry is safe.
    sid3 = client.post("/session/start", json={"claims": claims, "depth": "quick"}).json()["session_id"]
    real = engine.generate_question
    def boom(*a, **k):
        raise RuntimeError("Rate limit reached. Wait a minute and try again.")
    engine.generate_question = boom
    r = answer(sid3)
    engine.generate_question = real
    assert r.status_code == 500 and "Rate limit" in r.json()["detail"]
    assert len(client.get(f"/session/{sid3}/state").json()["turns"]) == 0, "failed answer must not be recorded"
    assert answer(sid3).status_code == 200
    assert len(client.get(f"/session/{sid3}/state").json()["turns"]) == 1
    print("OK  failed answer is not recorded; retry works")

    assert client.post("/session/nope/answer", json={"answer": "x"}).status_code == 404
    assert client.post("/session/start", json={"claims": [], "persona": "friendly"}).status_code == 400
    assert client.get("/").status_code == 200  # chat page served
    print("OK  error cases and chat page")
    # ---- Phase 4: public-deployment protections (off by default, switched on here) ----
    from app import limits
    claims = [{"text": "Built a MERN app", "type": "project", "has_evidence": True, "vague": False}]
    A, B = {"X-Client-Id": "visitor-aaaaaaaa"}, {"X-Client-Id": "visitor-bbbbbbbb"}
    os.environ["ISOLATE_VISITORS"] = "1"
    ra = client.post("/session/start", json={"claims": claims, "depth": "quick"}, headers=A)
    sa = ra.json()["session_id"]
    assert client.post(f"/session/{sa}/answer", json={"answer": "I used Express."}, headers=A).status_code == 200
    assert client.get(f"/session/{sa}/state", headers=B).status_code == 404
    assert client.get(f"/session/{sa}/report", headers=B).status_code == 404
    assert client.post(f"/session/{sa}/answer", json={"answer": "hi"}, headers=B).status_code == 404
    assert client.delete(f"/sessions/{sa}", headers=B).status_code == 404
    assert sa in [x["id"] for x in client.get("/sessions", headers=A).json()["sessions"]]
    assert sa not in [x["id"] for x in client.get("/sessions", headers=B).json()["sessions"]]
    assert client.get("/sessions").json()["sessions"] == [], "no id = sees nothing"
    assert client.get(f"/session/{sa}/state", headers=A).status_code == 200
    assert client.delete(f"/sessions/{sa}", headers=A).status_code == 200
    os.environ["ISOLATE_VISITORS"] = "0"
    print("OK  visitors are isolated when ISOLATE_VISITORS=1")

    # input limits
    big = "x" * (limits.MAX_ANSWER_CHARS + 1)
    sid4 = client.post("/session/start", json={"claims": claims, "depth": "quick"}).json()["session_id"]
    assert client.post(f"/session/{sid4}/answer", json={"answer": big}).status_code == 413
    r = client.post("/resume", files={"file": ("r.pdf", b"%PDF" + b"0" * (limits.MAX_RESUME_BYTES + 10), "application/pdf")})
    assert r.status_code == 413
    many = [{"text": f"claim {i} " + "y" * 500, "type": "skill"} for i in range(80)]
    cleaned = limits.clean_claims(many + [{"text": "  "}, {"nope": 1}])
    assert len(cleaned) == limits.MAX_CLAIMS and all(len(c["text"]) <= limits.MAX_CLAIM_CHARS for c in cleaned)
    print("OK  size limits and claim cleaning")

    # rate limit
    os.environ["RATE_LIMIT_PER_MIN"] = "3"
    limits.reset_rate()
    codes = [client.post(f"/session/{sid4}/answer", json={"answer": ""}).status_code for _ in range(5)]
    assert codes == [400, 400, 400, 429, 429], codes
    os.environ["RATE_LIMIT_PER_MIN"] = "0"
    limits.reset_rate()
    assert client.post(f"/session/{sid4}/answer", json={"answer": ""}).status_code == 400
    print("OK  rate limit")

    # a database made before Phase 4 (no owner_id column) is upgraded in place
    import sqlalchemy as sa_
    old = sa_.create_engine("sqlite://")
    with old.begin() as c:
        c.execute(sa_.text("CREATE TABLE interview_sessions (id VARCHAR(16) PRIMARY KEY)"))
    from app import db
    real_engine = db.engine
    db.engine = old
    try:
        db._add_missing_columns()
        cols = {c["name"] for c in sa_.inspect(old).get_columns("interview_sessions")}
    finally:
        db.engine = real_engine
    assert "owner_id" in cols
    print("OK  old database gets the owner_id column")

    print("\nAll checks passed.")


if __name__ == "__main__":
    main()
