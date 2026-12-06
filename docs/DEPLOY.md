# Deploying ClaimCheck

Three ways to run it, from easiest to most public.

| Way | Good for | Cost |
|---|---|---|
| 1. Your computer (see README) | Daily practice | Free |
| 2. Docker on your computer | Proving it is packaged, one command | Free |
| 3. A public link | Putting it on your resume | Free tiers exist, with limits below |

## 2. Docker

Needs Docker Desktop (Windows: it uses WSL 2; start it before running the commands).

```powershell
cd D:\AiVoiceInterviwer\claimcheck
copy backend\.env.example backend\.env     # then put your Groq key in backend\.env
docker compose up --build
```

Open **http://localhost:8000**. Interviews are kept in a Docker volume called
`claimcheck-data`, so they survive restarts. `docker compose down -v` deletes them.

Note: the Docker files were checked by starting the app in the exact container folder
layout, but the image itself could not be built where this project was written (no Docker
daemon there). If `docker compose up --build` shows an error, send it to me.

## 3. A public link

### Before you share a link, read this

- **Your Groq key pays for every visitor.** Groq's free tier has its own rate limits, shared by
  everyone using your key. Turn on the protections below and share the link sparingly.
- **Never put the key in the code or the Dockerfile.** Set it as a secret or environment
  variable in the host's dashboard.
- Visitors' answers go through Groq and are saved in your database. Say so on your page
  if strangers will use it.

### Settings for a public site

| Variable | Value | Why |
|---|---|---|
| `LLM_API_KEY` | your key | secret |
| `LLM_BASE_URL` | `https://api.groq.com/openai/v1` | |
| `LLM_MODEL` | `openai/gpt-oss-20b` | |
| `MOCK_LLM` | `0` | |
| `ISOLATE_VISITORS` | `1` | each browser sees only its own History |
| `RATE_LIMIT_PER_MIN` | `20` | per IP, on the costly endpoints |
| `TRUST_PROXY` | `1` | hosts put a proxy in front, so read the real IP |

Fixed limits built in: resume 5 MB and first 6 pages, answers 4000 characters, 30 claims.

`ISOLATE_VISITORS` uses a random id stored in each browser. It keeps honest visitors apart; it
is not a login. Add real sign-in if the data matters.

### Option A: Render (Docker, from GitHub)

Facts from [Render's free-tier page](https://render.com/docs/free), checked on 6 Dec 2026:

- A free web service **spins down after 15 minutes without traffic**; waking takes about a minute.
- 750 free instance hours per month per workspace.
- **No persistent disk, and the filesystem is wiped on every restart, redeploy and spin-down.**
  So with SQLite, History disappears. For a demo that is acceptable; for lasting history use a
  hosted Postgres (set `DATABASE_URL`, add the driver such as `psycopg[binary]` to
  `backend/requirements.txt`).
- That page does not say whether free services can use a Dockerfile. Check Render's current
  docs when you create the service. If Docker is not offered on free, use a paid instance or Option B.

Steps: push to GitHub, then in Render create a **Web Service** from the repository, pick the
**Docker** runtime, add the variables above, and set the health check path to `/health`.
Render provides the `PORT`; the Dockerfile already follows it.

### Option B: Hugging Face Spaces (Docker)

Facts from [the Docker Spaces docs](https://huggingface.co/docs/hub/spaces-sdks-docker):

- Add this block at the very top of `README.md` in the Space's repository:

  ```yaml
  ---
  title: ClaimCheck
  sdk: docker
  app_port: 8000
  ---
  ```
  (7860 is the default port; `app_port: 8000` matches this Dockerfile.)
- The container runs as user ID 1000 (the Dockerfile uses that).
- **Data on disk is lost when the Space restarts.** Persistent storage is a separate paid
  feature (a Storage Bucket mounted at `/data`); the docs do not say what free Spaces include.
- Put the variables above in the Space's **Secrets** (for the key) and **Variables**.
- Microphone access needs HTTPS, which Spaces provides.

### What I could not check

Pricing and limits change. I could not confirm Render's Docker support on the free plan, or what
Hugging Face's free tier includes for storage. Read the linked pages before you rely on them.

## Checking a live site

1. Open `/health`: it should show `{"status":"ok"}`.
2. Upload a resume, answer one question by voice, refresh the page (the interview should continue).
3. Open the site in a private window: History should be empty (isolation works).
