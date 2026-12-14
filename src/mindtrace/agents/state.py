"""Shared LangGraph state passed between the agents."""
from __future__ import annotations

from typing import TypedDict


class MindTraceState(TypedDict, total=False):
    user_id: str
    text: str                          # input text (typed, or OCR from a screenshot)
    image_b64: str                     # optional screenshot (base64)
    ocr: dict                          # OCR text, confidence, provider
    persist: bool                      # store this result in the history DB
    history: list[float]               # previous risk scores for this user, oldest first
    label: str                         # A1
    probs: dict[str, float]            # A1
    risk_score: float                  # A1
    trend: dict                        # A2: moving_average, slope, deteriorating
    passages: list[dict]               # A3: retrieve() results with citations
    explanation: dict                  # A4: top tokens / rationale
    draft_response: str                # A5
    response_mode: str                 # A5: mistral | claude | template
    response_mode_reason: str          # A5: why that mode
    response_check: dict               # A5: grounding check (sentences kept/dropped)
    safety: dict                       # A6: flags, escalate, helplines
    final_response: str                # A6 approved output
