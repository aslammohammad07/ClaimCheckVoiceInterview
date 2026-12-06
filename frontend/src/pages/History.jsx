import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { listSessions, deleteSession } from "../api.js";
import LineChart from "../components/LineChart.jsx";

export const SESSION_CANDIDATES_KEY = "claimcheck_session_candidates";

function loadSessionCandidates() {
  try {
    const raw = localStorage.getItem(SESSION_CANDIDATES_KEY);
    return raw ? JSON.parse(raw) : {};
  } catch {
    return {};
  }
}

const dayLabel = (iso) =>
  new Date(iso).toLocaleDateString(undefined, { day: "numeric", month: "short" });
const whenLabel = (iso) =>
  new Date(iso).toLocaleString(undefined, {
    day: "numeric", month: "short", year: "numeric", hour: "numeric", minute: "2-digit",
  });
const cap = (s) => s.charAt(0).toUpperCase() + s.slice(1);

function Stat({ label, value, hint }) {
  return (
    <div className="stat">
      <div className="stat-value">{value}</div>
      <div className="stat-label">{label}</div>
      {hint && <div className="muted small">{hint}</div>}
    </div>
  );
}

export default function History() {
  const [rows, setRows] = useState(null);
  const [error, setError] = useState("");
  const savedCandidates = loadSessionCandidates();

  useEffect(() => {
    listSessions()
      .then((d) => setRows(d.sessions))
      .catch((e) => setError(e.message));
  }, []);

  async function remove(id) {
    if (!window.confirm("Delete this interview and its report? This cannot be undone.")) return;
    setError("");
    try {
      await deleteSession(id);
      setRows((r) => r.filter((x) => x.id !== id));
    } catch (e) {
      setError(e.message);
    }
  }

  if (rows === null && !error) {
    return <div className="container narrow page"><p className="muted">Loading your interviews…</p></div>;
  }

  if (rows === null) {
    return (
      <div className="container narrow page">
        <h1 className="page-title">History</h1>
        <p className="error">{error}</p>
      </div>
    );
  }

  if (rows.length === 0) {
    return (
      <div className="container narrow page center">
        <h1 className="page-title">No interviews yet</h1>
        <p className="muted">Your finished interviews are saved here so you can track your progress.</p>
        <Link to="/interview" className="btn">Start an interview</Link>
      </div>
    );
  }

  // Charts use finished interviews only (a half-finished one would skew the trend), oldest first.
  const finished = rows.filter((r) => r.done).slice().reverse();
  const scorePts = finished
    .filter((r) => r.avg_correctness != null)
    .map((r) => ({ id: r.id, label: dayLabel(r.created_at), value: r.avg_correctness }));
  const pacePts = finished
    .filter((r) => r.avg_wpm != null)
    .map((r) => ({ id: r.id, label: dayLabel(r.created_at), value: r.avg_wpm }));

  const best = scorePts.length ? Math.max(...scorePts.map((p) => p.value)) : null;
  const latest = scorePts.length ? scorePts[scorePts.length - 1].value : null;

  const paceVals = pacePts.map((p) => p.value);
  const paceMin = Math.min(60, paceVals.length ? Math.floor((Math.min(...paceVals) - 5) / 20) * 20 : 60);
  const paceMax = Math.max(220, paceVals.length ? Math.ceil((Math.max(...paceVals) + 5) / 20) * 20 : 220);

  return (
    <div className="container narrow page">
      <div className="row spread no-print">
        <h1 className="page-title">Your interviews</h1>
        <Link to="/interview" className="btn">New interview</Link>
      </div>

      <div className="stats">
        <Stat label="Finished interviews" value={finished.length} />
        <Stat label="Latest average" value={latest != null ? latest : "n/a"} hint="correctness, out of 10" />
        <Stat label="Best average" value={best != null ? best : "n/a"} hint="correctness, out of 10" />
      </div>

      {scorePts.length > 0 ? (
        <LineChart
          title="Average correctness"
          subtitle={scorePts.length < 2 ? "Finish another interview to see a trend." : "Each point is one finished interview."}
          points={scorePts}
          yMin={0}
          yMax={10}
        />
      ) : (
        <p className="muted">Finish an interview to see your score trend.</p>
      )}

      {pacePts.length > 0 && (
        <LineChart
          title="Speaking pace"
          subtitle="Words per minute across your voice interviews."
          points={pacePts}
          yMin={paceMin}
          yMax={paceMax}
          unit=" wpm"
          decimals={0}
          band={{ lo: 120, hi: 160, label: "Comfortable pace" }}
        />
      )}

      {error && <p className="error">{error}</p>}

      <section className="card">
        <h3>All interviews</h3>
        <ul className="history-list">
          {rows.map((r) => {
            const info = savedCandidates[r.id] || {};
            const candidateName = r.fullName || info.fullName;
            const collegeName = r.collegeName || info.collegeName;

            return (
              <li key={r.id}>
                <div className="history-main">
                  <div className="history-title">
                    {candidateName ? `${candidateName} · ` : ""}
                    {whenLabel(r.created_at)}
                    <span className={"tag " + (r.done ? "good" : "strong")}>
                      {r.done ? "Completed" : "In progress"}
                    </span>
                  </div>
                  {collegeName && (
                    <div className="small" style={{ color: "var(--accent-dark)", marginTop: "2px" }}>
                      {collegeName}
                    </div>
                  )}
                  <div className="muted small">
                    {cap(r.depth)} · {r.persona} · {r.turns} answer{r.turns === 1 ? "" : "s"}
                    {r.claims_total > 0 && ` · ${r.claims_defended}/${r.claims_total} claims defended`}
                    {r.avg_correctness != null && ` · correctness ${r.avg_correctness}`}
                    {r.avg_wpm != null && ` · ${Math.round(r.avg_wpm)} wpm`}
                  </div>
                </div>
                <div className="history-actions">
                  {r.done ? (
                    <Link to={`/report/${r.id}`} className="btn btn-small btn-ghost">Open report</Link>
                  ) : (
                    <Link to={`/interview?session=${r.id}`} className="btn btn-small">Continue</Link>
                  )}
                  <button className="btn btn-small btn-ghost" onClick={() => remove(r.id)}>Delete</button>
                </div>
              </li>
            );
          })}
        </ul>
      </section>
    </div>
  );
}