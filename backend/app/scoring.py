"""Step 4: decide which resume claims an interviewer is most likely to probe.

Pure Python, no LLM. Higher score = more likely to be grilled first.
You can tune the weights as you see how real resumes behave.
"""
import re

BUZZWORDS = [
    "expert", "proficient", "strong", "passionate", "hands-on",
    "cutting-edge", "state-of-the-art", "advanced", "optimized", "scalable",
]


def scrutiny_score(claim: dict) -> int:
    score = 0
    if claim.get("vague"):
        score += 3
    if not claim.get("has_evidence"):
        score += 3

    kind = claim.get("type")
    if kind == "metric":
        score += 3  # numbers always get questioned
    elif kind == "project":
        score += 2
    elif kind == "skill":
        score += 1

    text = claim.get("text", "").lower()
    score += sum(1 for word in BUZZWORDS if word in text)
    if re.search(r"\d+\s?%|\d+x", text):
        score += 2
    return score


def rank_claims(claims: list[dict]) -> list[dict]:
    ranked = []
    for c in claims:
        item = dict(c)
        item["scrutiny"] = scrutiny_score(c)
        ranked.append(item)
    ranked.sort(key=lambda c: c["scrutiny"], reverse=True)
    return ranked
