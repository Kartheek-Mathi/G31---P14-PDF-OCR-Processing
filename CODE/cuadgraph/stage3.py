import csv, json, os, platform, random, subprocess, time
from collections import Counter, defaultdict
from . import config
from .commands import load_manifest, write_json, read_json
from .run_log import log_run, timed
from .graph import store
from .graph.schema import contract_node, object_node, norm_name, review_candidates
from .extract import rules as R

FLAG_CAP = 40


def flagged_chunks(con, splits=("validation", "test"), cap=FLAG_CAP) -> dict:
    man = load_manifest()
    want = {c["contract_id"] for c in man["contracts"] if c["split"] in splits}
    rows = con.execute("SELECT s.chunk_id, s.category, s.prob, s.positive, c.contract_id FROM chunk_scores s "
                       "JOIN chunks c ON c.id=s.chunk_id WHERE s.model='tfidf'")
    by = defaultdict(lambda: {"max": 0.0, "cats": set()})
    for chunk_id, cat, prob, pos, cid in rows:
        if cid not in want:
            continue
        d = by[(cid, chunk_id)]
        if pos:
            d["cats"].add(cat); d["max"] = max(d["max"], prob)
    per = defaultdict(list)
    for (cid, chunk_id), d in by.items():
        if d["cats"]:
            per[cid].append((d["max"], chunk_id, d["cats"]))
    chunks = {c["id"]: c for c in store.chunks(con)}
    out = {}
    for cid in sorted(per):
        top = sorted(per[cid], key=lambda x: (-x[0], x[1]))[:cap]
        out[cid] = [(chunks[i], cats) for _, i, cats in top]
    return out


def contract_aliases(con, cid) -> dict:
    return R.alias_table([c["text"] for c in store.chunks(con, cid)])


def _store_relations(con, extractor, cid, chunk, cands, aliases, seen, stats):
    for cand in cands:
        if cand.get("invalid"):
            stats["invalid_rows"] += 1; continue
        ok, reason = R.accept(cand, chunk)
        stats["candidates"] += 1
        if not ok:
            stats[f"rejected: {reason}"] += 1
        quals = R._qualifiers(cand.get("quote", ""))
        rel_flag = bool(cand.get("relative")) or (cand.get("predicate") == "EFFECTIVE_ON" and not R.DATE_RE.search(cand.get("object", "")))
        for graph, al in ((extractor, aliases), (extractor + "-noalias", None)):
            obj = object_node(cid, cand["predicate"], cand["object"], al) if cand.get("predicate") in config.PREDICATES else cand.get("object")
            key = (graph, chunk["id"], cand.get("predicate"), obj)
            if ok and key in seen:
                continue
            if ok:
                seen.add(key)
                if al and graph == extractor and obj != object_node(cid, cand["predicate"], cand["object"], None):
                    stats["alias_resolved"] += 1
            con.execute("INSERT INTO relations(graph, subject, predicate, object, object_text, quote, contract_id, page, "
                        "chunk_id, extractor, accepted, reject_reason, condition, negated, relative, semantic_support) "
                        "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,NULL)",
                        (graph, contract_node(cid), cand.get("predicate"), obj, cand.get("object"), cand.get("quote"),
                         cid, chunk["page"], chunk["id"], extractor, int(ok), reason, quals["condition"],
                         int(quals["negated"]), int(rel_flag)))
        if ok:
            stats["accepted"] += 1
            stats[f"accepted {cand['predicate']}"] += 1


def _nodes(con, graph):
    con.execute("DELETE FROM nodes WHERE graph=?", (graph,))
    rows = con.execute("SELECT DISTINCT contract_id, predicate, object, object_text FROM relations "
                       "WHERE graph=? AND accepted=1", (graph,)).fetchall()
    for cid in {r[0] for r in rows}:
        con.execute("INSERT OR IGNORE INTO nodes VALUES(?,?,?,?,?)", (contract_node(cid), graph, cid, "Contract", cid))
    for cid, p, obj, text in rows:
        con.execute("INSERT OR IGNORE INTO nodes VALUES(?,?,?,?,?)",
                    (obj, graph, cid, config.PREDICATE_OBJECT_TYPE[p], obj.split("::", 2)[2]))


def few_shots(con) -> list:
    man = load_manifest()
    train = sorted(c["contract_id"] for c in man["contracts"] if c["split"] == "train")
    lab = defaultdict(set)
    for chunk_id, cat in con.execute("SELECT l.chunk_id, l.category FROM labels l JOIN chunks c ON c.id=l.chunk_id "
                                     "JOIN contracts k ON k.contract_id=c.contract_id WHERE k.split='train'"):
        lab[cat].add(chunk_id)
    shots = []
    for p in config.PREDICATES:
        cat = config.PREDICATE_CATEGORY[p]
        done = False
        for cid in train:
            for ch in store.chunks(con, cid):
                if ch["id"] not in lab[cat]:
                    continue
                trip = [r for r in R.extract_rules(ch, {cat}) if r["predicate"] == p and R.accept(r, ch)[0]]
                if trip:
                    shots.append({"contract_id": cid, "chunk_id": ch["id"], "text": ch["text"],
                                  "triples": [{"subject": "Contract", "predicate": p, "object": t["object"],
                                               "quote": t["quote"]} for t in trip[:2]]})
                    done = True; break
            if done:
                break
    return shots


def _llm_cache_path(seed):
    return config.CACHE / f"llm_extract_seed{seed}.jsonl"


def _load_cache(path):
    out = {}
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                d = json.loads(line); out[d["chunk_id"]] = d
    return out


def llm_call(client, shots, chunk):
    from .extract.llm import build_messages, TRIPLE_SCHEMA
    t0 = time.perf_counter()
    try:
        payload = client.chat(build_messages(chunk["text"], shots), TRIPLE_SCHEMA); err = None
    except Exception as e:
        payload, err = None, f"{type(e).__name__}: {str(e)[:200]}"
    return {"chunk_id": chunk["id"], "payload": payload, "error": err, "seconds": round(time.perf_counter() - t0, 2)}


def freeze_llm(con, client) -> dict:
    path = config.RESULTS / "llm_freeze.json"
    if path.exists():
        return read_json("llm_freeze.json")
    from .extract.llm import prompt_hash
    shots = few_shots(con)
    fl = flagged_chunks(con, ("validation",))
    rng = random.Random(config.SEED)
    pool = sorted((ch["id"], ch) for v in fl.values() for ch, _ in v)
    pilot = [ch for _, ch in rng.sample(pool, min(10, len(pool)))]
    res = [llm_call(client, shots, ch) for ch in pilot]
    secs = sorted(r["seconds"] for r in res)
    med = secs[len(secs) // 2]
    n_total = sum(len(v) for v in flagged_chunks(con).values())
    n_contracts = len(flagged_chunks(con))
    budget_s = 4 * 3600
    cap = FLAG_CAP if med * n_total <= budget_s else max(3, int(budget_s / med / max(1, n_contracts)))
    show = subprocess.run([_ollama_exe(), "show", client.model], capture_output=True, text=True, errors="replace").stdout
    digest = ""
    try:
        with __import__("urllib.request").request.urlopen(client.base + "/api/tags", timeout=5) as r:
            for m in json.loads(r.read())["models"]:
                if m["name"] == client.model:
                    digest = m.get("digest", ""); quant = m.get("details", {}).get("quantization_level")
    except Exception:
        quant = None
    import psutil
    gpu = subprocess.run(["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader"], capture_output=True,
                         text=True, errors="replace").stdout.strip()
    freeze = {"model_tag": client.model, "digest": digest, "quantization": quant, "ollama_show": show[:1500],
              "hardware": {"cpu": platform.processor(), "ram_gb": round(psutil.virtual_memory().total / 2 ** 30, 1),
                           "gpu": gpu}, "options": client.options, "prompt_hash": prompt_hash(shots),
              "few_shot": [{"contract_id": s["contract_id"], "chunk_id": s["chunk_id"], "predicate": s["triples"][0]["predicate"]}
                           for s in shots],
              "seed": config.SEED, "date": time.strftime("%Y-%m-%d"),
              "pilot": {"n": len(res), "chunk_ids": [r["chunk_id"] for r in res], "median_seconds": med,
                        "errors": sum(bool(r["error"]) for r in res),
                        "accepted": sum(R.accept(dict(t, subject=t.get("subject")), ch)[0] for r, ch in zip(res, pilot)
                                        for t in ((r["payload"] or {}).get("triples") or []) if isinstance(t, dict))},
              "flagged_cap_per_contract": cap,
              "hardware_ladder": ("(b) 4 GB VRAM < 6 GB, 16 GB RAM: 7B with partial GPU offload; LLM calls capped so the "
                                  "projected run time is <= 4 h")}
    write_json("llm_freeze.json", freeze)
    (config.CACHE / "llm_shots.json").write_text(json.dumps(shots), encoding="utf-8")
    return freeze


def _ollama_exe():
    p = os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "Ollama", "ollama.exe")
    return p if os.path.exists(p) else "ollama"


def run_llm_extraction(con, client, seed=config.SEED, cap=None, chunk_filter=None, log_every=25):
    shots = json.loads((config.CACHE / "llm_shots.json").read_text(encoding="utf-8"))
    path = _llm_cache_path(seed)
    cache = _load_cache(path)
    fl = flagged_chunks(con, cap=cap or FLAG_CAP)
    todo = [ch for v in fl.values() for ch, _ in v if (chunk_filter is None or ch["id"] in chunk_filter)]
    prog = config.CACHE / f"llm_progress_seed{seed}.txt"
    with open(path, "a", encoding="utf-8") as f:
        for k, ch in enumerate(todo):
            if ch["id"] in cache:
                continue
            r = llm_call(client, shots, ch)
            cache[ch["id"]] = r
            f.write(json.dumps(r) + "\n"); f.flush()
            if k % log_every == 0:
                prog.write_text(f"{k + 1}/{len(todo)} {time.strftime('%H:%M:%S')}\n", encoding="utf-8")
    return fl, cache


def cmd_extract(a):
    from .extract.llm import Ollama, parse_triples
    con = store.connect()
    ext = a.extractor
    stats = Counter()
    notes = {}
    with timed() as tm:
        if ext == "llm":
            client = Ollama()
            if not client.available():
                write_json("extraction_stats_llm.json", {"status": "not run", "reason": "Ollama model unavailable"})
                print("LLM not available: not run"); return 0
            fr = freeze_llm(con, client)
            fl, cache = run_llm_extraction(con, client, cap=fr["flagged_cap_per_contract"])
            notes = {"model": fr["model_tag"], "cap": fr["flagged_cap_per_contract"]}
        else:
            fl = flagged_chunks(con)
        for g in (ext, ext + "-noalias"):
            con.execute("DELETE FROM relations WHERE graph=?", (g,))
        seen, review = set(), []
        secs = []
        for cid, items in fl.items():
            aliases = contract_aliases(con, cid)
            names = []
            for ch, cats in items:
                stats["chunks"] += 1
                if ext == "rules":
                    cands = R.extract_rules(ch, cats)
                else:
                    r = cache.get(ch["id"])
                    if r is None:
                        continue
                    secs.append(r["seconds"])
                    if r["error"]:
                        stats["call_errors"] += 1; continue
                    cands, invalid = parse_triples(ch, r["payload"])
                    stats["invalid_outputs"] += int(invalid)
                _store_relations(con, ext, cid, ch, cands, aliases, seen, stats)
                names += [c["object"] for c in cands if c.get("predicate") == "HAS_PARTY" and c.get("object")]
            review += review_candidates(cid, names)
        for g in (ext, ext + "-noalias"):
            _nodes(con, g)
        con.commit()
    rej = {k[len("rejected: "):]: v for k, v in stats.items() if k.startswith("rejected: ")}
    out = {"extractor": ext, "graph": ext, "flagged_chunks": stats["chunks"], "contracts": len(fl),
           "candidates": stats["candidates"], "accepted": stats["accepted"],
           "accepted_by_predicate": {p: stats[f"accepted {p}"] for p in config.PREDICATES},
           "rejected_by_reason": rej, "invalid_outputs": stats["invalid_outputs"] + stats["invalid_rows"],
           "unsupported_relations": rej.get("quote not in source passage", 0) + rej.get("object not in quote", 0),
           "call_errors": stats["call_errors"], "alias_resolved_objects": stats["alias_resolved"],
           "ambiguous_merge_candidates": len(review), "merges_from_fuzzy": 0,
           "semantic_support": "pending human annotation", **({"llm": notes} if notes else {})}
    if secs:
        s = sorted(secs); out["llm_seconds_per_call"] = {"median": s[len(s) // 2], "p95": s[int(0.95 * (len(s) - 1))]}
    write_json(f"extraction_stats_{ext}.json", out)
    with open(config.RESULTS / f"review_candidates_{ext}.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["contract_id", "name_a", "name_b", "score"]); w.writeheader(); w.writerows(review)
    _merge_stats()
    log_run("S3", f"extract --extractor {ext}", tm.seconds, notes={"accepted": out["accepted"]},
            models={"llm": config.LLM_MODEL} if ext == "llm" else {})
    print(json.dumps({k: out[k] for k in ("flagged_chunks", "candidates", "accepted", "accepted_by_predicate",
                                          "rejected_by_reason")}, indent=2))


def _merge_stats():
    d = {}
    for e in ("rules", "llm"):
        p = config.RESULTS / f"extraction_stats_{e}.json"
        d[e] = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {"status": "not run"}
    write_json("extraction_stats.json", d)


def _env_password():
    env = config.ROOT / ".env"
    if env.exists():
        for line in env.read_text(encoding="utf-8").splitlines():
            if line.startswith("NEO4J_PASSWORD="):
                return line.split("=", 1)[1].strip()
    return os.environ.get("NEO4J_PASSWORD")


def neo4j_driver(wait=120):
    from neo4j import GraphDatabase
    pw = _env_password()
    if not pw:
        return None
    t0 = time.time()
    while time.time() - t0 < wait:
        try:
            d = GraphDatabase.driver("bolt://127.0.0.1:7687", auth=("neo4j", pw))
            d.verify_connectivity(); return d
        except Exception:
            time.sleep(5)
    return None


def cmd_ingest(a):
    from .graph import query as Q
    con = store.connect()
    status = {"status": "not run"}
    with timed() as tm:
        pw = _env_password()
        up = subprocess.run(["docker", "compose", "up", "-d"], cwd=str(config.ROOT), capture_output=True, text=True,
                            errors="replace", env=dict(os.environ, NEO4J_PASSWORD=pw or ""))
        drv = neo4j_driver() if up.returncode == 0 else None
        if drv is None:
            status = {"status": "not run", "reason": "Neo4j unavailable (docker: " + (up.stderr or "")[-200:].strip() + ")"}
        else:
            graphs = [g[0] for g in con.execute("SELECT DISTINCT graph FROM relations")]
            counts, parity = {}, {}
            with drv.session(database="neo4j") as s:
                s.run(Q.NEO4J_CONSTRAINT)
                for g in graphs:
                    s.run(Q.NEO4J_CLEAR, graph=g)
                    for t in config.NODE_TYPES:
                        rows = [dict(id=r[0], contract_id=r[1], name=r[2]) for r in
                                con.execute("SELECT id, contract_id, name FROM nodes WHERE graph=? AND type=?", (g, t))]
                        if rows:
                            s.run(Q.NEO4J_NODE[t], rows=rows, graph=g)
                    rels = [dict(r) for r in con.execute("SELECT rid, subject, object, predicate, quote, page, chunk_id, "
                                                         "extractor FROM relations WHERE graph=? AND accepted=1", (g,))]
                    for p in config.PREDICATES:
                        rows = [r for r in rels if r["predicate"] == p]
                        if rows:
                            s.run(Q.NEO4J_REL[p], rows=rows, graph=g)
                    cont = [dict(contract=contract_node(r[0]), clause=f"{r[0]}::Clause::{r[1]}", contract_id=r[0])
                            for r in con.execute("SELECT DISTINCT contract_id, chunk_id FROM relations WHERE graph=? "
                                                 "AND accepted=1", (g,))]
                    if cont:
                        s.run(Q.NEO4J_CONTAINS, rows=cont, graph=g)
                    counts[g] = len(rels)
            rng = random.Random(config.SEED)
            for g in graphs:
                seeds = [dict(r) for r in con.execute("SELECT DISTINCT contract_id, chunk_id FROM relations WHERE graph=? "
                                                      "AND accepted=1 ORDER BY contract_id, chunk_id", (g,))]
                seeds = rng.sample(seeds, min(20, len(seeds)))
                sq, nq = Q.SQLiteGraph(con, g), Q.Neo4jGraph(drv, g)
                ok = 0
                for sd in seeds:
                    nodes = {n for r in con.execute("SELECT subject, object FROM relations WHERE graph=? AND chunk_id=? "
                                                    "AND accepted=1", (g, sd["chunk_id"])) for n in r}
                    ok += Q.neighbors(sq, sd["contract_id"], nodes, 2) == Q.neighbors(nq, sd["contract_id"], nodes, 2)
                parity[g] = {"seeds": len(seeds), "equal": ok}
            drv.close()
            status = {"status": "ok", "relations_loaded": counts, "parity_sqlite_vs_neo4j": parity,
                      "image": "neo4j:5.26-community"}
    write_json("neo4j.json", status)
    log_run("S3", "ingest", tm.seconds, notes=status)
    print(json.dumps(status, indent=2))
