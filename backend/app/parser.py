"""Step 3: resume PDF -> text -> structured claims."""
import pdfplumber

from .llm import ask_json

CLAIM_SYSTEM = """You extract interview-worthy claims from a resume.
Return JSON exactly like:
{"claims": [{"text": str, "type": "skill|project|metric|certification",
             "has_evidence": bool, "vague": bool}]}

Rules:
- A claim is one specific thing the candidate says about themselves
  (a skill, a project, a measured result, a certification).
- has_evidence = true only if the resume backs the claim with a concrete
  project or detail (not just listing a skill name).
- vague = true if it uses buzzwords or has no specifics.
- Return at most 15 claims. Do not invent anything not in the resume."""


def extract_text(file_obj, max_pages: int | None = None) -> str:
    """Read the text from a PDF file object (optionally only the first pages)."""
    with pdfplumber.open(file_obj) as pdf:
        pages = pdf.pages[:max_pages] if max_pages else pdf.pages
        return "\n".join(page.extract_text() or "" for page in pages)


def extract_claims(resume_text: str) -> list[dict]:
    mock = {
        "claims": [
            {"text": "Built a MERN stack book website", "type": "project",
             "has_evidence": True, "vague": False},
            {"text": "Improved model accuracy by 12%", "type": "metric",
             "has_evidence": False, "vague": True},
            {"text": "Proficient in Machine Learning", "type": "skill",
             "has_evidence": False, "vague": True},
            {"text": "Docker", "type": "skill",
             "has_evidence": False, "vague": True},
        ]
    }
    data = ask_json(CLAIM_SYSTEM, resume_text[:12000], mock=mock)
    return data.get("claims", [])
