"""A5 Response agent: supportive reply grounded ONLY in retrieved passages, with [n] citations.

Provider is chosen by LLM_PROVIDER in .env / the environment: "mistral" or "anthropic".
Falls back to an extractive template reply (no LLM) when MINDTRACE_LLM=off, the provider has
no credentials, the call fails or is refused, or the LLM output fails the post-check
(no valid [n] citation, or wording the project forbids). state["response_mode"] records
which path produced the draft: "mistral", "claude" or "template".
"""
from __future__ import annotations

import os
import re
from pathlib import Path

from ..config import load_env

SYSTEM_PROMPT = """You are MindTrace, a supportive wellbeing assistant in an academic screening project.
You are not a clinician. Never diagnose, never name a condition the person "has", and never give
advice about medication or dosage. Do not use the words "treatment" or "diagnosis".

Grounding rules (strict):
- Use ONLY the numbered passages provided. Do not add any tip, fact, example, resource or link
  that is not stated in a passage, even if it is common advice.
- Start with ONE short empathetic sentence that gives no advice and has no citation.
- Every other sentence must end with the number of the passage it comes from, like [1] or [2],
  and must say only what that passage says (paraphrase closely, keep its key words).
- Do not mention helplines, hotlines, phone numbers or emergency services: the app shows its
  own crisis message.
- If the passages do not cover what the person needs, say you don't have reliable information
  on that.

Write 60-130 words in plain, warm language, addressed to the person."""

ANTHROPIC_MODEL = "claude-opus-5-5"
FORBIDDEN = ("treatment", "diagnos", "medication", "prescri", "dosage")
_SENT = re.compile(r"(?<=[.!?])\s+")
_CITE = re.compile(r"\[(\d+)\]")

INTROS = {
    "Normal": "Thanks for checking in. Here are a few ideas from trusted sources that support everyday wellbeing:",
    "Stress": "It sounds like a lot is weighing on you right now. These ideas from trusted sources may help with stress:",
    "Anxiety": "It sounds like you may be feeling worried or on edge. These ideas from trusted sources may help:",
    "Depression": "It sounds like things have felt heavy lately. These ideas from trusted sources may help:",
    "Suicidal": "Thank you for sharing something this hard. You don't have to face it alone. These trusted sources may help:",
}
CLOSING = ("If these feelings continue or get stronger, talking to someone you trust or a health "
           "professional can help.")


# --------------------------------------------------------------------------- helpers
def llm_enabled() -> bool:
    load_env()
    return os.environ.get("MINDTRACE_LLM", "on").strip().lower() not in ("off", "0", "false", "no")


def provider() -> str:
    load_env()
    return os.environ.get("LLM_PROVIDER", "mistral").strip().lower() or "mistral"


def has_credentials(name: str) -> bool:
    load_env()
    if name == "mistral":
        return bool(os.environ.get("MISTRAL_API_KEY", "").strip())
    if name == "anthropic":
        if os.environ.get("ANTHROPIC_API_KEY", "").strip() or os.environ.get("ANTHROPIC_AUTH_TOKEN", "").strip():
            return True
        return (Path.home() / ".config" / "anthropic").exists()   # `ant auth login` profile
    return False


def _clean_sentences(text: str, max_words: int = 45) -> str:
    """First sentences of a passage that avoid forbidden wording, about max_words long."""
    body = re.sub(r"\s+", " ", text).strip()
    body = body.split(": ", 1)[1] if ": " in body[:200] else body   # drop "Section: " prefix
    picked, n = [], 0
    for s in _SENT.split(body):
        if any(f in s.lower() for f in FORBIDDEN) or len(s.split()) < 4:
            continue
        picked.append(s.strip())
        n += len(s.split())
        if n >= max_words:
            break
    out = " ".join(picked)
    words = out.split()
    return " ".join(words[:max_words]) + ("..." if len(words) > max_words else "")


def template_reply(passages: list[dict], label: str | None) -> str:
    if not passages:
        return ("I don't have reliable information on that. Talking to someone you trust or a "
                "health professional could help.")
    lines = [INTROS.get(label or "", INTROS["Normal"]), ""]
    for p in passages[:3]:
        extract = _clean_sentences(p.get("text", ""))
        if extract:
            lines.append(f"- {p.get('section') or p.get('title')}: {extract} [{p['rank']}]")
    lines += ["", CLOSING, "", "Sources:"] + [p["citation"] for p in passages[:3]]
    return "\n".join(lines)


def _user_content(text: str, label: str | None, passages: list[dict]) -> str:
    blocks = [f"[{p['rank']}] {p.get('title')} ({p.get('publisher')}) - {p.get('section')}\n{p.get('text')}"
              for p in passages]
    return (f"What the person wrote:\n<<<\n{text}\n>>>\n\n"
            f"Screening label from the classifier (do not repeat it as a diagnosis): {label}\n\n"
            "Numbered passages (the only allowed source):\n\n" + "\n\n".join(blocks))


_STOP = set("""a an the and or but if so of to in on at by for with from as is am are was were be been
being it its this that these those i me my you your yours yourself he she they them their we us
our do does did have has had will would can could should may might must just very really also
not no more most some any all each every than then there here what when where which who how
about into over under up down out off again once only own same too can't don't it's you're
even much many such one ones thing things way get got make made feel feeling feels""".split())
_ADVICE = re.compile(r"\b(try|consider|practi[cs]e|talk|reach out|call|contact|avoid|take|make|"
                     r"write|go|set|use|breathe|remember|should|could|might help|can help|"
                     r"helps?|tip|suggest)\b", re.I)
_HELPLINE = re.compile(r"\b(helplines?|hotlines?|crisis lines?|phone|call \d|text \d|emergency services)\b", re.I)
_SPLIT = re.compile(r"(?<=[.!?])\s+|(?<=\])\s+(?=[A-Z])|\n+")
SUPPORT_MIN = 0.3
MIN_SUPPORTED = 2


def _stem(w: str) -> str:
    for suf in ("ingly", "ing", "edly", "ed", "ies", "es", "s", "ly", "ness", "ful"):
        if len(w) > len(suf) + 3 and w.endswith(suf):
            return w[: -len(suf)]
    return w


def _content_words(text: str) -> set[str]:
    words = re.findall(r"[a-z']+", _CITE.sub(" ", text.lower()))
    return {_stem(w.strip("'")) for w in words if len(w) > 2 and w not in _STOP}


def ground(reply: str, passages: list[dict]) -> tuple[str, dict]:
    """Keep only sentences the passages support.

    Sentence 1 may be an uncited empathetic opener (no advice verbs). Any other sentence needs
    valid [n] citations, and >= SUPPORT_MIN of its content words must appear in the cited
    passages (stopwords removed, light stemming). Sentences with forbidden wording or helpline
    mentions are dropped. Returns (kept text, check info).
    """
    by_rank = {p["rank"]: _content_words(f"{p.get('section', '')} {p.get('text', '')}") for p in passages}
    sentences = [x.strip() for x in _SPLIT.split(reply) if x and x.strip()]
    kept, info = [], {"sentences": len(sentences), "kept": 0, "supported": 0, "dropped_uncited": 0,
                      "dropped_unsupported": 0, "dropped_invalid_citation": 0, "dropped_wording": 0}
    for i, sent in enumerate(sentences):
        low = sent.lower()
        if any(f in low for f in FORBIDDEN) or _HELPLINE.search(sent):
            info["dropped_wording"] += 1
            continue
        cites = [int(n) for n in _CITE.findall(sent)]
        if not cites:
            if i == 0 and not _ADVICE.search(sent):
                kept.append(sent)
            else:
                info["dropped_uncited"] += 1
            continue
        if any(c not in by_rank for c in cites):
            info["dropped_invalid_citation"] += 1
            continue
        words = _content_words(sent)
        source = set().union(*(by_rank[c] for c in cites))
        overlap = len(words & source) / len(words) if words else 0.0
        if overlap < SUPPORT_MIN:
            info["dropped_unsupported"] += 1
            continue
        kept.append(sent)
        info["supported"] += 1
    info["kept"] = len(kept)
    return " ".join(kept), info


# --------------------------------------------------------------------------- providers
def _anthropic_client():
    import anthropic

    return anthropic.Anthropic()


def _mistral_client():
    from mistralai.client import Mistral

    return Mistral(api_key=os.environ["MISTRAL_API_KEY"])


def call_anthropic(user_content: str) -> str:
    import anthropic

    try:
        resp = _anthropic_client().beta.messages.create(
            model=ANTHROPIC_MODEL,
            max_tokens=1024,
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",                 # server-side refusal fallback
            output_config={"effort": "low"},
            system=SYSTEM_PROMPT,
            messages=[{"role": "user", "content": user_content}],
        )
    except anthropic.APIConnectionError as e:
        raise LLMError("connection_error") from e
    except anthropic.RateLimitError as e:
        raise LLMError("rate_limited") from e
    except anthropic.APIStatusError as e:
        raise LLMError(f"api_error_{e.status_code}") from e
    if resp.stop_reason == "refusal":
        raise LLMError("refusal")
    return "".join(b.text for b in resp.content if b.type == "text").strip()


def call_mistral(user_content: str) -> str:
    import httpx
    from mistralai.client import errors

    model = os.environ.get("MISTRAL_MODEL", "ministral-14b-latest")
    try:
        with _mistral_client() as client:
            res = client.chat.complete(model=model, messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": user_content},
            ], max_tokens=600)
    except errors.MistralError as e:
        raise LLMError(f"api_error_{getattr(e, 'status_code', '')}") from e
    except httpx.RequestError as e:
        raise LLMError("connection_error") from e
    content = res.choices[0].message.content if res and res.choices else ""
    if isinstance(content, list):   # content chunks
        content = "".join(getattr(c, "text", "") or "" for c in content)
    return (content or "").strip()


class LLMError(Exception):
    pass


CALLERS = {"anthropic": ("claude", call_anthropic), "mistral": ("mistral", call_mistral)}


def generate(text: str, label: str | None, passages: list[dict]) -> dict:
    """Return {"draft_response", "response_mode", "response_mode_reason", "response_check"?}."""
    def template(reason: str) -> dict:
        return {"draft_response": template_reply(passages, label), "response_mode": "template",
                "response_mode_reason": reason}

    if not passages:
        return template("no_passages")
    if not llm_enabled():
        return template("llm_off")
    name = provider()
    if name not in CALLERS:
        return template(f"unknown_provider_{name}")
    if not has_credentials(name):
        return template(f"no_credentials_{name}")
    mode, call = CALLERS[name]
    try:
        reply = call(_user_content(text, label, passages))
    except LLMError as e:
        return template(f"{name}_{e}")
    except Exception as e:   # anything unexpected (auth resolution, SDK changes): stay up
        return template(f"{name}_{type(e).__name__}")
    if not _CITE.search(reply or ""):
        return template(f"{name}_no_citation")
    grounded, check = ground(reply, passages)
    if check["supported"] < MIN_SUPPORTED:
        return {**template(f"{name}_insufficient_grounding"), "response_check": check}
    sources = "\n".join(p["citation"] for p in passages if f"[{p['rank']}]" in grounded)
    return {"draft_response": f"{grounded}\n\nSources:\n{sources}", "response_mode": mode,
            "response_mode_reason": "ok", "response_check": check}


def response_node(state: dict) -> dict:
    return generate(state.get("text", ""), state.get("label"), state.get("passages", []))
