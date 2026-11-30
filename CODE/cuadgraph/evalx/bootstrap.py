import numpy as np
from .. import config


def paired_bootstrap(rows: list, a: str, b: str, n: int = 10000, seed: int = config.SEED) -> dict:
    rows = [r for r in rows if r[a] is not None and r[b] is not None]
    if not rows:
        return {"n_questions": 0, "n_contracts": 0, "diff": None, "ci95": [None, None]}
    by = {}
    for r in rows:
        by.setdefault(r["contract_id"], []).append(r[b] - r[a])
    keys = sorted(by)
    sums = np.array([sum(by[k]) for k in keys]); cnts = np.array([len(by[k]) for k in keys])
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(keys), size=(n, len(keys)))
    stats = sums[idx].sum(1) / cnts[idx].sum(1)
    lo, hi = np.percentile(stats, [2.5, 97.5])
    return {"n_questions": len(rows), "n_contracts": len(keys), "diff": float(sums.sum() / cnts.sum()),
            "ci95": [float(lo), float(hi)], "resamples": n, "seed": seed}
