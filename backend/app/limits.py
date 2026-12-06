"""Phase 4: optional protections for a public deployment.

Everything here is OFF by default, so running on your own computer behaves exactly
as before. Switch on with environment variables:

  ISOLATE_VISITORS=1     each browser only sees its own interviews (needs no sign-in:
                         the website sends a random id it keeps in localStorage)
  RATE_LIMIT_PER_MIN=20  max requests per minute per IP on the costly endpoints
                         (resume, answer, transcribe, start). 0 = off.
  TRUST_PROXY=1          read the visitor IP from X-Forwarded-For (set this on hosts
                         that put a proxy in front of the app, e.g. Render)

The visitor id is not a password: it keeps honest visitors apart, nothing more.
"""
import os
import re
import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request

MAX_RESUME_BYTES = 5 * 1024 * 1024
MAX_PDF_PAGES = 6
MAX_ANSWER_CHARS = 4000
MAX_CLAIMS = 30
MAX_CLAIM_CHARS = 300

_ID_OK = re.compile(r"^[A-Za-z0-9_-]{8,64}$")
_hits: dict[str, deque] = defaultdict(deque)


def isolate() -> bool:
    return os.getenv("ISOLATE_VISITORS", "0") == "1"


def rate_limit_per_min() -> int:
    try:
        return int(os.getenv("RATE_LIMIT_PER_MIN", "0") or 0)
    except ValueError:
        return 0


def client_id(request: Request) -> str | None:
    """The visitor id from the X-Client-Id header, or None if missing or malformed."""
    cid = request.headers.get("x-client-id", "")
    return cid if _ID_OK.match(cid) else None


def client_ip(request: Request) -> str:
    if os.getenv("TRUST_PROXY", "0") == "1":
        fwd = request.headers.get("x-forwarded-for", "")
        if fwd:
            return fwd.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def check_rate(request: Request) -> None:
    """Raise 429 when this IP has made too many costly requests in the last minute."""
    limit = rate_limit_per_min()
    if limit <= 0:
        return
    ip, now = client_ip(request), time.monotonic()
    q = _hits[ip]
    while q and now - q[0] > 60:
        q.popleft()
    if len(q) >= limit:
        raise HTTPException(429, "Too many requests. Please wait a minute and try again.")
    q.append(now)
    if len(_hits) > 5000:   # keep memory bounded
        for k in [k for k, v in _hits.items() if not v or now - v[-1] > 60]:
            _hits.pop(k, None)


def reset_rate() -> None:
    _hits.clear()


def require_owner(request: Request, session: dict) -> None:
    """With isolation on, a visitor may only touch their own interviews.
    Interviews with no owner (made before isolation was switched on) stay open.
    A wrong owner gets 404, so ids cannot be probed."""
    if not isolate():
        return
    owner = session.get("owner")
    if owner and owner != client_id(request):
        raise HTTPException(404, "Interview not found. It may have been deleted.")


def clean_claims(claims: list[dict]) -> list[dict]:
    """Keep only the fields the engine uses, trim lengths, cap the count."""
    out = []
    for c in claims[:MAX_CLAIMS]:
        text = str(c.get("text", "")).strip()[:MAX_CLAIM_CHARS]
        if not text:
            continue
        item = {"text": text, "type": str(c.get("type", "skill"))[:20],
                "has_evidence": bool(c.get("has_evidence", False)),
                "vague": bool(c.get("vague", False))}
        for k in ("scrutiny",):
            if isinstance(c.get(k), (int, float)):
                item[k] = c[k]
        out.append(item)
    return out
