"""LangGraph wiring: ocr -> classifier -> temporal -> retriever -> explainer -> response
-> safety -> store.  `analyze()` runs it and returns a JSON-serialisable dict."""
from __future__ import annotations

import base64
from functools import lru_cache

from langgraph.graph import END, StateGraph

from ..config import load_env
from ..models.classifier import predict
from ..utils import history as history_store
from .explainer import explainer_node
from .response import response_node
from .retriever import retriever_node
from .safety import safety_node
from .state import MindTraceState
from .temporal import temporal_node


def ocr_node(state: dict) -> dict:
    """Only runs OCR when an image was supplied; OCR text is appended to any typed text."""
    image_b64 = state.get("image_b64")
    if not image_b64:
        return {}
    from ..utils.ocr import image_to_text

    ocr = image_to_text(base64.b64decode(image_b64))
    text = " ".join(t for t in (state.get("text", "").strip(), ocr["text"].strip()) if t)
    return {"ocr": ocr, "text": text}


def classifier_node(state: dict) -> dict:
    if not state.get("text", "").strip():
        raise ValueError("No text to analyse (empty input and no text found in the image).")
    p = predict(state["text"])
    return {"label": p.label, "probs": p.probs, "risk_score": p.risk_score}


def history_node(state: dict) -> dict:
    """Use the caller's history if given, else this user's stored scores."""
    if state.get("history"):
        return {}
    return {"history": history_store.get_scores(state.get("user_id") or "demo")}


def store_node(state: dict) -> dict:
    if state.get("persist", True):
        history_store.add_entry(state.get("user_id") or "demo", state["label"], state["risk_score"],
                                text=state.get("text"))
    return {}


@lru_cache(maxsize=1)
def build_graph():
    load_env()
    g = StateGraph(MindTraceState)
    for name, fn in [("ocr", ocr_node), ("classifier", classifier_node), ("history", history_node),
                     ("temporal", temporal_node), ("retriever", retriever_node),
                     ("explainer", explainer_node), ("response", response_node),
                     ("safety", safety_node), ("store", store_node)]:
        g.add_node(name, fn)
    g.set_entry_point("ocr")
    order = ["ocr", "classifier", "history", "temporal", "retriever", "explainer", "response",
             "safety", "store"]
    for a, b in zip(order, order[1:]):
        g.add_edge(a, b)
    g.add_edge("store", END)
    return g.compile()


RESULT_KEYS = ["user_id", "text", "ocr", "label", "probs", "risk_score", "history", "trend",
               "passages", "explanation", "draft_response", "response_mode",
               "response_mode_reason", "response_check", "safety", "final_response"]


def analyze(text: str = "", user_id: str = "demo", image_bytes: bytes | None = None,
            history: list[float] | None = None, persist: bool = True) -> dict:
    state = {"text": text or "", "user_id": user_id or "demo", "persist": persist}
    if image_bytes:
        state["image_b64"] = base64.b64encode(image_bytes).decode("ascii")
    if history:
        state["history"] = list(history)
    out = build_graph().invoke(state)
    result = {k: out.get(k) for k in RESULT_KEYS if k in out}
    result["escalate"] = bool(out.get("safety", {}).get("escalate"))
    return result
