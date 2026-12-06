import { useEffect, useRef, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import {
  getOptions, uploadResume, startSession, sendAnswer, endSession, transcribe, getSessionState,
} from "../api.js";
import useRecorder, { fileNameFor } from "../useRecorder.js";
import useSpeech from "../useSpeech.js";
import SpeechChip from "../components/SpeechChip.jsx";

const HANDSFREE_KEY = "claimcheck_handsfree";
export const CANDIDATE_KEY = "claimcheck_candidate";

function loadCandidate() {
  try {
    const raw = sessionStorage.getItem(CANDIDATE_KEY);
    return raw ? JSON.parse(raw) : { fullName: "", collegeName: "" };
  } catch {
    return { fullName: "", collegeName: "" };
  }
}

function OptionCards({ items, value, onChange, name }) {
  return (
    <div className="options">
      {items.map((it) => (
        <label key={it.id} className={"option" + (value === it.id ? " selected" : "")}>
          <input
            type="radio"
            name={name}
            value={it.id}
            checked={value === it.id}
            onChange={() => onChange(it.id)}
          />
          <span className="option-title">{it.label || it.id}</span>
          <span className="option-info">{it.info}</span>
        </label>
      ))}
    </div>
  );
}

function LevelPips({ level, max }) {
  return (
    <span className="pips" title={`Difficulty level ${level} of ${max}`}>
      {Array.from({ length: max }, (_, i) => (
        <i key={i} className={i < level ? "on" : ""} />
      ))}
    </span>
  );
}

export default function Interview() {
  const navigate = useNavigate();

  // setup state
  const [fullName, setFullName] = useState(() => loadCandidate().fullName);
  const [collegeName, setCollegeName] = useState(() => loadCandidate().collegeName);
  const [options, setOptions] = useState(null);
  const [file, setFile] = useState(null);
  const [claims, setClaims] = useState(null);
  const [persona, setPersona] = useState("friendly");
  const [depth, setDepth] = useState("standard");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  // chat state
  const [sid, setSid] = useState(null);
  const [messages, setMessages] = useState([]);
  const [progress, setProgress] = useState(null);
  const [claimNow, setClaimNow] = useState("");
  const [input, setInput] = useState("");
  const [answered, setAnswered] = useState(0);
  const endRef = useRef(null);
  const taRef = useRef(null);

  // voice state: `speech` holds pace/pause metrics for the text currently in the box
  const rec = useRecorder();
  const [speech, setSpeech] = useState(null);
  const [transcribing, setTranscribing] = useState(false);
  const recording = rec.state === "recording";

  // Phase 3: spoken interviewer, hands-free mode, and continuing after a refresh
  const tts = useSpeech();
  const [handsFree, setHandsFree] = useState(() => {
    try { return localStorage.getItem(HANDSFREE_KEY) === "1"; } catch { return false; }
  });
  const [params, setParams] = useSearchParams();
  const resumeId = params.get("session");
  const [loading, setLoading] = useState(!!resumeId);
  const startedHere = useRef(null);
  // Latest values for callbacks that fire later (after the interviewer finishes speaking).
  const latest = useRef({});
  latest.current = { handsFree, recording, busy, transcribing, input };

  useEffect(() => {
    getOptions().then(setOptions).catch((e) => setError(e.message));
  }, []);

  // Opened as /interview?session=ID (a refresh, or "Continue" on the History page):
  // rebuild the conversation from the saved interview.
  useEffect(() => {
    if (!resumeId || resumeId === startedHere.current) return undefined;
    let cancelled = false;
    getSessionState(resumeId)
      .then((d) => {
        if (cancelled) return;
        if (d.done) return navigate(`/report/${resumeId}`, { replace: true });
        const msgs = [];
        d.turns.forEach((t) => {
          msgs.push({ role: "ai", text: t.question, claim: t.claim, level: t.level });
          msgs.push({ role: "me", text: t.answer, speech: t.speech });
          msgs.push({ role: "fb", text: t.feedback, scores: t.scores });
        });
        msgs.push({ role: "ai", text: d.question, claim: d.claim, level: d.progress.level });
        setSid(resumeId);
        setProgress(d.progress);
        setClaimNow(d.claim);
        setMessages(msgs);
        setAnswered(d.turns.length);
      })
      .catch((e) => {
        if (cancelled) return;
        setError(e.message);
        setParams({}, { replace: true });
      })
      .finally(() => !cancelled && setLoading(false));
    return () => { cancelled = true; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [resumeId]);

  // after each reply, put the cursor back in the answer box
  useEffect(() => {
    if (sid && !busy && !transcribing && !recording) taRef.current?.focus();
  }, [busy, sid, transcribing, recording]);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages, busy]);

  function saveCandidate(name, college) {
    try {
      sessionStorage.setItem(
        CANDIDATE_KEY,
        JSON.stringify({ fullName: name.trim(), collegeName: college.trim() })
      );
    } catch { /* ignore */ }
  }

  async function analyze() {
    if (!fullName.trim() || !collegeName.trim()) {
      return setError("Please enter your full name and college name first.");
    }
    if (!file) return setError("Choose a PDF resume first.");
    saveCandidate(fullName, collegeName);
    setError("");
    setBusy(true);
    try {
      const data = await uploadResume(file);
      setClaims(data.claims);
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  async function begin() {
    if (!fullName.trim() || !collegeName.trim()) {
      return setError("Please enter your full name and college name.");
    }
    saveCandidate(fullName, collegeName);
    setError("");
    setBusy(true);
    try {
      const d = await startSession(claims, persona, depth);
      setSid(d.session_id);
      setProgress(d.progress);
      setClaimNow(d.claim);
      setMessages([{ role: "ai", text: d.question, claim: d.claim, level: d.progress.level }]);
      startedHere.current = d.session_id;
      setParams({ session: d.session_id }, { replace: true }); // a refresh now keeps the interview
      announce(d.question);
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  function finish(id) {
    saveCandidate(fullName, collegeName);
    tts.stop();
    navigate(`/report/${id}`);
  }

  // ----- the interviewer's voice and hands-free recording -----

  function startRecording() {
    tts.stop();
    rec.start().catch((e) => setError(e.message));
  }

  // Speak a new question. In hands-free mode, start recording once it has been spoken.
  function announce(text) {
    const afterSpeech = () => {
      const l = latest.current;
      if (l.handsFree && !l.recording && !l.busy && !l.transcribing && !l.input.trim()) {
        startRecording();
      }
    };
    const spoke = tts.speak(text, afterSpeech);
    if (!spoke && latest.current.handsFree) setTimeout(afterSpeech, 500);
  }

  function toggleHandsFree(on) {
    setHandsFree(on);
    try { localStorage.setItem(HANDSFREE_KEY, on ? "1" : "0"); } catch { /* ignore */ }
  }

  const lastQuestion = [...messages].reverse().find((m) => m.role === "ai")?.text;
  function replay() {
    if (tts.speaking) tts.stop();
    else if (lastQuestion) tts.speak(lastQuestion);
  }

  async function toggleRecord() {
    setError("");
    if (!recording) {
      tts.stop();
      try {
        await rec.start();
      } catch (e) {
        setError(e.message);
      }
      return;
    }
    const result = await rec.stop();
    if (!result) return;
    if (result.seconds < 1) {
      return setError("That recording was too short. Hold on a little longer and speak.");
    }
    setTranscribing(true);
    try {
      const d = await transcribe(result.blob, fileNameFor(result.mime), sid);
      setInput(d.text);
      setSpeech(d.speech);
    } catch (e) {
      setError(e.message + " Your answer can still be typed.");
    } finally {
      setTranscribing(false);
    }
  }

  async function send() {
    const text = input.trim();
    if (!text || busy || transcribing || recording) return;
    const sentSpeech = speech;
    tts.stop();
    setInput("");
    setSpeech(null);
    setError("");
    setBusy(true);
    setMessages((m) => [...m, { role: "me", text, speech: sentSpeech }]);
    try {
      const d = await sendAnswer(sid, text, sentSpeech);
      setAnswered((n) => n + 1);
      if (d.done) return finish(sid);
      setProgress(d.progress);
      setClaimNow(d.claim);
      setMessages((m) => [
        ...m,
        { role: "fb", text: d.feedback, scores: d.scores },
        { role: "ai", text: d.question, claim: d.claim, level: d.progress.level },
      ]);
      announce(d.question);
    } catch (e) {
      setError(e.message);
      setInput(text); // give the answer back so nothing is lost
      setSpeech(sentSpeech);
      setMessages((m) => m.slice(0, -1));
    } finally {
      setBusy(false);
    }
  }

  async function endEarly() {
    setBusy(true);
    try {
      await endSession(sid);
      finish(sid);
    } catch (e) {
      setError(e.message);
      setBusy(false);
    }
  }

  // ---------- loading a saved interview ----------
  if (loading) {
    return (
      <div className="container narrow page">
        <p className="muted">Loading your interview…</p>
      </div>
    );
  }

  // ---------- chat view ----------
  if (sid) {
    const pct = progress ? Math.round(((progress.turn - 1) / progress.max_turns) * 100) : 0;
    return (
      <div className="container narrow page">
        {fullName.trim() && (
          <h2 className="page-title" style={{ marginBottom: "12px" }}>
            Hello {fullName.trim()}
          </h2>
        )}

        <div className="card chat-head">
          <div className="chat-meta">
            <span className="pill">
              Claim {progress.claim_number} of {progress.claims_total}
            </span>
            <span className="chat-claim">{claimNow}</span>
          </div>
          <div className="chat-meta spread">
            <span className="muted">
              Question {progress.turn} of up to {progress.max_turns}
            </span>
            <span className="muted">
              Difficulty <LevelPips level={progress.level} max={progress.max_level} />
            </span>
          </div>
          <div className="bar"><div className="bar-fill" style={{ width: pct + "%" }} /></div>
          <div className="voice-bar">
            {tts.supported ? (
              <>
                <button
                  className={"chip-btn" + (tts.enabled ? " on" : "")}
                  aria-pressed={tts.enabled}
                  onClick={() => tts.setEnabled(!tts.enabled)}
                >
                  Interviewer voice: {tts.enabled ? "on" : "off"}
                </button>
                <button className="chip-btn" onClick={replay} disabled={!tts.enabled || !lastQuestion}>
                  {tts.speaking ? "Stop" : "Replay question"}
                </button>
                {tts.enabled && tts.voices.length > 1 && (
                  <select
                    className="voice-select"
                    aria-label="Interviewer voice"
                    value={tts.voiceURI}
                    onChange={(e) => tts.setVoiceURI(e.target.value)}
                  >
                    {tts.voices.map((v) => (
                      <option key={v.voiceURI} value={v.voiceURI}>{v.name}</option>
                    ))}
                  </select>
                )}
              </>
            ) : (
              <span className="muted small">Your browser cannot read questions aloud. Try Chrome or Edge.</span>
            )}
            {rec.supported && (
              <label className="check" title="After each question is spoken, recording starts by itself. Click Stop when you finish.">
                <input type="checkbox" checked={handsFree} onChange={(e) => toggleHandsFree(e.target.checked)} />
                Hands-free
              </label>
            )}
            {tts.speaking && <span className="speaking" role="status">Interviewer is speaking…</span>}
          </div>
          {handsFree && rec.supported && (
            <p className="muted small" style={{ margin: "8px 0 0" }}>
              Hands-free: recording starts after each question. Click “Stop and transcribe” when you finish, check the text, then send.
            </p>
          )}
        </div>

        <div className="chat">
          {messages.map((m, i) =>
            m.role === "fb" ? (
              <div className="feedback" key={i}>
                {m.text}
                {m.scores && (
                  <span className="muted">
                    {" "}· correctness {m.scores.correctness}/10 · depth {m.scores.depth}/10 · specificity {m.scores.specificity}/10
                  </span>
                )}
              </div>
            ) : (
              <div className={"bubble " + m.role} key={i}>
                {m.role === "ai" && <span className="pill">Level {m.level}</span>}
                {m.text}
                {m.role === "me" && m.speech && (
                  <div><SpeechChip speech={m.speech} light /></div>
                )}
              </div>
            )
          )}
          {busy && <div className="typing">Interviewer is thinking…</div>}
        </div>

        {error && <p className="error">{error}</p>}

        <div className="card composer">
          {recording && (
            <div className="rec-banner" role="status">
              <span className="rec-dot" aria-hidden="true" />
              Recording… {Math.floor(rec.seconds / 60)}:{String(rec.seconds % 60).padStart(2, "0")}
              <span className="muted small"> (stops automatically at {rec.maxSeconds / 60} minutes)</span>
            </div>
          )}
          {transcribing && <div className="rec-banner" role="status">Turning your speech into text…</div>}
          <textarea
            value={input}
            onChange={(e) => {
              setInput(e.target.value);
              if (!e.target.value.trim()) setSpeech(null);
            }}
            onKeyDown={(e) => {
              if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) send();
            }}
            placeholder={
              rec.supported
                ? "Click “Record answer” and speak, or type your answer here. Be specific: tools, numbers, trade-offs."
                : "Type your answer. Be specific: tools, numbers, trade-offs."
            }
            disabled={busy || transcribing || recording}
            ref={taRef}
          />
          {speech && !recording && (
            <p className="small muted" style={{ margin: "8px 0 0" }}>
              Transcribed from your voice. Fix any mistakes before sending. <SpeechChip speech={speech} />
            </p>
          )}
          <div className="row spread">
            <div className="row" style={{ marginTop: 0 }}>
              {rec.supported && (
                <button
                  className={"btn " + (recording ? "btn-rec" : "btn-ghost")}
                  onClick={toggleRecord}
                  disabled={busy || transcribing}
                >
                  {recording ? "Stop and transcribe" : input.trim() ? "Record again" : "Record answer"}
                </button>
              )}
              <span className="muted small">
                {rec.supported ? "or Ctrl + Enter to send typed text" : "Ctrl + Enter to send"}
              </span>
            </div>
            <div className="row" style={{ marginTop: 0 }}>
              <button
                className="btn btn-ghost"
                onClick={endEarly}
                disabled={busy || transcribing || recording || answered === 0}
              >
                End and see report
              </button>
              <button
                className="btn"
                onClick={send}
                disabled={busy || transcribing || recording || !input.trim()}
              >
                Send answer
              </button>
            </div>
          </div>
        </div>
        <div ref={endRef} />
      </div>
    );
  }

  // ---------- setup view ----------
  return (
    <div className="container narrow page">
      <h1 className="page-title">Set up your interview</h1>

      <section className="card">
        <h3>1. Candidate details</h3>
        <div style={{ marginBottom: "12px" }}>
          <label htmlFor="full_name" style={{ display: "block", fontWeight: 600, marginBottom: "6px" }}>
            Full Name <span style={{ color: "var(--accent-dark)" }}>*</span>
          </label>
          <input
            type="text"
            id="full_name"
            name="full_name"
            value={fullName}
            onChange={(e) => setFullName(e.target.value)}
            placeholder="Enter your full name"
            required
          />
        </div>

        <div>
          <label htmlFor="college_name" style={{ display: "block", fontWeight: 600, marginBottom: "6px" }}>
            College Name <span style={{ color: "var(--accent-dark)" }}>*</span>
          </label>
          <input
            type="text"
            id="college_name"
            name="college_name"
            value={collegeName}
            onChange={(e) => setCollegeName(e.target.value)}
            placeholder="Enter your college or university name"
            required
          />
        </div>
      </section>

      <section className="card">
        <h3>2. Upload your resume</h3>
        <p className="muted">PDF only. Scanned images are not supported yet.</p>
        <input
          type="file"
          accept="application/pdf"
          onChange={(e) => {
            setFile(e.target.files[0] || null);
            setClaims(null);
          }}
        />
        <div className="row">
          <button className="btn" onClick={analyze} disabled={busy || !file}>
            {busy && !claims ? "Reading resume…" : claims ? "Analyze again" : "Analyze resume"}
          </button>
        </div>
      </section>

      {claims && (
        <>
          <section className="card">
            <h3>We found {claims.length} claims</h3>
            <p className="muted">The ones with the highest scrutiny score are tested first.</p>
            <ul className="claims">
              {claims.map((c, i) => (
                <li key={i}>
                  <span className="claim-text">{c.text}</span>
                  <span className="tags">
                    <span className="tag">{c.type}</span>
                    <span className="tag strong">scrutiny {c.scrutiny}</span>
                  </span>
                </li>
              ))}
            </ul>
          </section>

          {options && (
            <>
              <section className="card">
                <h3>3. Interviewer style</h3>
                <OptionCards
                  name="persona"
                  items={options.personas.map((p) => ({ ...p, label: p.id[0].toUpperCase() + p.id.slice(1) }))}
                  value={persona}
                  onChange={setPersona}
                />
              </section>
              <section className="card">
                <h3>4. How deep?</h3>
                <OptionCards name="depth" items={options.depths} value={depth} onChange={setDepth} />
              </section>
            </>
          )}

          <div className="row">
            <button className="btn" onClick={begin} disabled={busy || !options}>
              {busy ? "Starting…" : "Start interview"}
            </button>
          </div>
        </>
      )}

      {error && <p className="error">{error}</p>}
    </div>
  );
}