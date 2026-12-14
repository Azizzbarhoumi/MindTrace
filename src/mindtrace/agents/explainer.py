"""A4 Explainer: why did the classifier choose this label?

Integrated Gradients (captum LayerIntegratedGradients on the word-embedding layer, 32 steps,
[PAD] baseline) on the active PEFT classifier, for the predicted class. WordPiece scores are
summed into whole words; we return the top words, character spans to highlight and a one-line
rationale. If IG takes longer than IG_TIME_LIMIT seconds, later calls use occlusion instead
(remove each word, measure the drop in the predicted-class probability).
"""
from __future__ import annotations

import re
import time

IG_STEPS = 32
IG_TIME_LIMIT = 5.0
TOP_K = 8
_state = {"method": "integrated_gradients"}

_WORD = re.compile(r"\w", re.UNICODE)
# Function words are left out of the top words / highlights (they carry little meaning).
STOPWORDS = set("""a an the and or but if so of to in on at by for with from as is am are was were be
been being it its this that these those i me my you your he she they them their we us our
do does did have has had will would can could should just very really""".split())


def _words_from_tokens(text: str, enc, token_scores: list[float]) -> list[dict]:
    """Merge sub-word token scores into words using the fast tokenizer's word ids."""
    words: dict[int, dict] = {}
    offsets = enc["offset_mapping"][0].tolist()
    for i, wid in enumerate(enc.word_ids(0)):
        if wid is None:
            continue
        start, end = offsets[i]
        w = words.setdefault(wid, {"start": start, "end": end, "score": 0.0})
        w["start"], w["end"] = min(w["start"], start), max(w["end"], end)
        w["score"] += token_scores[i]
    # Re-join pieces with no space between them ("can", "'", "t" -> "can't").
    merged: list[dict] = []
    for w in sorted(words.values(), key=lambda w: w["start"]):
        if merged and w["start"] <= merged[-1]["end"]:
            merged[-1]["end"] = max(merged[-1]["end"], w["end"])
            merged[-1]["score"] += w["score"]
        else:
            merged.append(dict(w))
    out = []
    for w in merged:
        start, end = w["start"], w["end"]
        while start < end and not text[start].isalnum():     # trim edge punctuation
            start += 1
        while end > start and not text[end - 1].isalnum():
            end -= 1
        if start < end:
            out.append({**w, "start": start, "end": end, "word": text[start:end]})
    return out


def _integrated_gradients(text: str, target_id: int):
    import torch
    from captum.attr import LayerIntegratedGradients

    from ..models.classifier import _load_model

    tokenizer, model, device, max_length = _load_model()
    enc = tokenizer(text, truncation=True, max_length=max_length, return_tensors="pt",
                    return_offsets_mapping=True)
    input_ids = enc["input_ids"].to(device)
    mask = enc["attention_mask"].to(device)
    special = torch.tensor(tokenizer.get_special_tokens_mask(
        enc["input_ids"][0].tolist(), already_has_special_tokens=True), device=device).bool()
    baseline = torch.where(special, input_ids[0], torch.tensor(tokenizer.pad_token_id, device=device))
    baseline = baseline.unsqueeze(0)

    def forward(ids, attention_mask):
        return torch.softmax(model(input_ids=ids, attention_mask=attention_mask).logits.float(), -1)

    emb = model.get_base_model().get_input_embeddings()
    lig = LayerIntegratedGradients(forward, emb)
    attr = lig.attribute(input_ids, baselines=baseline, target=target_id,
                         additional_forward_args=(mask,), n_steps=IG_STEPS, internal_batch_size=8)
    scores = attr.sum(dim=-1)[0].detach().float().cpu().tolist()
    return _words_from_tokens(text, enc, scores)


def _occlusion(text: str, target_id: int):
    import torch

    from ..models.classifier import _load_model

    tokenizer, model, device, max_length = _load_model()
    enc = tokenizer(text, truncation=True, max_length=max_length, return_tensors="pt",
                    return_offsets_mapping=True)
    words = _words_from_tokens(text, enc, [0.0] * enc["input_ids"].shape[1])
    variants = [text] + [text[:w["start"]] + text[w["end"]:] for w in words]
    batch = tokenizer(variants, truncation=True, max_length=max_length, padding=True,
                      return_tensors="pt").to(device)
    with torch.no_grad():
        p = torch.softmax(model(**batch).logits.float(), -1)[:, target_id].cpu().tolist()
    for w, pw in zip(words, p[1:]):
        w["score"] = p[0] - pw
    return words


def explain(text: str, label: str, method: str | None = None) -> dict:
    from ..models.classifier import LABEL2ID

    method = method or _state["method"]
    t0 = time.time()
    if method == "integrated_gradients":
        words = _integrated_gradients(text, LABEL2ID[label])
        if time.time() - t0 > IG_TIME_LIMIT:
            _state["method"] = "occlusion"      # too slow here: use occlusion from now on
    else:
        words = _occlusion(text, LABEL2ID[label])
    seconds = round(time.time() - t0, 3)

    positive = sorted((w for w in words if w["score"] > 0
                       and re.sub(r"\W", "", w["word"].lower()) not in STOPWORDS),
                      key=lambda w: -w["score"])[:TOP_K]
    top_score = positive[0]["score"] if positive else 1.0
    highlights = sorted(
        ({"start": w["start"], "end": w["end"], "word": w["word"], "score": round(w["score"], 5),
          "weight": round(w["score"] / top_score, 3)} for w in positive),
        key=lambda h: h["start"])
    top_words = [{"word": w["word"], "score": round(w["score"], 5)} for w in positive]
    if top_words:
        names = ", ".join(f'"{w["word"]}"' for w in top_words[:3])
        rationale = f"The words {names} pushed the model toward {label}."
    else:
        rationale = f"No single word stood out; the model read the text as a whole as {label}."
    return {"label": label, "method": method, "top_words": top_words, "highlights": highlights,
            "rationale": rationale, "seconds": seconds}


def explainer_node(state: dict) -> dict:
    if not state.get("label") or not state.get("text"):
        return {"explanation": {"top_words": [], "highlights": [], "rationale": ""}}
    try:
        return {"explanation": explain(state["text"], state["label"])}
    except Exception as e:  # never block the reply on the explainer
        return {"explanation": {"top_words": [], "highlights": [], "method": "error",
                                "rationale": "Explanation unavailable.", "error": type(e).__name__}}
