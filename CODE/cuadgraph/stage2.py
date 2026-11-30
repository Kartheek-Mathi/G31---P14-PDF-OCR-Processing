import json, shutil
from collections import Counter
import numpy as np
from . import config
from .commands import load_manifest, cuad_json_path, write_json
from .run_log import log_run, timed


def cmd_parse(a):
    from workflow_pilot.pdf_io import extract_pages
    from .graph import store
    from .parsing.chunking import chunk_page, minilm_offsets
    man = load_manifest()
    have_ocr = shutil.which("tesseract") is not None
    con = store.connect()
    for tbl in ("contracts", "pages", "chunks"):
        con.execute(f"DELETE FROM {tbl}")
    totals = Counter()
    with timed() as tm:
        for c in man["contracts"]:
            data = (config.RAW / c["pdf"]).read_bytes()
            try:
                _, pages = extract_pages(data, allow_ocr=have_ocr)
                ocr_err = None
            except RuntimeError as e:
                _, pages = extract_pages(data, allow_ocr=False)
                ocr_err = str(e)[:200]
            unavailable = [p["page"] for p in pages if p["method"] == "empty"]
            n_chunks = 0
            for p in pages:
                con.execute("INSERT INTO pages VALUES(?,?,?,?)", (c["contract_id"], p["page"], p["text"], p["method"]))
                if p["method"] == "empty":
                    continue
                for ch in chunk_page(c["contract_id"], p["page"], p["text"], minilm_offsets):
                    con.execute("INSERT OR REPLACE INTO chunks VALUES(?,?,?,?,?,?,?,?)",
                                (ch["id"], ch["contract_id"], ch["page"], ch["start"], ch["end"], ch["heading"],
                                 ch["text"], ch["wordpieces"]))
                    n_chunks += 1
            methods = Counter(p["method"] for p in pages)
            store.put_contract(con, c["contract_id"], c["sha256"], c["split"], len(pages), len(unavailable),
                               c["license"], {"methods": dict(methods), "chunks": n_chunks, "ocr_error": ocr_err,
                                              "image_only_pages_without_text": unavailable})
            totals.update(methods)
            totals["chunks"] += n_chunks
        con.commit()
    notes = {"pages_by_method": {k: v for k, v in totals.items() if k != "chunks"}, "chunks": totals["chunks"],
             "tesseract": have_ocr}
    log_run("S2", "parse", tm.seconds, notes=notes, models={"tokenizer": config.ENCODER})
    print(json.dumps(notes, indent=2))


def _gold_spans(man):
    from .data.cuad import load_records
    recs = load_records(cuad_json_path())
    return {c["contract_id"]: recs[c["contract_id"]]["spans"] for c in man["contracts"]}


def align_all(con, man):
    from .parsing.align import normalize_map, align_span, concat_pages, overlapping_chunks
    from .graph import store
    spans = _gold_spans(man)
    labels, recs = {}, []
    for c in man["contracts"]:
        cid = c["contract_id"]
        pages = [dict(r) for r in con.execute("SELECT page, text FROM pages WHERE contract_id=? ORDER BY page", (cid,))]
        full, offs = concat_pages(pages)
        po = dict(offs)
        hn, hi = normalize_map(full)
        chs = store.chunks(con, cid)
        for sp in spans[cid]:
            r = align_span(sp["text"], hn, hi)
            ids = overlapping_chunks(r["start"], r["end"], chs, po) if r["status"] != "failed" else []
            if r["status"] != "failed" and not ids:
                r["status"] = "failed"
            for i in ids:
                labels.setdefault(i, set()).add(sp["category"])
            recs.append({"contract_id": cid, "split": c["split"], "category": sp["category"], "status": r["status"],
                         "score": r["score"], "chunks": ids, "text": sp["text"]})
    return labels, recs


def embed_chunks(texts, ids):
    path = config.CACHE / "minilm_chunks.npz"
    if path.exists():
        z = np.load(path, allow_pickle=False)
        if list(z["ids"]) == list(ids):
            return z["emb"]
    from sentence_transformers import SentenceTransformer
    model = SentenceTransformer(config.ENCODER, device="cpu")
    emb = model.encode(list(texts), batch_size=64, normalize_embeddings=True, show_progress_bar=False)
    np.savez(path, ids=np.array(ids), emb=emb)
    return emb


def _coverage(spanrecs):
    cov = {}
    for s in ("all", "train", "validation", "test"):
        rs = [r for r in spanrecs if s == "all" or r["split"] == s]
        cov[s] = {}
        for cat in config.CATEGORIES:
            st = Counter(r["status"] for r in rs if r["category"] == cat)
            tot = sum(st.values())
            cov[s][cat] = {"total": tot, "exact": st["exact"], "fuzzy": st["fuzzy"], "failed": st["failed"],
                           "coverage": (st["exact"] + st["fuzzy"]) / tot if tot else None}
        ok = sum(r["status"] != "failed" for r in rs)
        cov[s]["_overall"] = {"total": len(rs), "aligned": ok, "coverage": ok / len(rs) if rs else None}
    return cov


def cmd_classify(a):
    from .graph import store
    from .classify import models as M
    man = load_manifest()
    con = store.connect()
    with timed() as tm:
        labels, spanrecs = align_all(con, man)
        con.execute("DELETE FROM labels")
        con.executemany("INSERT INTO labels VALUES(?,?)", [(k, c) for k, v in labels.items() for c in v])
        cov = _coverage(spanrecs)
        write_json("alignment.json", {"method": "NFKC+casefold+whitespace exact substring, else rapidfuzz partial_ratio>=90, "
                                                "else failed (failures count as end-to-end misses)", "coverage": cov})
        chs = store.chunks(con)
        ids = [c["id"] for c in chs]
        texts = [c["text"] for c in chs]
        split_of = {c["contract_id"]: c["split"] for c in man["contracts"]}
        splits = np.array([split_of[c["contract_id"]] for c in chs])
        Y = {cat: np.array([cat in labels.get(i, ()) for i in ids]) for cat in config.CATEGORIES}
        tr = splits == "train"
        vec = M.tfidf_features([t for t, s in zip(texts, splits) if s == "train"], splits[tr])
        feats = {"tfidf": vec.transform(texts), "minilm": embed_chunks(texts, ids)}
        results = {"n_chunks": {s: int((splits == s).sum()) for s in ("train", "validation", "test")},
                   "positive_chunks": {s: {cat: int(Y[cat][splits == s].sum()) for cat in config.CATEGORIES}
                                       for s in ("train", "validation", "test")},
                   "alignment_coverage": {s: cov[s]["_overall"]["coverage"] for s in cov}}
        con.execute("DELETE FROM chunk_scores")
        for name, X in feats.items():
            params = M.train_and_tune(X, Y, splits)
            res = {"params": {c: {k: v for k, v in p.items() if k != "model"} for c, p in params.items()}}
            for s in ("validation", "test"):
                mask = splits == s
                ev, preds, probs = M.evaluate(params, X, Y, mask)
                sid = [i for i, m in zip(ids, mask) if m]
                for cat in config.CATEGORIES:
                    con.executemany("INSERT OR REPLACE INTO chunk_scores VALUES(?,?,?,?,?)",
                                    [(i, cat, name, float(p), int(q)) for i, p, q in zip(sid, probs[cat], preds[cat])])
                e2e = {}
                for cat in config.CATEGORIES:
                    predpos = {i for i, q in zip(sid, preds[cat]) if q}
                    rs = [r for r in spanrecs if r["split"] == s and r["category"] == cat]
                    hit = sum(1 for r in rs if r["status"] != "failed" and set(r["chunks"]) & predpos)
                    e2e[cat] = {"spans": len(rs), "found": hit, "misses": len(rs) - hit,
                                "alignment_failures": sum(r["status"] == "failed" for r in rs),
                                "span_recall": hit / len(rs) if rs else None}
                ev["end_to_end"] = e2e
                res[s] = ev
            results[name] = res
            M.save_json(config.CACHE / f"model_{name}.json", M.export_lr(params))
        M.save_json(config.CACHE / "tfidf_vectorizer.json", M.export_vectorizer(vec))
        results["tuning_rule"] = "fit on train only; C and threshold chosen on validation F1; test evaluated once"
        results["flagged_low_support"] = {n: [c for c, p in results[n]["params"].items() if p.get("flag")]
                                          for n in feats}
        con.commit()
        write_json("classification.json", results)
    log_run("S2", "classify", tm.seconds, models={"encoder": config.ENCODER},
            notes={k: {s: round(results[k][s]["macro_f1"], 4) for s in ("validation", "test")} for k in feats})
    for k in feats:
        print(k, {s: (round(results[k][s]["macro_f1"], 3), round(results[k][s]["micro_f1"], 3))
                  for s in ("validation", "test")})
    print("alignment", {s: round(v, 3) for s, v in results["alignment_coverage"].items()})
