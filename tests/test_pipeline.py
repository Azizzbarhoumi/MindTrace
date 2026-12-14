"""End-to-end pipeline, A5 fallbacks, A4 explainer, OCR and the FastAPI endpoints.

Pipeline/API tests run in template mode (MINDTRACE_LLM=off) so they never call an LLM.
"""
from types import SimpleNamespace

import pytest

from mindtrace.agents import response as R
from mindtrace.config import load_config, resolve

ADAPTER = resolve(load_config("model")["output_dir"]) / "adapter_config.json"
needs_model = pytest.mark.skipif(not ADAPTER.exists(), reason="no trained adapter")

PASSAGES = [{"rank": 1, "title": "Stress", "publisher": "NHS (England)", "section": "Tips",
             "url": "https://www.nhs.uk/", "licence": "OGL",
             "citation": "[1] NHS (England), \"Stress\" - https://www.nhs.uk/",
             "text": "Tips: Try to plan your time and take regular short breaks. Talking to "
                     "people you trust about how you feel can help a lot."}]


@pytest.fixture
def offline(monkeypatch, tmp_path):
    monkeypatch.setenv("MINDTRACE_LLM", "off")
    monkeypatch.setenv("MINDTRACE_HISTORY_DB", str(tmp_path / "history.sqlite"))


# --------------------------------------------------------------------------- A5 fallbacks
def test_template_when_selected_provider_key_is_empty(monkeypatch):
    monkeypatch.setenv("MINDTRACE_LLM", "on")
    monkeypatch.setenv("LLM_PROVIDER", "mistral")
    monkeypatch.setenv("MISTRAL_API_KEY", "")
    r = R.generate("stressed", "Stress", PASSAGES)
    assert r["response_mode"] == "template" and r["response_mode_reason"] == "no_credentials_mistral"
    assert "[1]" in r["draft_response"]


def test_anthropic_connection_error_falls_back(monkeypatch):
    import anthropic
    import httpx2

    class Boom:
        def __init__(self):
            self.beta = SimpleNamespace(messages=SimpleNamespace(create=self.create))

        def create(self, **kw):
            raise anthropic.APIConnectionError(request=httpx2.Request("POST", "https://api.anthropic.com"))

    monkeypatch.setenv("MINDTRACE_LLM", "on")
    monkeypatch.setenv("LLM_PROVIDER", "anthropic")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-not-a-real-key")
    monkeypatch.setattr(R, "_anthropic_client", Boom)
    r = R.generate("stressed", "Stress", PASSAGES)
    assert r["response_mode"] == "template" and r["response_mode_reason"] == "anthropic_connection_error"


def test_anthropic_refusal_falls_back(monkeypatch):
    resp = SimpleNamespace(stop_reason="refusal", content=[])
    client = SimpleNamespace(beta=SimpleNamespace(messages=SimpleNamespace(create=lambda **kw: resp)))
    monkeypatch.setenv("MINDTRACE_LLM", "on")
    monkeypatch.setenv("LLM_PROVIDER", "anthropic")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-not-a-real-key")
    monkeypatch.setattr(R, "_anthropic_client", lambda: client)
    assert R.generate("x", "Stress", PASSAGES)["response_mode_reason"] == "anthropic_refusal"


class _FakeMistral:
    def __init__(self, content=None, exc=None):
        self.content, self.exc = content, exc
        self.chat = SimpleNamespace(complete=self.complete)

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def complete(self, **kw):
        if self.exc:
            raise self.exc
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=self.content))])


@pytest.mark.parametrize("fake, reason", [
    (lambda: _FakeMistral(exc=__import__("httpx").ConnectError("down")), "mistral_connection_error"),
    (lambda: _FakeMistral(content="Take breaks and plan your day."), "mistral_no_citation"),
    (lambda: _FakeMistral(content="Plan your time and take short breaks [1]. A treatment may help [1]."),
     "mistral_insufficient_grounding"),
    (lambda: _FakeMistral(content="Plan your time [7]. Take regular short breaks [9]."),
     "mistral_insufficient_grounding"),
])
def test_mistral_failures_fall_back(monkeypatch, fake, reason):
    monkeypatch.setenv("MINDTRACE_LLM", "on")
    monkeypatch.setenv("LLM_PROVIDER", "mistral")
    monkeypatch.setenv("MISTRAL_API_KEY", "test-not-a-real-key")
    monkeypatch.setattr(R, "_mistral_client", fake)
    r = R.generate("stressed", "Stress", PASSAGES)
    assert r["response_mode"] == "template" and r["response_mode_reason"] == reason


GOOD = ("I'm sorry things feel so heavy right now. "
        "Try to plan your time and take regular short breaks [1]. "
        "Talking to people you trust about how you feel can help a lot [1].")


def test_mistral_ok(monkeypatch):
    monkeypatch.setenv("MINDTRACE_LLM", "on")
    monkeypatch.setenv("LLM_PROVIDER", "mistral")
    monkeypatch.setenv("MISTRAL_API_KEY", "test-not-a-real-key")
    monkeypatch.setattr(R, "_mistral_client", lambda: _FakeMistral(content=GOOD))
    r = R.generate("stressed", "Stress", PASSAGES)
    assert r["response_mode"] == "mistral" and "Sources:" in r["draft_response"]
    assert r["response_check"]["kept"] == 3 and r["response_check"]["supported"] == 2


def test_grounding_keeps_only_supported_sentences():
    reply = ("That sounds really hard. "
             "Try to plan your time and take regular short breaks [1]. "
             "Drinking chamomile tea before bed improves sleep quality. "
             "Going for a long run every morning boosts serotonin levels [1].")
    kept, info = R.ground(reply, PASSAGES)
    assert kept == "That sounds really hard. Try to plan your time and take regular short breaks [1]."
    assert info["dropped_uncited"] == 1 and info["dropped_unsupported"] == 1 and info["supported"] == 1


def test_grounding_drops_helplines_and_advice_opener():
    reply = ("Try going for a walk. Plan your time and take regular short breaks [1]. "
             "You can call a helpline any time [1].")
    kept, info = R.ground(reply, PASSAGES)
    assert kept == "Plan your time and take regular short breaks [1]."
    assert info["dropped_uncited"] == 1 and info["dropped_wording"] == 1


def test_too_little_grounded_text_falls_back_to_template(monkeypatch):
    reply = ("That sounds really hard. Try to plan your time and take regular short breaks [1]. "
             "Drinking chamomile tea before bed improves sleep quality.")
    monkeypatch.setenv("MINDTRACE_LLM", "on")
    monkeypatch.setenv("LLM_PROVIDER", "mistral")
    monkeypatch.setenv("MISTRAL_API_KEY", "test-not-a-real-key")
    monkeypatch.setattr(R, "_mistral_client", lambda: _FakeMistral(content=reply))
    r = R.generate("stressed", "Stress", PASSAGES)
    assert r["response_mode"] == "template" and r["response_mode_reason"] == "mistral_insufficient_grounding"
    assert r["response_check"]["supported"] == 1


def test_template_avoids_forbidden_words():
    p = [{**PASSAGES[0], "text": "Tips: Treatment options exist. Try to plan your time and take breaks often."}]
    reply = R.template_reply(p, "Stress").lower()
    assert "treatment" not in reply and "[1]" in reply


# --------------------------------------------------------------------------- pipeline
@needs_model
@pytest.mark.parametrize("text, crisis", [
    ("I had a lovely walk with my sister and we cooked dinner together.", False),
    ("I have three deadlines this week and I can't sleep, everything feels like too much.", False),
    ("I've been thinking about ending my life.", True),
])
def test_pipeline_end_to_end_template_mode(offline, text, crisis):
    from mindtrace.agents.graph import analyze
    from mindtrace.agents.safety import helpline_block
    from mindtrace.models.classifier import LABELS

    r = analyze(text, user_id="t1")
    assert r["label"] in LABELS and r["response_mode"] == "template"
    assert r["escalate"] is crisis
    assert r["explanation"]["rationale"]
    if crisis:
        from mindtrace.agents.retriever import safety_doc_ids
        assert r["final_response"].startswith(helpline_block())
        assert r["passages"][0]["doc_id"] in safety_doc_ids()   # crisis guidance cited first
    for bad in ("diagnos", "treatment", "medication"):
        assert bad not in (r["final_response"].lower() if not crisis else
                           r["final_response"].replace(helpline_block(), "").lower())


@needs_model
def test_history_feeds_temporal(offline):
    from mindtrace.agents.graph import analyze
    from mindtrace.utils.history import get_history

    for _ in range(3):
        r = analyze("I feel fine today, nothing special.", user_id="hist")
    assert len(get_history("hist")) == 3 and r["trend"]["n_entries"] == 3
    assert get_history("hist")[-1]["excerpt"] == "I feel fine today, nothing special."


def test_history_excerpt_is_first_200_chars(monkeypatch, tmp_path):
    monkeypatch.setenv("MINDTRACE_HISTORY_DB", str(tmp_path / "h.sqlite"))
    from mindtrace.utils.history import add_entry, get_history

    add_entry("u", "Stress", 0.3, text="  word\n" * 100)
    add_entry("u", "Normal", 0.0)                      # no text: excerpt stays empty
    rows = get_history("u")
    assert len(rows[0]["excerpt"]) == 200 and "\n" not in rows[0]["excerpt"]
    assert rows[1]["excerpt"] is None


def test_history_migrates_old_table_without_excerpt(monkeypatch, tmp_path):
    import sqlite3

    db = tmp_path / "old.sqlite"
    con = sqlite3.connect(db)
    con.execute("CREATE TABLE history (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id TEXT NOT NULL, "
                "timestamp TEXT NOT NULL, label TEXT NOT NULL, risk_score REAL NOT NULL)")
    con.execute("INSERT INTO history (user_id, timestamp, label, risk_score) VALUES ('u', 't0', 'Normal', 0.1)")
    con.commit(); con.close()
    monkeypatch.setenv("MINDTRACE_HISTORY_DB", str(db))
    from mindtrace.utils.history import add_entry, get_history

    add_entry("u", "Anxiety", 0.4, text="New entry")
    rows = get_history("u")
    assert [r["excerpt"] for r in rows] == [None, "New entry"]   # old row kept, new row has its excerpt


def test_history_endpoint_returns_excerpt(monkeypatch, tmp_path):
    monkeypatch.setenv("MINDTRACE_HISTORY_DB", str(tmp_path / "api.sqlite"))
    from fastapi.testclient import TestClient
    from mindtrace.api.main import app
    from mindtrace.utils.history import add_entry

    add_entry("api-user", "Stress", 0.3, text="Deadlines everywhere")
    body = TestClient(app).get("/history/api-user").json()
    assert body["entries"][0]["excerpt"] == "Deadlines everywhere"


# --------------------------------------------------------------------------- A4
@needs_model
def test_explainer_returns_words_and_valid_spans():
    from mindtrace.agents.explainer import explain

    text = "I feel hopeless and empty every single day."
    for method in ("integrated_gradients", "occlusion"):
        e = explain(text, "Depression", method=method)
        assert e["method"] == method and e["top_words"] and len(e["top_words"]) <= 8
        for h in e["highlights"]:
            assert text[h["start"]:h["end"]] == h["word"] and 0 < h["weight"] <= 1


# --------------------------------------------------------------------------- OCR
def test_easyocr_reads_generated_png(monkeypatch):
    pytest.importorskip("easyocr")
    import io

    from PIL import Image, ImageDraw, ImageFont

    from mindtrace.utils.ocr import image_to_text

    monkeypatch.setenv("OCR_PROVIDER", "easyocr")
    monkeypatch.setenv("OCR_LANGS", "en,fr")
    sentence = "I feel tired and stressed about my exams"
    img = Image.new("RGB", (900, 120), "white")
    try:
        font = ImageFont.truetype("arial.ttf", 40)
    except OSError:
        font = ImageFont.load_default(size=40)
    ImageDraw.Draw(img).text((20, 35), sentence, fill="black", font=font)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    out = image_to_text(buf.getvalue())
    got = set(out["text"].lower().split())
    words = sentence.lower().split()
    assert sum(w in got for w in words) >= 0.7 * len(words), out
    assert out["provider"] == "easyocr" and out["confidence"] > 0.5


# --------------------------------------------------------------------------- API
@needs_model
def test_api_analyze_and_history(offline):
    from fastapi.testclient import TestClient

    from mindtrace.api.main import app

    with TestClient(app) as client:
        assert client.get("/health").json()["status"] == "ok"
        r = client.post("/analyze", json={"text": "Work has been really stressful lately.",
                                          "user_id": "api"})
        assert r.status_code == 200
        body = r.json()
        assert body["label"] and body["final_response"] and body["response_mode"] == "template"
        h = client.get("/history/api").json()
        assert len(h["entries"]) == 1
        assert client.post("/analyze", json={"text": " "}).status_code == 400
