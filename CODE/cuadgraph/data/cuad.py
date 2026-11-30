import json
from pathlib import Path
from .. import config

HF_REPO = "theatticusproject/cuad"


def fetch(dest: Path = config.RAW) -> dict:
    from huggingface_hub import snapshot_download
    dest.mkdir(parents=True, exist_ok=True)
    path = snapshot_download(repo_id=HF_REPO, repo_type="dataset", local_dir=str(dest))
    files = sorted(str(p.relative_to(dest)) for p in Path(path).rglob("*") if p.is_file() and ".cache" not in p.parts)
    return {"source": f"huggingface:{HF_REPO}", "n_files": len(files), "sample": files[:20]}


def find_file(root: Path, name: str) -> Path:
    hits = sorted(p for p in root.rglob(name) if ".cache" not in p.parts)
    if not hits:
        raise FileNotFoundError(name)
    return hits[0]


def load_records(cuad_json: Path) -> dict:
    data = json.loads(cuad_json.read_text(encoding="utf-8"))["data"]
    out = {}
    for doc in data:
        title = doc["title"]
        rec = out.setdefault(title, {"title": title, "text": "", "spans": []})
        for para in doc["paragraphs"]:
            rec["text"] = para["context"]
            for qa in para["qas"]:
                cat = category_of(qa)
                if cat is None:
                    continue
                for a in qa.get("answers", []):
                    rec["spans"].append({"category": cat, "text": a["text"], "start": a["answer_start"]})
    for rec in out.values():
        rec["categories_present"] = sorted({s["category"] for s in rec["spans"]})
    return out


def category_of(qa: dict):
    suffix = qa["id"].rsplit("__", 1)[-1]
    for c in config.CATEGORIES:
        if suffix.casefold() == c.casefold():
            return c
    return None


def assert_categories(records: dict, cuad_json: Path):
    data = json.loads(cuad_json.read_text(encoding="utf-8"))["data"]
    seen = {qa["id"].rsplit("__", 1)[-1] for d in data[:3] for p in d["paragraphs"] for qa in p["qas"]}
    missing = [c for c in config.CATEGORIES if c.casefold() not in {s.casefold() for s in seen}]
    assert not missing, f"CUAD categories not found by exact name: {missing}"
