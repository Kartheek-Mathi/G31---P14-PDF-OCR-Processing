import re
import numpy as np
import pytest
from cuadgraph.parsing import chunking as ch, align as al
from cuadgraph.classify import models as M


def ws_offsets(text):
    return [(m.start(), m.end()) for m in re.finditer(r"\S+", text)]


def test_chunk_bounds_and_overlap():
    short = "1. Term. This agreement lasts two years."
    long_words = " ".join(f"w{i}" for i in range(450))
    text = short + "\n\n" + long_words
    out = ch.chunk_page("D", 1, text, ws_offsets)
    assert all(c["wordpieces"] <= 200 for c in out)
    assert out[0]["text"] == short and out[0]["wordpieces"] == 7
    longs = out[1:]
    assert [c["wordpieces"] for c in longs] == [200, 200, 130]
    w0 = longs[0]["text"].split(); w1 = longs[1]["text"].split()
    assert w0[-40:] == w1[:40]
    assert len({c["id"] for c in out}) == len(out)


def test_tiny_units_dropped():
    assert ch.chunk_page("D", 1, "ok\n\nThis is a real clause.", ws_offsets)[0]["text"] == "This is a real clause."
    assert len(ch.chunk_page("D", 1, "ok\n\nThis is a real clause.", ws_offsets)) == 1


def test_heading_detector():
    assert ch.is_heading("12.3 Governing Law")
    assert ch.is_heading("ARTICLE IV")
    assert ch.is_heading("Section 5 Notices")
    assert ch.is_heading("GOVERNING LAW")
    assert not ch.is_heading("This Agreement shall be governed by the laws of Texas.")
    page = "ARTICLE I\nDefinitions apply.\n2. Governing Law\nThis is governed by Texas law."
    assert ch.heading_for(page, page.index("This is")) == "2. Governing Law"


def test_alignment_exact_fuzzy_failed():
    hay = "This  AGREEMENT is governed by the laws of the State of\nNew York, without regard."
    hn, hi = al.normalize_map(hay)
    r = al.align_span("governed by the laws of the State of New York", hn, hi)
    assert r["status"] == "exact" and hay[r["start"]:r["end"]].startswith("governed")
    r = al.align_span("governed by the laws of the Stat of New York", hn, hi)
    assert r["status"] == "fuzzy"
    assert al.align_span("termination for convenience upon ninety days", hn, hi)["status"] == "failed"


def _toy():
    rng = np.random.default_rng(0)
    n = 60
    X = rng.normal(size=(n, 3))
    y = X[:, 0] > 0
    splits = np.array(["train"] * 30 + ["validation"] * 15 + ["test"] * 15)
    return X, {"A": y}, splits


def test_classifier_toy_and_validation_only_tuning(monkeypatch):
    X, Y, splits = _toy()
    seen = []
    real = M.f1

    def spy(y, p):
        seen.append(len(y)); return real(y, p)
    monkeypatch.setattr(M, "f1", spy)
    params = M.train_and_tune(X, Y, splits, categories=["A"])
    assert params["A"]["C"] in M.C_GRID and params["A"]["threshold"] in M.THRESHOLDS
    assert set(seen) == {15}
    ev, _, _ = M.evaluate(params, X, Y, splits == "test", categories=["A"])
    assert ev["macro_f1"] > 0.7


def test_split_guard_rejects_test_rows():
    with pytest.raises(M.SplitGuard):
        M.tfidf_features(["a b", "a c"], ["train", "test"])


def test_low_support_flag():
    X, Y, splits = _toy()
    y = np.zeros(60, bool); y[:10] = True; y[30] = True
    p = M.train_and_tune(X, {"A": y}, splits, categories=["A"])["A"]
    assert p["flag"] and p["C"] == 1.0 and p["threshold"] == 0.5
