import json
from collections import Counter
from pathlib import Path
from . import config
from .run_log import log_run, timed


def write_json(name: str, obj) -> Path:
    config.RESULTS.mkdir(parents=True, exist_ok=True)
    p = config.RESULTS / name
    p.write_text(json.dumps(obj, indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    return p


def read_json(name: str):
    return json.loads((config.RESULTS / name).read_text(encoding="utf-8"))


def load_manifest() -> dict:
    return json.loads(config.MANIFEST.read_text(encoding="utf-8"))


def cuad_json_path() -> Path:
    from .data.cuad import find_file
    return find_file(config.RAW, "CUAD_v1.json")


def pdf_index() -> dict:
    idx = {}
    for p in sorted(config.RAW.rglob("*")):
        if p.suffix.lower() == ".pdf" and ".cache" not in p.parts:
            idx.setdefault(p.stem.strip().casefold(), p)
    return idx


def cmd_fetch(a):
    from .data.cuad import fetch
    with timed() as tm:
        info = fetch()
    log_run("S1", "fetch", tm.seconds, notes=info)
    print(json.dumps(info, indent=2))


def cmd_manifest(a):
    from .data import cuad, manifest as M
    with timed() as tm:
        cj = cuad_json_path()
        recs = cuad.load_records(cj)
        cuad.assert_categories(recs, cj)
        idx = pdf_index()
        infos, no_pdf = {}, []
        for title, r in sorted(recs.items()):
            p = idx.get(title.strip().casefold())
            if p is None:
                no_pdf.append(title); continue
            data = p.read_bytes()
            try:
                st = M.pdf_stats(data) if len(data) <= M.MAX_BYTES else {"pages": 10 ** 6, "text_coverage": 0}
            except Exception:
                continue
            infos[title] = {"bytes": len(data), "sha256": M.sha256(data), "pdf": str(p.relative_to(config.RAW)),
                            "categories_present": r["categories_present"], **st}
        relaxations = []
        for cov in (0.9, 0.7, 0.5):
            elig = {t: i for t, i in infos.items() if M.eligible(i, cov)}
            if len(elig) >= config.N_CONTRACTS:
                break
            relaxations.append(f"only {len(elig)} eligible at text coverage {cov}; relaxing")
        chosen = M.select(elig, config.N_CONTRACTS)
        fam = M.families(chosen, {t: recs[t]["text"] for t in chosen})
        cats = {t: elig[t]["categories_present"] for t in chosen}
        split, short = M.make_splits(fam, cats)
        contracts = []
        for t in chosen:
            i = elig[t]
            contracts.append({"contract_id": t, "sha256": i["sha256"], "pages": i["pages"], "bytes": i["bytes"],
                              "pdf": i["pdf"].replace("\\", "/"), "text_coverage": round(i["text_coverage"], 3),
                              "family": fam[t], "split": split[t], "categories_present": i["categories_present"],
                              "categories_absent": [c for c in config.CATEGORIES if c not in i["categories_present"]],
                              "title_for_questions": t, "license": M.ATTRIBUTION})
        config.MANIFEST.parent.mkdir(parents=True, exist_ok=True)
        config.MANIFEST.write_text(json.dumps({"seed": config.SEED, "source": "CUAD v1 (huggingface theatticusproject/cuad)",
                                               "attribution": M.ATTRIBUTION, "contracts": contracts}, indent=2,
                                              ensure_ascii=False), encoding="utf-8")
        report = {"seed": config.SEED, "n_cuad": len(recs), "n_with_pdf": len(infos), "no_pdf": len(no_pdf),
                  "n_eligible": len(elig), "eligibility_text_coverage": cov, "relaxations": relaxations,
                  "n_selected": len(chosen), "split_counts": dict(Counter(split.values())),
                  "target_counts": config.SPLIT_SIZES, "shortfalls_min3_val_test": short,
                  "family_sizes": dict(sorted(Counter(Counter(fam.values()).values()).items())),
                  "n_families": len(set(fam.values())),
                  "per_split_category": {}}
        for s in ("train", "validation", "test"):
            ts = [t for t in chosen if split[t] == s]
            report["per_split_category"][s] = {
                c: {"positive_contracts": sum(c in cats[t] for t in ts),
                    "spans": sum(1 for t in ts for sp in recs[t]["spans"] if sp["category"] == c)}
                for c in config.CATEGORIES}
        report["overall_positive_contracts"] = {c: sum(c in cats[t] for t in chosen) for c in config.CATEGORIES}
        write_json("split_report.json", report)
    log_run("S1", "manifest", tm.seconds, notes={"n_selected": len(chosen), "split_counts": report["split_counts"]})
    print(json.dumps({k: report[k] for k in ("n_cuad", "n_eligible", "n_selected", "split_counts", "shortfalls_min3_val_test",
                                             "relaxations")}, indent=2))
