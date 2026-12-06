import { Link } from "react-router-dom";

const STEPS = [
  { n: "01", title: "Upload your resume", text: "A PDF is enough. ClaimCheck pulls out every skill, project, metric and certification you claim." },
  { n: "02", title: "Get probed where it hurts", text: "Claims that look vague or unproven are ranked first, just like a real interviewer would pick them." },
  { n: "03", title: "See what you could not defend", text: "Your report shows which claims held up, how deep you got, and what to prepare next." },
];

const FEATURES = [
  { title: "Gets harder as you do well", text: "Every claim has five difficulty levels, from basic definition up to design and scale. Strong answers move you up." },
  { title: "Three depths", text: "Quick warm-up, Standard round, or a Deep session of up to 30 questions with a behavioral round at the end." },
  { title: "Three interviewer styles", text: "Friendly HR, technical lead, or a blunt skeptic who challenges everything." },
  { title: "Answer out loud", text: "Record your answers with the microphone. They are turned into text you can fix, and your speaking pace and pauses are measured." },
  { title: "Delivery checks", text: "Filler words, hedging phrases, long pauses and slow starts are tracked, so you see habits and not just content." },
  { title: "The interviewer speaks", text: "Questions are read aloud, and hands-free mode starts recording after each one, so it feels like a real call." },
  { title: "Track your progress", text: "Every interview is saved. Your history shows score and speaking-pace trends, and you can reopen any report." },
];

export default function Home() {
  return (
    <>
      <section className="hero">
        <div className="container hero-grid">
          <div>
            <p className="eyebrow">Resume interview practice</p>
            <h1>Get interviewed on what your resume actually claims.</h1>
            <p className="lead">
              ClaimCheck reads your resume, finds the claims an interviewer is most likely
              to question, and digs into them with follow-ups that get harder as you answer well.
            </p>
            <div className="hero-actions">
              <Link to="/interview" className="btn">Start an interview</Link>
              <a href="#how" className="btn btn-ghost">How it works</a>
            </div>
          </div>

          <div className="card sample" aria-label="Example conversation">
            <div className="sample-head">Example: one claim, going deeper</div>
            <div className="bubble ai">
              <span className="pill">Level 1</span>
              You listed a MERN book website. What did you build?
            </div>
            <div className="bubble me">A catalog with login, search and a cart, using Express and MongoDB.</div>
            <div className="bubble ai">
              <span className="pill">Level 3</span>
              How did you handle authentication, and where did you store the token?
            </div>
            <div className="bubble me">JWT in an httpOnly cookie, because...</div>
            <div className="bubble ai">
              <span className="pill">Level 4</span>
              What breaks if two users edit the same cart at once?
            </div>
          </div>
        </div>
      </section>

      <section className="section" id="how">
        <div className="container">
          <h2>How it works</h2>
          <div className="horizontal-steps">
            {STEPS.map((s) => (
              <div className="card step-row" key={s.n}>
                <div className="step-num">{s.n}</div>
                <div>
                  <h3>{s.title}</h3>
                  <p className="muted" style={{ margin: 0 }}>{s.text}</p>
                </div>
              </div>
            ))}
          </div>
        </div>
      </section>

      <section className="section soft">
        <div className="container">
          <h2>Built to go deep</h2>
          <div className="horizontal-features">
            {FEATURES.map((f) => (
              <div className="card feature-row" key={f.title}>
                <h3>{f.title}</h3>
                <p className="muted">{f.text}</p>
              </div>
            ))}
          </div>
          <p className="note">You can type or speak every answer, and turn the interviewer's voice off at any time.</p>
        </div>
      </section>

      <section className="section cta">
        <div className="container center">
          <h2>Find the weak spots before the interviewer does.</h2>
          <Link to="/interview" className="btn">Upload your resume</Link>
        </div>
      </section>
    </>
  );
}