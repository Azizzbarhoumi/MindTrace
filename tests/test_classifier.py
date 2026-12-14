import pytest

from mindtrace.config import load_config, resolve

ADAPTER = resolve(load_config("model")["output_dir"]) / "adapter_config.json"

pytestmark = pytest.mark.skipif(not ADAPTER.exists(), reason="no trained adapter in models/classifier")


@pytest.mark.parametrize("text", [
    "I had a nice lunch with my friends today.",
    "Deadlines everywhere and I can't keep up, my chest feels tight.",
])
def test_predict_shape(text):
    pytest.importorskip("torch")
    pytest.importorskip("peft")
    from mindtrace.models.classifier import LABELS, predict

    r = predict(text)
    assert r.label in LABELS
    assert set(r.probs) == set(LABELS)
    assert abs(sum(r.probs.values()) - 1.0) < 1e-3
    assert 0.0 <= r.risk_score <= 1.0
