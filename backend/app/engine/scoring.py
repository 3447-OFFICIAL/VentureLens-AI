"""Deterministic rules: scoring, thesis fit and committee decisions. No model calls here.

Scoring adapts DealsFlow (arXiv:2610.32380): a factual category backed only by the company's own
documents is capped by stage, and the sceptic pass may only lower a score. The score orders a
review queue. It is not a prediction of returns.
"""

import re

# key -> (title, weight, factual)
CATEGORIES = {
    "team": ("Team", 2.0, False),
    "market": ("Market", 1.5, True),
    "traction": ("Traction", 1.5, True),
    "financials": ("Financials", 1.5, True),
    "competition": ("Competition", 1.5, True),
    "legal": ("Legal and regulatory", 1.0, True),
}
MIN_COVERAGE = 0.5  # share of weight that needs evidence before an overall score is shown
MAX_SCEPTIC_CUT = 20


def stage_ceiling(stage: str) -> int:
    name = (stage or "").lower()
    if any(word in name for word in ("series", "growth", "late")):
        return 60
    if any(word in name for word in ("seed", "angel", "idea", "pre-revenue")):
        return 78
    return 70


def score(categories: dict, stage: str, sceptic: dict | None = None) -> dict:
    """categories: key -> {"rating": int | None, "claims": [{"source_type": ...}]}"""
    ceiling = stage_ceiling(stage)
    scored, total, covered = {}, 0.0, 0.0
    for key, (title, weight, factual) in CATEGORIES.items():
        data = categories.get(key) or {}
        claims = data.get("claims") or []
        rating = data.get("rating")
        item = {"title": title, "weight": weight, "rating": rating, "final": None, "notes": []}
        if not claims or rating is None:
            item["notes"].append("No verified evidence, so this category is not scored.")
        else:
            value = max(0, min(100, int(rating)))
            if factual and all(c["source_type"] == "company" for c in claims) and value > ceiling:
                value = ceiling
                item["notes"].append(f"Capped at {ceiling}: only the company's own documents support it.")
            challenge = (sceptic or {}).get(key)
            if challenge and challenge["score"] < value:
                value = max(value - MAX_SCEPTIC_CUT, challenge["score"], 0)
                item["notes"].append(f"Sceptic lowered it: {challenge['reason']}")
            item["final"] = value
            total += weight * value
            covered += weight
        scored[key] = item
    coverage = covered / sum(w for _, w, _ in CATEGORIES.values())
    overall = round(total / covered, 1) if covered and coverage >= MIN_COVERAGE else None
    return {"score": overall, "coverage": round(coverage, 2), "categories": scored}


def _words(text: str) -> str:
    """Lower-case words with a space at both ends, so "ai" is not found inside "retail"."""
    return f" {' '.join(re.findall(r'[^\W_]+', text.lower()))} "


def thesis_fit(thesis: dict, sector: str | None, stage: str, amount: float | None) -> list[dict]:
    """Compare a deal with the firm's stated thesis. Unset thesis fields are skipped."""
    checks = []
    sectors = [words for s in thesis.get("sectors") or [] if (words := _words(s)).strip()]
    if sectors:
        name = _words(sector or "")
        checks.append({"label": "Sector", "value": sector or "unknown",
                       "fits": bool(name.strip()) and any(s in name or name in s for s in sectors)})
    stages = [s.lower() for s in thesis.get("stages") or []]
    if stages:
        checks.append({"label": "Stage", "value": stage, "fits": stage.lower() in stages})
    low, high = thesis.get("min_check"), thesis.get("max_check")
    if amount and (low or high):
        checks.append({"label": "Cheque size", "value": f"${amount:,.0f}",
                       "fits": (not low or amount >= low) and (not high or amount <= high)})
    return checks


def committee_decision(votes: list[str], quorum: int) -> str:
    cast = [v for v in votes if v != "ABSTAIN"]
    if len(cast) < quorum:
        return "Pending quorum"
    against = cast.count("NO")
    in_favour = len(cast) - against
    if in_favour <= against:
        return "Rejected"
    return "Conditional" if "CONDITIONAL" in cast else "Approved"
