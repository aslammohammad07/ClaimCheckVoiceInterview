# ClaimCheck: Voice-First Resume Interview Simulator

Upload your resume. ClaimCheck finds the claims an interviewer is most likely to question, then
interviews you on them out loud. Follow-up questions get harder when you answer well, and every
interview is saved so you can track your progress.

![Home page](docs/screenshots/home.png)

> **About the screenshots:** they were made with a stand-in AI so the pages could be captured
> without a key. The questions, scores and the older History rows are **sample data**. Replace them
> with your own screenshots (see `docs/DEMO.md`) before showing this to anyone.

## What it does

- **Reads your resume** (PDF) and ranks claims by how much scrutiny they would get: vague skills and
  unproven numbers come first.
- **Interviews you adaptively.** Five difficulty levels per claim. Strong answers go up a level;
  hedging gets a "why?"; vague answers get a request for an example. Quick, Standard and Deep
  sessions (up to 30 questions) with a behavioral round at the end. Three interviewer styles.
- **The interviewer speaks** (browser text-to-speech) and you **answer by voice**. Speech is turned
  into text you can correct. Hands-free mode starts recording after each question.
- **Measures delivery:** words per minute, long pauses, slow starts, filler words and hedging.
- **Report and History:** per-claim result, what to work on, full transcript, and trend charts of
  correctness and speaking pace across interviews.

| Interview | Report | History |
|---|---|---|
| ![Interview](docs/screenshots/interview.png) | ![Report](docs/screenshots/report.png) | ![History](docs/screenshots/history.png) |

## How it works

```mermaid
flowchart LR
  B["Browser<br/>React + Vite<br/>mic recorder, speech synthesis"] -->|"PDF"| API
  B -->|"audio"| API
  B -->|"typed or transcribed answer"| API
  subgraph API["FastAPI backend"]
    P["parser.py<br/>PDF to claims"] --> S["scoring.py<br/>rank by scrutiny"]
    S --> E["engine.py<br/>levels, adaptive policy,<br/>report"]
    SP["speech.py<br/>pace, pauses"] --> E
    L["limits.py<br/>rate limit, size limits,<br/>visitor isolation"]
  end
  E <--> DB[("SQLite<br/>via SQLAlchemy")]
  P --> LLM["Groq chat model<br/>(OpenAI-compatible API)"]
  E --> LLM
  SP --> W["Groq Whisper"]
```

The LLM is used for three jobs only: extracting claims, writing the next question, and grading an
answer. Everything else (which claim next, when to go harder, speech metrics, scores, report) is
plain code you can read and test. The whole backend runs in a mock mode with no API key, which is
what the automated tests use.

## Run it on your computer

Needs Python 3.12+ and Node 20+. A free [Groq](https://console.groq.com/keys) key.

**Window 1: backend (PowerShell)**

```powershell
cd D:\AiVoiceInterviwer\claimcheck\backend
venv\Scripts\activate
pip install -r requirements.txt
python -m uvicorn app.main:app --reload
```

`backend\.env`:

```
LLM_API_KEY=gsk_your_key
LLM_BASE_URL=https://api.groq.com/openai/v1
LLM_MODEL=openai/gpt-oss-20b
MOCK_LLM=0
```

Optional: `STT_MODEL`, `STT_LANGUAGE`, `STT_API_KEY`, `STT_BASE_URL`, `DATABASE_URL`. Restart the
backend after editing `.env`.

**Window 2: website**

```powershell
cd D:\AiVoiceInterviwer\claimcheck\frontend
npm install
npm run dev
```

Open **http://localhost:5173** in Chrome or Edge.

**With Docker instead:** `docker compose up --build`, then open http://localhost:8000.
See [docs/DEPLOY.md](docs/DEPLOY.md) for Docker and for putting it on a public link.

## Tests

```powershell
cd backend
pip install reportlab
$env:MOCK_LLM="1"; python tests/smoke_test.py
```

Covers all three depths, voice metrics, saving and resuming after a restart, early end, deleting,
failed-answer retry, visitor isolation, rate limiting, size limits and the database upgrade.
Uses a temporary database. The same test runs on every push through GitHub Actions
(`.github/workflows/ci.yml`), together with a website build and a Docker build.

## Public deployment settings (all off by default)

| Variable | Effect |
|---|---|
| `ISOLATE_VISITORS=1` | Each browser sees only its own History. |
| `RATE_LIMIT_PER_MIN=20` | Per-IP limit on resume, start, answer and transcribe. |
| `TRUST_PROXY=1` | Use `X-Forwarded-For` for the IP when behind a host's proxy. |

Always on: resume 5 MB and first 6 pages, answers 4000 characters, 30 claims. These do not make
the site private: there are no accounts. See [docs/DEPLOY.md](docs/DEPLOY.md).

## Where things are

| File | What it does |
|---|---|
| `backend/app/engine.py` | Levels, adaptive policy, report, saving, all-or-nothing answers. |
| `backend/app/parser.py`, `scoring.py` | PDF to claims, and ranking them. |
| `backend/app/speech.py` | Whisper call, pace and pause metrics. |
| `backend/app/llm.py` | The only place that calls the chat LLM. Friendly error messages. |
| `backend/app/db.py` | SQLite tables, save, load, list, delete, upgrade. |
| `backend/app/limits.py` | Rate limit, size limits, visitor isolation. |
| `backend/app/main.py` | API endpoints and website serving. |
| `frontend/src/pages/` | Home, Interview, Report, History. |
| `frontend/src/useSpeech.js`, `useRecorder.js` | Interviewer voice and microphone. |
| `frontend/src/components/LineChart.jsx` | SVG chart with hover, keyboard focus and a table view. |
| `Dockerfile`, `docker-compose.yml` | Container packaging. |

## Your data

- Saved in the database: claims found in your resume, questions, answers, scores and speech metrics.
  **The resume PDF and your audio are not stored.**
- Text of your answers and your audio are sent to Groq to be graded and transcribed.
- The database file is ignored by git. To start over, delete `backend/claimcheck.db`.

## Troubleshooting

- **No voice from the interviewer:** check the toggle, your volume, and try Edge.
- **Hands-free did not start recording:** it only starts when the answer box is empty.
- **"The speech model ... was not found":** set `STT_MODEL` in `.env` and restart the backend.
- **Microphone problems:** click the lock icon in the address bar and allow the microphone.
- **History is empty:** only interviews with at least one answer are listed.

## Known limits

- No accounts. `ISOLATE_VISITORS` separates browsers but is not a login.
- Scanned-image PDFs are rejected (no OCR).
- Grading quality depends on the LLM and the rubric in `EVAL_SYSTEM` (`engine.py`).
- Voice quality depends on the voices installed in your browser.
- Docker files were verified by running the app in the container's folder layout, but the image
  itself has not been built in the environment where this was written.
