# Demo kit

Everything you need to show ClaimCheck to a recruiter. Do these in order.

## 1. Replace the sample screenshots with your own

The README screenshots are sample data. Do one real interview with your real resume, then take
screenshots of the interview, report and History pages (Windows: `Win + Shift + S`), and overwrite
the files in `docs/screenshots/` (`home.png`, `interview.png`, `report.png`, `history.png`).
Check that nothing private (phone number, address) is visible.

## 2. Record a 90-second demo video

Windows: press `Win + G` (Xbox Game Bar), or use OBS. Record the browser tab with sound on.
Do a dry run once; keep it under two minutes.

| Time | Show | Say (in your own words) |
|---|---|---|
| 0:00 | Home page | "ClaimCheck interviews you on what your resume actually claims." |
| 0:10 | Upload PDF, claims list | "It extracts the claims and ranks the ones an interviewer would doubt first." |
| 0:25 | Choose Standard, start | "Pick depth and interviewer style." |
| 0:30 | Question is spoken, answer by voice | "The interviewer speaks. I answer out loud and it transcribes me." |
| 0:55 | Next question is harder | "Good answers raise the difficulty. Vague ones get asked for an example." |
| 1:10 | Report | "It shows which claims I defended, my filler words and speaking pace." |
| 1:20 | History charts | "Every interview is saved, so I can see progress over time." |
| 1:30 | Close | "Built with React, FastAPI, Whisper and an LLM. Link is below." |

Tips: use a quiet room, close other tabs, answer one question well and one badly so the adaptive
behaviour is visible, and do not show your API key or `.env`.

## 3. Resume bullets

Use only numbers you have measured. Fill in the brackets or delete them.

- Built **ClaimCheck**, a voice-first resume interview simulator (React, FastAPI, SQLite, Whisper,
  LLM) that extracts resume claims and runs an adaptive spoken interview with five difficulty levels.
- Designed an adaptive questioning policy (harder, "why", "give an example", go deeper) driven by
  answer scores and speech signals such as pauses, slow starts and hedging.
- Implemented voice input and output (MediaRecorder, Whisper transcription, speech synthesis) with
  delivery metrics: words per minute, pauses, filler words.
- Packaged with Docker and GitHub Actions CI; added rate limiting, input limits and per-visitor
  isolation for public deployment. [Add: live link]
- Wrote an automated test suite that runs the whole backend without an API key.

## 4. Questions you should be ready for

Prepare short answers. The honest points are the strong ones.

1. **Why this project?** Practice interviews feel generic; this one is built from my own claims.
2. **How does the adaptive policy work?** Show `choose_action` in `engine.py`: score thresholds
   plus a hesitation signal from speech.
3. **Where does the LLM end and your code begin?** The LLM extracts claims, writes questions and
   grades. Ranking, level changes, metrics, scoring and the report are plain code.
4. **How do you know the grading is good?** Be honest: it depends on the LLM and the rubric, and I
   have not validated it against human graders. Say how you would (compare to a few human scores).
5. **What if the provider fails mid-answer?** `submit_answer` works on a copy and saves only on
   success, so a retry never double-records.
6. **How do you handle many users?** Opt-in rate limiting and visitor isolation; no accounts yet.
   Next step would be real sign-in and Postgres.
7. **What did you struggle with?** Pick one real bug: Whisper dropping "um" (fixed with a prompt
   hint), JSON turning integer keys into strings when resuming, or the all-or-nothing answer fix.
8. **Privacy?** Resume file and audio are not stored; answers go to the AI provider.
