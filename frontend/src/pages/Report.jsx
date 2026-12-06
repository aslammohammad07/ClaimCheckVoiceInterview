import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { getReport } from "../api.js";
import SpeechChip from "../components/SpeechChip.jsx";
import { CANDIDATE_KEY } from "./Interview.jsx";

function loadCandidate() {
  try {
    const raw = sessionStorage.getItem(CANDIDATE_KEY);
    return raw ? JSON.parse(raw) : { fullName: "", collegeName: "" };
  } catch {
    return { fullName: "", collegeName: "" };
  }
}

function Stat({ label, value, hint }) {
  return (
    <div className="stat">
      <div className="stat-value">{value}</div>
      <div className="stat-label">{label}</div>
      {hint && <div className="muted small">{hint}</div>}
    </div>
  );
}

export default function Report() {
  const { id } = useParams();
  const [r, setR] = useState(null);
  const [error, setError] = useState("");
  const candidate = loadCandidate();

  useEffect(() => {
    setR(null);
    setError("");
    getReport(id).then(setR).catch((e) => setError(e.message));
  }, [id]);

  if (error) {
    return (
      <div className="container narrow page center">
        <h1 className="page-title">Report not found</h1>
        <p className="muted">{error}</p>
        <Link to="/history" className="btn">Go to your interviews</Link>
      </div>
    );
  }

  if (!r) {
    return <div className="container narrow page"><p className="muted">Loading report…</p></div>;
  }

  const defended = r.claims.filter((c) => c.defended).length;
  const fullName = r.fullName || candidate.fullName;
  const collegeName = r.collegeName || candidate.collegeName;

  return (
    <div className="container narrow page">
      <div className="row spread">
        <div>
          <h1 className="page-title" style={{ marginBottom: "4px" }}>Interview report</h1>
          {(fullName || collegeName) && (
            <p style={{ margin: "4px 0 6px", fontWeight: 600 }}>
              {fullName}
              {fullName && collegeName ? " · " : ""}
              <span className="muted" style={{ fontWeight: 400 }}>{collegeName}</span>
            </p>
          )}
          <p className="muted" style={{ margin: 0 }}>
            {r.created_at && `${new Date(r.created_at).toLocaleString(undefined, { day: "numeric", month: "short", year: "numeric", hour: "numeric", minute: "2-digit" })} · `}
            {r.turns} questions · {r.depth} depth · {r.persona} interviewer
            {!r.done && " · not finished"}
          </p>
        </div>
        <div className="row no-print" style={{ marginTop: 0 }}>
          <button className="btn btn-ghost" onClick={() => window.print()}>Print / Save PDF</button>
          <Link to="/history" className="btn btn-ghost">All interviews</Link>
          <Link to="/interview" className="btn">Practice again</Link>
        </div>
      </div>

      <div className="stats">
        <Stat label="Claims defended" value={`${defended}/${r.claims.length}`} />
        <Stat label="Avg correctness" value={r.avg_correctness} hint="out of 10" />
        <Stat label="Avg depth" value={r.avg_depth} hint="out of 10" />
        <Stat label="Avg specificity" value={r.avg_specificity} hint="out of 10" />
        <Stat label="Filler words" value={r.total_fillers} />
        <Stat label="Hedges" value={r.total_hedges} />
      </div>

      {r.speech && (
        <section className="card">
          <h3>Your delivery (voice answers)</h3>
          <p className="muted small">
            {r.speech.spoken_answers} spoken answer{r.speech.spoken_answers > 1 ? "s" : ""}
            {r.speech.typed_answers > 0 && `, ${r.speech.typed_answers} typed`} ·{" "}
            {r.speech.total_seconds} seconds of speaking
          </p>
          <div className="stats">
            <Stat
              label="Speaking pace"
              value={r.speech.avg_wpm ? `${r.speech.avg_wpm} wpm` : "n/a"}
              hint={
                r.speech.pace === "good" ? "comfortable (about 120 to 160)"
                : r.speech.pace === "fast" ? "a bit fast"
                : r.speech.pace === "slow" ? "a bit slow"
                : "answers were too short to measure"
              }
            />
            <Stat label="Long pauses" value={r.speech.long_pauses} hint="1.5 seconds or more" />
            <Stat label="Longest pause" value={`${r.speech.longest_pause}s`} />
          </div>
        </section>
      )}

      <section className="card">
        <h3>Resume claims</h3>
        <ul className="claims">
          {r.claims.map((c, i) => (
            <li key={i}>
              <span className="claim-text">{c.claim}</span>
              <span className="tags">
                <span className="tag">reached level {c.deepest_level} of 5</span>
                <span className={"tag " + (c.defended ? "good" : "bad")}>
                  {c.defended ? "defended" : "not defended"} · {c.best_correctness}/10
                </span>
              </span>
            </li>
          ))}
        </ul>
      </section>

      <section className="card">
        <h3>What to work on</h3>
        {r.tips.length ? (
          <ul className="plain">
            {r.tips.map((t, i) => <li key={i}>{t}</li>)}
          </ul>
        ) : (
          <p className="muted">No major issues spotted. Try a deeper session next.</p>
        )}
      </section>

      <section className="card">
        <h3>Full transcript</h3>
        {r.transcript.map((t, i) => (
          <details key={i} className="turn">
            <summary>
              <span className="muted">Q{i + 1} · Level {t.level} ·</span> {t.question}
            </summary>
            <p className="turn-claim muted small">Claim: {t.claim}</p>
            <p>
              <b>Your answer:</b> {t.answer} <SpeechChip speech={t.speech} />
            </p>
            <p>
              <b>Feedback:</b> {t.feedback}{" "}
              <span className="muted">
                (correctness {t.correctness}, depth {t.depth}, specificity {t.specificity})
              </span>
            </p>
          </details>
        ))}
      </section>
    </div>
  );
}