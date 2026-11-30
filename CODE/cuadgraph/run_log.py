import json, platform, sys, time
from datetime import datetime, timezone
from importlib import metadata
from . import config

PKGS = ("numpy", "scikit-learn", "torch", "rank-bm25", "sentence-transformers", "transformers",
        "rapidfuzz", "streamlit", "networkx", "docling", "neo4j", "pypdf", "pypdfium2")


def versions() -> dict:
    out = {"python": platform.python_version()}
    for p in PKGS:
        try:
            out[p] = metadata.version(p)
        except metadata.PackageNotFoundError:
            out[p] = None
    return out


def log_run(stage: str, command: str, seconds: float, notes=None, models=None, path=None) -> dict:
    path = path or config.RUN_LOG
    path.parent.mkdir(parents=True, exist_ok=True)
    rec = {"stage": stage, "command": command, "utc_time": datetime.now(timezone.utc).isoformat(timespec="seconds"),
           "seconds": round(seconds, 2), "versions": versions(), "models": models or {}, "seed": config.SEED,
           "argv": sys.argv[1:], "notes": notes or {}}
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    return rec


class timed:
    def __enter__(self):
        self.t0 = time.perf_counter(); return self

    def __exit__(self, *a):
        self.seconds = time.perf_counter() - self.t0
