import json, subprocess
from . import config

R = config.RESULTS


def _manifest_ok():
    if not config.MANIFEST.exists():
        return "manifest missing"
    m = json.loads(config.MANIFEST.read_text(encoding="utf-8"))["contracts"]
    if len(m) != config.N_CONTRACTS:
        rep = json.loads((R / "split_report.json").read_text(encoding="utf-8"))
        if not rep.get("relaxations"):
            return f"manifest has {len(m)} contracts without logged reason"
    if any(c.get("split") not in config.SPLIT_SIZES for c in m):
        return "contract without split"
    fam = {}
    for c in m:
        fam.setdefault(c["family"], set()).add(c["split"])
    if any(len(v) > 1 for v in fam.values()):
        return "family split across partitions"
    return None


GATES = {
    "S0": {"files": [config.CODE / "cuadgraph" / "config.py", config.ROOT / "requirements-cuad.txt"], "json": {}},
    "S1": {"files": [config.MANIFEST], "json": {"split_report.json": ["seed", "split_counts", "per_split_category",
                                                                      "family_sizes", "shortfalls_min3_val_test"]},
           "checks": [_manifest_ok]},
    "S2": {"files": [], "json": {"alignment.json": ["coverage"],
                                          "classification.json": ["tfidf", "minilm", "alignment_coverage", "tuning_rule",
                                                                  "flagged_low_support"]}},
    "S3": {"files": [], "json": {"extraction_stats.json": ["rules", "llm"], "llm_freeze.json": [],
                                 "neo4j.json": ["status"]}, "checks": [lambda: _relations_ok()]},
    "S4": {"files": [config.DATA / "questions_val.jsonl", config.DATA / "questions_test.jsonl", R / "per_question.csv"],
           "json": {"graph_expansion_config.json": ["max_hops", "max_added_passages", "frozen_utc"],
                    "retrieval.json": ["systems", "bootstrap_hybrid_graph_minus_hybrid", "target_plus5pp_multi_recall@10"]},
           "checks": [lambda: _retrieval_ok()]},
    "S5": {"files": [config.CODE / "cuadgraph" / "app" / "streamlit_app.py"], "json": {"answers.json": ["status"]}},
    "S6": {"files": [config.ROOT / "SUBMISSION" / "group31-project14-fa26-group-demo-presentation.pptx",
                     config.ROOT / "DOCS" / "cuad_deviations.md", config.ROOT / "DOCS" / "demo_runbook.md"],
           "json": {}, "checks": [lambda: _demo_ok()]},
}


def _relations_ok():
    d = json.loads((R / "extraction_stats.json").read_text(encoding="utf-8"))
    return None if d["rules"].get("accepted") else "no accepted rule relations"


def _retrieval_ok():
    d = json.loads((R / "retrieval.json").read_text(encoding="utf-8"))
    missing = [s for s in ("bm25", "dense", "hybrid", "hybrid_graph") if s not in d["systems"]]
    if missing:
        return f"retrieval.json lacks systems {missing}"
    cfg = json.loads((R / "graph_expansion_config.json").read_text(encoding="utf-8"))
    if cfg["frozen_utc"] > d.get("evaluated_utc", ""):
        return "graph_expansion_config.json written after test numbers"
    if "ci95" not in d["bootstrap_hybrid_graph_minus_hybrid"]["multi_recall@10"]:
        return "bootstrap CI missing"
    return None


def _demo_ok():
    import sys
    sys.path.insert(0, str(config.CODE / "tools"))
    from validate_submission import check
    res = check(mode="demo")
    return None if res["ready_for_submission"] else "validate_submission (demo): " + "; ".join(res["blocking_issues"])


def _tracked_data_leaks():
    out = subprocess.run(["git", "-C", str(config.ROOT), "ls-files", "DATA/cuad/raw", "DATA/cuad/cache", "DATA/cuad/scans"],
                         capture_output=True, text=True).stdout.split()
    return out


def run_gate(stage: str) -> bool:
    stages = list(GATES)
    if stage not in GATES:
        print(f"unknown stage {stage}"); return False
    ok = True
    for s in stages[: stages.index(stage) + 1]:
        spec = GATES[s]
        for f in spec["files"]:
            if not f.exists():
                print(f"[{s}] missing file: {f.relative_to(config.ROOT)}"); ok = False
        for f, keys in spec["json"].items():
            p = R / f
            if not p.exists():
                print(f"[{s}] missing result: {f}"); ok = False; continue
            d = json.loads(p.read_text(encoding="utf-8"))
            for k in keys:
                if k not in d:
                    print(f"[{s}] {f} lacks key {k}"); ok = False
        for check in spec.get("checks", []):
            msg = check()
            if msg:
                print(f"[{s}] {msg}"); ok = False
    leaks = _tracked_data_leaks()
    if leaks:
        print(f"raw/cache data tracked by git: {leaks[:3]}"); ok = False
    print(f"gate {stage}: {'PASS' if ok else 'FAIL'}")
    return ok
