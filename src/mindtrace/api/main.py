"""FastAPI service.  Run:  uvicorn mindtrace.api.main:app --port 8000"""
from __future__ import annotations

import base64
import binascii
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from ..config import load_env
from ..rag import retrieve

load_env()


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Load the classifier, the Chroma index and the graph once, before the first request.
    from ..agents.graph import build_graph
    from ..agents.response import llm_enabled, provider
    from ..models.classifier import predict

    build_graph()
    predict("warm-up")
    retrieve("warm-up", k=1)
    app.state.ready = True
    app.state.llm = provider() if llm_enabled() else "off"
    yield


app = FastAPI(title="MindTrace API", version="0.2.0", lifespan=lifespan,
              description="Academic screening and support aid. It does not tell anyone what condition they have "
                          "and is not a medical device.")


class AnalyzeRequest(BaseModel):
    text: str = ""
    user_id: str = "demo"
    image_base64: str | None = None      # optional screenshot (PNG/JPEG), base64
    history: list[float] | None = None   # optional override of the stored history
    persist: bool = True                 # store the result in the history DB


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "models_loaded": bool(getattr(app.state, "ready", False)),
            "llm_provider": getattr(app.state, "llm", None)}


@app.get("/retrieve")
def retrieve_endpoint(q: str, k: int = 4, label: str | None = None) -> list[dict]:
    return retrieve(q, k=k, label=label)


@app.post("/analyze")
def analyze_endpoint(req: AnalyzeRequest) -> dict:
    from ..agents.graph import analyze

    image = None
    if req.image_base64:
        b64 = req.image_base64.split(",", 1)[1] if req.image_base64.startswith("data:") else req.image_base64
        try:
            image = base64.b64decode(b64, validate=True)
        except (binascii.Error, ValueError):
            raise HTTPException(status_code=400, detail="image_base64 is not valid base64")
    if not req.text.strip() and not image:
        raise HTTPException(status_code=400, detail="Send text and/or image_base64.")
    try:
        return analyze(req.text, req.user_id, image_bytes=image, history=req.history,
                       persist=req.persist)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))


# British spelling kept for older clients.
app.post("/analyse", include_in_schema=False)(analyze_endpoint)


@app.get("/history/{user_id}")
def history_endpoint(user_id: str, limit: int = 200) -> dict:
    from ..agents.temporal import analyse_trend
    from ..utils.history import get_history

    rows = get_history(user_id, limit)
    trend = analyse_trend([r["risk_score"] for r in rows[:-1]], rows[-1]["risk_score"]) if rows else None
    return {"user_id": user_id, "entries": rows, "trend": trend}
