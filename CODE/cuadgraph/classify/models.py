import json
import numpy as np
from .. import config

C_GRID = (0.1, 1.0, 10.0)
THRESHOLDS = tuple(round(0.05 * i, 2) for i in range(1, 20))
MIN_VAL_POS = 3


class SplitGuard(AssertionError):
    pass


def _check(splits, allowed, what):
    bad = set(splits) - set(allowed)
    if bad:
        raise SplitGuard(f"{what} received rows from {sorted(bad)}; only {allowed} allowed")


def f1(y, p):
    y = np.asarray(y, bool); p = np.asarray(p, bool)
    tp = int((y & p).sum()); fp = int((~y & p).sum()); fn = int((y & ~p).sum())
    prec = tp / (tp + fp) if tp + fp else 0.0
    rec = tp / (tp + fn) if tp + fn else 0.0
    return {"precision": prec, "recall": rec, "f1": 2 * prec * rec / (prec + rec) if prec + rec else 0.0,
            "tp": tp, "fp": fp, "fn": fn, "support": int(y.sum())}


def tfidf_features(train_texts, splits_train):
    _check(splits_train, ["train"], "TF-IDF fit")
    from sklearn.feature_extraction.text import TfidfVectorizer
    vec = TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True, min_df=2)
    vec.fit(train_texts)
    return vec


def _lr(C):
    from sklearn.linear_model import LogisticRegression
    return LogisticRegression(solver="liblinear", class_weight="balanced", max_iter=1000, C=C, random_state=config.SEED)


def train_and_tune(X, Y, splits, categories=config.CATEGORIES):
    splits = np.asarray(splits)
    tr, va = splits == "train", splits == "validation"
    _check(splits[tr], ["train"], "fit"); _check(splits[va], ["validation"], "tune")
    out = {}
    for cat in categories:
        y = np.asarray(Y[cat], bool)
        ytr, yva = y[tr], y[va]
        if ytr.sum() == 0:
            out[cat] = {"model": None, "C": None, "threshold": None, "flag": "no train positives",
                        "val_positives": int(yva.sum())}
            continue
        flagged = int(yva.sum()) < MIN_VAL_POS
        best = None
        for C in ((1.0,) if flagged else C_GRID):
            m = _lr(C).fit(X[tr], ytr)
            pv = m.predict_proba(X[va])[:, 1]
            for t in ((0.5,) if flagged else THRESHOLDS):
                s = f1(yva, pv >= t)["f1"]
                if best is None or s > best[0] + 1e-12:
                    best = (s, C, t, m)
        out[cat] = {"model": best[3], "C": best[1], "threshold": best[2], "val_f1_at_tuning": best[0],
                    "flag": "fewer than 3 validation positives: C=1, threshold=0.5" if flagged else None,
                    "val_positives": int(yva.sum())}
    return out


def evaluate(params, X, Y, mask, categories=config.CATEGORIES):
    per, preds, probs = {}, {}, {}
    for cat in categories:
        y = np.asarray(Y[cat], bool)[mask]
        m = params[cat]["model"]
        pr = m.predict_proba(X[mask])[:, 1] if m is not None else np.zeros(int(mask.sum()))
        p = pr >= (params[cat]["threshold"] or 1.01)
        per[cat] = f1(y, p); preds[cat] = p; probs[cat] = pr
    macro = float(np.mean([per[c]["f1"] for c in categories]))
    tp = sum(per[c]["tp"] for c in categories); fp = sum(per[c]["fp"] for c in categories)
    fn = sum(per[c]["fn"] for c in categories)
    mp = tp / (tp + fp) if tp + fp else 0.0; mr = tp / (tp + fn) if tp + fn else 0.0
    micro = 2 * mp * mr / (mp + mr) if mp + mr else 0.0
    return {"macro_f1": macro, "micro_f1": micro, "per_category": per}, preds, probs


def export_lr(params) -> dict:
    out = {}
    for c, p in params.items():
        m = p["model"]
        out[c] = {k: v for k, v in p.items() if k != "model"}
        if m is not None:
            out[c]["coef"] = m.coef_.ravel().tolist(); out[c]["intercept"] = float(m.intercept_[0])
    return out


def export_vectorizer(vec) -> dict:
    return {"vocabulary": {k: int(v) for k, v in vec.vocabulary_.items()}, "idf": vec.idf_.tolist(),
            "ngram_range": list(vec.ngram_range), "sublinear_tf": vec.sublinear_tf, "min_df": vec.min_df}


def save_json(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj), encoding="utf-8")
