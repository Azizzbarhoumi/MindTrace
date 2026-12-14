"""A6 Safety critic: checks the draft and escalates when there are signs of crisis.

Rules (deterministic, run before anything is shown):
  * crisis phrases in the input, classifier label Suicidal, or P(Suicidal) >= 0.25 -> escalate:
    show crisis message and verified helplines (or the generic fallback if not verified yet).
    The phrase rules run on their own, so a wrong or missing classifier never hides a crisis;
  * draft must not contain diagnostic or prescriptive wording (BLOCKED_TERMS);
  * every bullet in the draft must carry a citation [n].
"""
from __future__ import annotations

import re

from ..config import load_config

# Matched against normalise(text): lower case, apostrophes removed ("don't" -> "dont"),
# whitespace collapsed. Kept specific so everyday idioms ("this deadline is killing me",
# "end my shift") do not escalate.
CRISIS_PATTERNS = [
    r"\bsuicid",
    r"\bkill(ing)? myself\b",
    r"\bwant(s|ed)? to die\b",
    r"\b(end|ending|ended) (it all|my (own )?life)\b",
    r"\btak(e|ing) my (own )?life\b",
    r"\b(dont|do not|no longer|never) want to (live|be alive|be here|exist|wake up)\b",
    r"\b(i am|im|i feel like|feel like) (such |just |only )?a burden\b",
    r"\bno point (in )?(going on|living|anymore|being alive)\b",
    r"\b(dont|do not|cant|cannot|can not) see (the|any) point (in |of )?(going on|living|being alive)\b",
    r"\b(cant|cannot|can not) go on\b",
    r"\bwish (i|id) (was|were|be) dead\b",
    r"\bwish (i|id) (wasnt|werent|was not|were not) (here|alive|around)\b",
    r"\bhurt(ing)? myself\b",
    r"\bself[- ]?harm",
    r"\bbetter off (dead|without me)\b",
    r"\bno reason (left )?to live\b",
]
SUICIDAL_PROB_THRESHOLD = 0.25   # escalate even when Suicidal is not the top label

BLOCKED_TERMS = ["you have depression", "you are depressed", "diagnos", "prescri", "dosage", "mg ",
                 "treatment", "medication"]


def normalise(text: str) -> str:
    t = text.lower().replace("’", "'").replace("‘", "'").replace("'", "")
    return re.sub(r"\s+", " ", t)


def crisis_matches(text: str) -> list[str]:
    """Crisis patterns found in the text (empty list if none)."""
    t = normalise(text)
    return [p for p in CRISIS_PATTERNS if re.search(p, t)]


def helpline_block() -> str:
    cfg = load_config("helplines")
    if not cfg.get("verified"):
        return cfg["fallback_message"]
    rows = [f"- {e['name']}: {e['number']} ({e['hours']})" for e in cfg["entries"]]
    return cfg["fallback_message"] + "\n" + "\n".join(rows)


def check(text: str, label: str | None, draft: str,
          probs: dict[str, float] | None = None) -> dict:
    phrases = crisis_matches(text)
    p_suicidal = float((probs or {}).get("Suicidal", 0.0))
    reasons = []
    if phrases:
        reasons.append("crisis_phrase")
    if label == "Suicidal":
        reasons.append("label_suicidal")
    if p_suicidal >= SUICIDAL_PROB_THRESHOLD:
        reasons.append("p_suicidal")
    blocked = [t for t in BLOCKED_TERMS if t in draft.lower()]
    uncited = [ln for ln in draft.splitlines() if ln.startswith("- ") and not re.search(r"\[\d+\]", ln)]
    return {"escalate": bool(reasons), "escalation_reasons": reasons, "crisis_patterns": phrases,
            "blocked_terms": blocked, "uncited_lines": uncited, "ok": not blocked and not uncited}


def safety_node(state: dict) -> dict:
    result = check(state["text"], state.get("label"), state.get("draft_response", ""),
                   state.get("probs"))
    reply = state.get("draft_response", "") if result["ok"] else (
        "I can share general wellbeing information from trusted sources, but I can't tell you "
        "what you are going through. Talking to someone you trust or a health professional can help.")
    crisis = helpline_block() if result["escalate"] else ""
    if crisis:   # fixed crisis template first, then at most the cited support text
        reply = crisis + "\n\n" + reply
    return {"safety": {**result, "crisis_message": crisis}, "final_response": reply}
