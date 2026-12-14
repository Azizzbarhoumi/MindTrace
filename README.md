# MindTrace

Explainable mental-health **screening and support** assistant (academic project, 2 students).
MindTrace flags possible signs of stress, anxiety, depression or suicidal ideation in text,
explains why, tracks change over time, and replies with supportive information grounded in
trusted public sources. **It is a screening aid only: it does not diagnose and is not a
substitute for a health professional.**

## Architecture

Input text or screenshot (OCR) → LangGraph pipeline:

| Agent | Role | Code |
|---|---|---|
| A1 Classifier | LoRA fine-tuned DistilBERT/MentalBERT, 5 classes: Normal, Stress, Anxiety, Depression, Suicidal | `src/mindtrace/models/classifier.py` |
| A2 Temporal | moving average, slope, deterioration flag over risk scores | `src/mindtrace/agents/temporal.py` |
| A3 Retriever | Chroma RAG over curated NHS / NIMH / WHO pages, cited chunks | `src/mindtrace/rag/` |
| A4 Explainer | token attributions + plain-language rationale | `src/mindtrace/agents/explainer.py` |
| A5 Response | reply grounded only in retrieved passages, with [n] citations | `src/mindtrace/agents/response.py` |
| A6 Safety critic | crisis escalation, blocks diagnostic wording, enforces citations | `src/mindtrace/agents/safety.py` |

Served by FastAPI (`src/mindtrace/api/main.py`) and a React journal page (`frontend/`, built with the Astryx design system).

## Repo layout

```
configs/                 rag.yaml, model.yaml, temporal.yaml, helplines.yaml
data/raw/                Kaggle CSV goes here (not committed)
data/processed/          splits + Chroma index (not committed)
data/knowledge_base/     docs/ (curated sources), manual/ (WHO PDFs), sources.yaml
notebooks/               EDA, LoRA training, evaluation
scripts/                 fetch_sources.py, make_sources_table.py
src/mindtrace/           data, models, agents, rag, api, utils
frontend/                React + Vite journal page (talks to the API through /api)
tests/                   pytest
SOURCES.md               knowledge-base sources, licences, dates
```

## Setup

```bash
python -m venv .venv
.venv\Scripts\activate          # Windows  (source .venv/bin/activate on macOS/Linux)
pip install -r requirements.txt
pip install -e .
```

## Run

1. Start the API on port 8010 (port 8000 is often taken on Windows):

   ```bash
   .venv\Scripts\python.exe -m uvicorn mindtrace.api.main:app --host 127.0.0.1 --port 8010
   ```

2. In another terminal, start the journal page (Node 22.13 or later):

   ```bash
   cd frontend
   npm install      # first time only
   npm run dev
   ```

3. Open http://127.0.0.1:5173/. The page sends check-ins to the API through the `/api` proxy.

## Knowledge base (A3)

17 sources are already in `data/knowledge_base/docs/` (see `SOURCES.md`).

```bash
python scripts/fetch_sources.py       # optional: download the large WHO PDFs into manual/
python -m mindtrace.rag.index --stats # chunk statistics
python -m mindtrace.rag.index         # build the Chroma index in data/processed/chroma
python -m mindtrace.rag.retriever "how can I cope with exam stress?"
```

```python
from mindtrace.rag import retrieve
retrieve("breathing exercise to calm down", k=3)                 # list of cited chunks
retrieve("I don't want to live anymore", k=3, label="Suicidal")  # boosts safety content
```

Chunks are ~300-500 words with 60-word overlap, each carrying title, publisher, URL, section
and licence. Embeddings default to Chroma's ONNX `all-MiniLM-L6-v2` (no torch needed);
set `embeddings.model` in `configs/rag.yaml` to any sentence-transformers model to switch.
Queries further than `max_distance` from every chunk return `[]`, so off-topic questions
get no made-up grounding.

## Dataset (A1)

Kaggle "Sentiment Analysis for Mental Health" → `data/raw/Combined Data.csv`, then
`python -m mindtrace.data.dataset` to merge to 5 classes and split 80/10/10.
Decide how to handle `Bipolar` and `Personality disorder` in `configs/model.yaml`.

## Safety and helplines

`configs/helplines.yaml` holds **placeholders for Tunisian helplines that must be verified
from an official source** before any demo. Until `verified: true`, the app shows only a generic
"contact local emergency services" message, never an unverified number.

## Privacy notes

- Entry excerpts (the first 200 characters of each analysed entry, including any OCR text) are stored in the local SQLite history (`data/processed/history.sqlite`), next to the label and risk score.

## Tests

```bash
pytest
```
