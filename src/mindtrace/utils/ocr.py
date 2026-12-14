"""Screenshot -> text.

OCR_PROVIDER (in .env):
  easyocr (default) - runs locally; GPU if torch sees CUDA. EasyOCR cannot mix Arabic and French
                      in one reader, so a Latin reader (en, fr) runs first and an Arabic reader
                      (ar, en) adds any confident Arabic-script lines.
  mistral           - Mistral OCR API. Sends the image to Mistral, so it is OFF by default and
                      only used with a MISTRAL_API_KEY; any error falls back to EasyOCR.
image_to_text() returns {"text", "confidence", "provider", "fallback_reason"?}.
"""
from __future__ import annotations

import base64
import os
import re
from functools import lru_cache

from ..config import load_env

ARABIC = re.compile(r"[؀-ۿݐ-ݿﭐ-﷿ﹰ-﻿]")
ARABIC_MIN_CONF = 0.4
MISTRAL_OCR_MODEL = "mistral-ocr-latest"


def ocr_provider() -> str:
    load_env()
    return os.environ.get("OCR_PROVIDER", "easyocr").strip().lower() or "easyocr"


@lru_cache(maxsize=4)
def _reader(langs: tuple[str, ...]):
    import easyocr
    import torch

    return easyocr.Reader(list(langs), gpu=torch.cuda.is_available(), verbose=False)


def _read(image_bytes: bytes, langs: tuple[str, ...]) -> list[tuple[str, float]]:
    # detail=1 -> [(box, text, confidence)], top-to-bottom reading order
    return [(t.strip(), float(c)) for _, t, c in _reader(langs).readtext(image_bytes, detail=1)
            if t.strip()]


def easyocr_text(image_bytes: bytes) -> dict:
    load_env()
    langs = {s.strip() for s in os.environ.get("OCR_LANGS", "en,fr,ar").split(",") if s.strip()}
    segments = _read(image_bytes, ("en", "fr"))
    if "ar" in langs:
        arabic = [(t, c) for t, c in _read(image_bytes, ("ar", "en"))
                  if ARABIC.search(t) and c >= ARABIC_MIN_CONF]
        segments += arabic
    text = " ".join(t for t, _ in segments)
    conf = sum(c for _, c in segments) / len(segments) if segments else 0.0
    return {"text": text, "confidence": round(conf, 3), "provider": "easyocr"}


def mistral_text(image_bytes: bytes, mime: str = "image/png") -> dict:
    from mistralai.client import Mistral

    data_url = f"data:{mime};base64,{base64.b64encode(image_bytes).decode('ascii')}"
    with Mistral(api_key=os.environ["MISTRAL_API_KEY"]) as client:
        res = client.ocr.process(model=MISTRAL_OCR_MODEL,
                                 document={"type": "image_url", "image_url": data_url})
    text = "\n".join(p.markdown for p in res.pages).strip()
    return {"text": text, "confidence": None, "provider": "mistral"}


def _mime(image_bytes: bytes) -> str:
    if image_bytes[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if image_bytes[:4] == b"RIFF" and image_bytes[8:12] == b"WEBP":
        return "image/webp"
    return "image/png"


def image_to_text(image_bytes: bytes) -> dict:
    if ocr_provider() == "mistral":
        if not os.environ.get("MISTRAL_API_KEY", "").strip():
            return {**easyocr_text(image_bytes), "fallback_reason": "no_mistral_key"}
        try:
            out = mistral_text(image_bytes, _mime(image_bytes))
            if out["text"]:
                return out
            reason = "mistral_empty"
        except Exception as e:   # network, quota, SDK error: stay local
            reason = f"mistral_{type(e).__name__}"
        return {**easyocr_text(image_bytes), "fallback_reason": reason}
    return easyocr_text(image_bytes)
