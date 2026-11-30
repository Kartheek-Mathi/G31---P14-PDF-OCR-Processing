import csv, json, random, statistics, time
from collections import defaultdict
import numpy as np
from . import config
from .commands import load_manifest, write_json, read_json
from .run_log import log_run, timed
from .graph import store
from .retrieval import core as RC
from .evalx.bootstrap import paired_bootstrap
from .evalx.evidence import load_adjudicated_aliases, effective_gold, write_candidate_sheet, relation_hop_label

PHRASE = {
    "Parties": "who are the parties to the agreement",
    "Agreement Date": "what is the agreement date",
    "Effective Date": "what is the effective date",
    "Expiration Date": "when does the agreement expire",
    "Renewal Term": "what is the renewal term",
    "Notice Period To Terminate Renewal": "what notice period is required to terminate renewal",
    "Governing Law": "what is the governing law",
    "Termination For Convenience": "can a party terminate the agreement for convenience",
}
COUNTS = {"validation": (12, 12, 6), "test": (24, 24, 12)}
PROVENANCE = "CUAD-derived, auto-generated; human review pending"
SYSTEMS = ("bm25", "dense", "hybrid", "hybrid_graph")


def qpath(split):
    return config.DATA / f"questions_{'val' if split == 'validation' else 'test'}.jsonl"


def gold_by_contract(con) -> dict:
    out = defaultdict(lambda: defaultdict(set))
    for chunk_id, cat, cid in con.execute("SELECT l.chunk_id, l.category, c.contract_id FROM labels l "
                                          "JOIN chunks c ON c.id=l.chunk_id"):
        out[cid][cat].add(chunk_id)
    return out


def make_question(title, cats):
    return f'Contract "{title}": ' + ", and ".join(PHRASE[c] for c in cats) + "?"


def generate_questions(man, gold, split, seed=config.SEED):
    rng = random.Random(f"{seed}-{split}")
    n_single, n_multi, n_un = COUNTS[split]
    contracts = sorted((c for c in man["contracts"] if c["split"] == split), key=lambda c: c["contract_id"])
    per_contract = defaultdict(int)
    asked = set()
    qs = []

    def add(c, kind, cats):
        cid = c["contract_id"]
        g = {cat: sorted(gold[cid][cat]) for cat in cats} if kind != "unanswerable" else {}
        qs.append({"qid": f"{split[:3]}-{len(qs) + 1:03d}", "split": split, "type": kind, "contract_id": cid,
                   "categories": list(cats), "question": make_question(c["title_for_questions"], cats), "gold": g,
                   "provenance": PROVENANCE})
        per_contract[cid] += 1
        asked.update((cid, cat) for cat in cats)

    def pick(pred):
        cand = [c for c in contracts if per_contract[c["contract_id"]] < 3 and pred(c)]
        return rng.choice(cand) if cand else None

    cats = list(config.CATEGORIES)
    i = 0
    while sum(q["type"] == "single" for q in qs) < n_single and i < 10 * n_single:
        cat = cats[i % len(cats)]; i += 1
        c = pick(lambda c: gold[c["contract_id"]][cat] and (c["contract_id"], cat) not in asked)
        if c:
            add(c, "single", [cat])
    i = 0
    while sum(q["type"] == "multi" for q in qs) < n_multi and i < 10 * n_multi:
        anchor = cats[i % len(cats)]; i += 1
        k = rng.choice((2, 3))
        c = pick(lambda c: gold[c["contract_id"]][anchor] and
                 sum(bool(gold[c["contract_id"]][x]) for x in cats) >= k)
        if c:
            others = [x for x in cats if x != anchor and gold[c["contract_id"]][x]]
            sel = [anchor] + rng.sample(others, k - 1)
            add(c, "multi", sorted(sel, key=cats.index))
    i = 0
    while sum(q["type"] == "unanswerable" for q in qs) < n_un and i < 10 * n_un:
        cat = cats[i % len(cats)]; i += 1
        c = pick(lambda c: cat in c["categories_absent"] and (c["contract_id"], cat) not in asked)
        if c:
            add(c, "unanswerable", [cat])
    return qs


def cmd_questions(a):
    con = store.connect()
    man = load_manifest()
    gold = gold_by_contract(con)
    summary = {}
    with timed() as tm:
        for split in ("validation", "test"):
            qs = generate_questions(man, gold, split)
            qpath(split).write_text("".join(json.dumps(q, ensure_ascii=False) + "\n" for q in qs), encoding="utf-8")
            summary[split] = {t: sum(q["type"] == t for q in qs) for t in ("single", "multi", "unanswerable")}
            summary[split]["categories"] = {c: sum(c in q["categories"] for q in qs) for c in config.CATEGORIES}
    log_run("S4", "questions", tm.seconds, notes=summary)
    print(json.dumps(summary, indent=2))


def load_questions(split):
    return [json.loads(l) for l in qpath(split).read_text(encoding="utf-8").splitlines() if l.strip()]


class Retriever:
    def __init__(self, con=None, graph_name=None, backend="auto"):
        self.con = con or store.connect()
        self.man = load_manifest()
        self.titles = [c["title_for_questions"] for c in self.man["contracts"]]
        self.chunks = {c["id"]: c for c in store.chunks(self.con)}
        self.by_contract = defaultdict(list)
        for c in self.chunks.values():
            self.by_contract[c["contract_id"]].append(c["id"])
        self.pos = {i: (c["page"], c["start"]) for i, c in self.chunks.items()}
        z = np.load(config.CACHE / "minilm_chunks.npz", allow_pickle=False)
        self.emb = dict(zip(z["ids"].tolist(), z["emb"]))
        self._bm25, self._dense, self._model = {}, {}, None
        self.graph_name = graph_name or main_graph()
        self.backend = backend
        self._graph = None
        self.seed_nodes_map = defaultdict(set)
        for chunk, s, o in self.con.execute("SELECT chunk_id, subject, object FROM relations WHERE graph=? AND accepted=1",
                                            (self.graph_name,)):
            self.seed_nodes_map[chunk].update((s, o))

    def encode(self, q):
        if self._model is None:
            from sentence_transformers import SentenceTransformer
            self._model = SentenceTransformer(config.ENCODER, device="cpu")
        return self._model.encode([q], normalize_embeddings=True, show_progress_bar=False)[0]

    def graph(self):
        if self._graph is None:
            from .graph.query import SQLiteGraph, Neo4jGraph
            self._graph = SQLiteGraph(self.con, self.graph_name)
            if self.backend in ("auto", "neo4j"):
                try:
                    if read_json("neo4j.json").get("status") == "ok":
                        from .stage3 import neo4j_driver
                        d = neo4j_driver(wait=5)
                        if d is not None:
                            self._graph = Neo4jGraph(d, self.graph_name)
                except FileNotFoundError:
                    pass
        return self._graph

    def bm25(self, cid):
        if cid not in self._bm25:
            self._bm25[cid] = RC.BM25Index([self.chunks[i] for i in self.by_contract[cid]])
        return self._bm25[cid]

    def dense(self, cid):
        if cid not in self._dense:
            ids = self.by_contract[cid]
            self._dense[cid] = RC.DenseIndex(ids, np.stack([self.emb[i] for i in ids]), self.encode)
        return self._dense[cid]

    def rank(self, system, question, exp=None):
        cid, fail = RC.resolve_contract(question, self.titles)
        if fail:
            return {"contract_id": None, "ranking": [], "failure": fail, "info": {}}
        q = RC.query_text(question)
        if system == "bm25":
            return {"contract_id": cid, "ranking": self.bm25(cid).rank(q), "failure": None, "info": {}}
        if system == "dense":
            return {"contract_id": cid, "ranking": self.dense(cid).rank(q), "failure": None, "info": {}}
        sc = RC.rrf([self.bm25(cid).rank(q), self.dense(cid).rank(q)])
        if system == "hybrid":
            return {"contract_id": cid, "ranking": RC.order_scores(sc, self.pos), "failure": None, "info": {}, "scores": sc}
        exp = exp or read_json("graph_expansion_config.json")
        ranking, info = RC.expand(sc, self.pos, self.graph(), cid, lambda s: self.seed_nodes_map.get(s, set()),
                                  exp["max_hops"], exp["max_added_passages"])
        return {"contract_id": cid, "ranking": ranking, "failure": None, "info": info, "scores": sc}


def main_graph():
    p = config.RESULTS / "extraction_stats_llm.json"
    if p.exists() and json.loads(p.read_text(encoding="utf-8")).get("accepted"):
        return "llm"
    return "rules"


def eval_questions(ret, qs, systems, exp=None, aliases=None):
    rows = []
    aliases = aliases or {}
    for q in qs:
        for s in systems:
            t0 = time.perf_counter()
            r = ret.rank(s, q["question"], exp)
            dt = time.perf_counter() - t0
            gold = effective_gold(q, aliases)
            ok_contract = r["failure"] is None and r["contract_id"] == q["contract_id"]
            row = {"qid": q["qid"], "type": q["type"], "contract_id": q["contract_id"], "system": s,
                   "filter_failure": None if ok_contract else (r["failure"] or "wrong contract"),
                   "seconds": dt, "top10": r["ranking"][:10], "hop_class": q.get("hop_class", "not-labeled")}
            for k in (5, 10):
                if q["type"] == "unanswerable":
                    row[f"recall@{k}"], row[f"complete@{k}"] = None, None
                elif not ok_contract:
                    row[f"recall@{k}"], row[f"complete@{k}"] = 0.0, False
                else:
                    row[f"recall@{k}"], row[f"complete@{k}"] = RC.recall_at(r["ranking"], gold, k)
            rows.append(row)
    return rows


def summarize(rows, systems):
    out = {}
    for s in systems:
        rs = [r for r in rows if r["system"] == s]
        d = {}
        for subset in ("overall", "single", "multi"):
            sub = [r for r in rs if r["type"] != "unanswerable" and (subset == "overall" or r["type"] == subset)]
            d[subset] = {"n": len(sub)}
            for k in (5, 10):
                d[subset][f"recall@{k}"] = float(np.mean([r[f"recall@{k}"] for r in sub])) if sub else None
                d[subset][f"complete@{k}"] = float(np.mean([r[f"complete@{k}"] for r in sub])) if sub else None
        secs = sorted(r["seconds"] for r in rs)
        d["latency_seconds"] = {"median": statistics.median(secs), "p95": float(np.percentile(secs, 95))} if secs else {}
        d["contract_filter_failures"] = sum(r["filter_failure"] is not None for r in rs)
        out[s] = d
    return out


def cmd_retrieve_eval(a):
    con = store.connect()
    graph = main_graph()
    ret = Retriever(con, graph)
    with timed() as tm:
        val = load_questions("validation")
        assert all(q["split"] == "validation" for q in val)
        grid = []
        for h in (1, 2):
            for m in (5, 10, 20):
                rows = eval_questions(ret, [q for q in val if q["type"] == "multi"], ["hybrid_graph"],
                                      {"max_hops": h, "max_added_passages": m})
                grid.append({"max_hops": h, "max_added_passages": m,
                             "val_multi_recall@10": float(np.mean([r["recall@10"] for r in rows]))})
        best = sorted(grid, key=lambda g: (-g["val_multi_recall@10"], g["max_hops"], g["max_added_passages"]))[0]
        cfg = {"max_hops": best["max_hops"], "max_added_passages": best["max_added_passages"], "seed_count": config.SEED_COUNT,
               "graph": graph, "graph_backend": ret.graph().backend, "grid": grid,
               "rule": "max validation multi-clause Recall@10; ties -> smaller values",
               "frozen_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
        write_json("graph_expansion_config.json", cfg)
        val_rows = eval_questions(ret, val, SYSTEMS, cfg)
        test = load_questions("test")
        rel_by_contract = defaultdict(list)
        for chunk, subj, obj, cid in ret.con.execute("SELECT r.chunk_id, r.subject, r.object, c.contract_id FROM relations r JOIN chunks c ON c.id=r.chunk_id WHERE r.graph=? AND r.accepted=1", (graph,)):
            rel_by_contract[cid].append((chunk, subj, obj))
        for q in test:
            q["hop_class"] = relation_hop_label(q, rel_by_contract[q["contract_id"]])
        aliases_path = config.RESULTS / "evidence_adjudication.csv"
        aliases = load_adjudicated_aliases(aliases_path)
        rows = eval_questions(ret, test, SYSTEMS, cfg, aliases=aliases)
        summ = summarize(rows, SYSTEMS)

        def paired(metric, typ):
            by = defaultdict(dict)
            for r in rows:
                if r["type"] != "unanswerable" and (typ == "overall" or r["type"] == typ):
                    by[r["qid"]][r["system"]] = r[metric]; by[r["qid"]]["contract_id"] = r["contract_id"]
            return [v for v in by.values() if "hybrid" in v and "hybrid_graph" in v]
        boot = {f"{t}_{m}": paired_bootstrap(paired(m, t), "hybrid", "hybrid_graph")
                for t in ("multi", "overall") for m in ("recall@10", "recall@5")}
        head = boot["multi_recall@10"]
        result = {"split": "test", "evaluated_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                  "n_questions": len(test), "graph": graph, "graph_backend": ret.graph().backend,
                  "expansion_config": {k: cfg[k] for k in ("max_hops", "max_added_passages", "seed_count")},
                  "systems": summ, "validation_systems": summarize(val_rows, SYSTEMS),
                  "bootstrap_hybrid_graph_minus_hybrid": boot,
                  "target_plus5pp_multi_recall@10": {"target": 0.05, "observed_diff": head["diff"],
                                                     "met": bool(head["diff"] is not None and head["diff"] >= 0.05),
                                                     "ci95": head["ci95"]},
                  "pool_size": config.POOL_SIZE, "rrf_k": config.RRF_K,
                  "notes": "Recall@k over evidence units (one per required category); unanswerable questions excluded "
                           "from recall; contract-filter failures count as misses for all systems."}
        result["evidence_reference_policy"] = {"initial": "CUAD spans aligned to chunks", "additional_correct_passages": "pooled top-10 non-reference passages are human-adjudicated; accepted passages become aliases for the same evidence unit", "adjudication_file": "evidence_adjudication.csv", "accepted_aliases": sum(len(v) for v in aliases.values())}
        result["hop_class_counts"] = {h: sum(q.get("hop_class") == h for q in test) for h in ("1-hop", "multi-hop", "unlinked", "unanswerable")}
        write_candidate_sheet(config.RESULTS / "evidence_candidates.csv", test, rows, ret.chunks, aliases)
        write_json("retrieval.json", result)
        with open(config.RESULTS / "per_question.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=["qid", "type", "contract_id", "system", "recall@5", "recall@10", "complete@5",
                                              "complete@10", "filter_failure", "seconds", "top10", "hop_class"])
            w.writeheader()
            for r in rows:
                w.writerow({**r, "top10": " ".join(r["top10"]), "seconds": round(r["seconds"], 4)})
    log_run("S4", "retrieve-eval", tm.seconds, models={"encoder": config.ENCODER, "graph": graph},
            notes={"multi_r10": {s: summ[s]["multi"]["recall@10"] for s in SYSTEMS}, "diff": head})
    print(json.dumps({"config": {k: cfg[k] for k in ("max_hops", "max_added_passages")},
                      "multi_recall@10": {s: summ[s]["multi"]["recall@10"] for s in SYSTEMS},
                      "overall_recall@10": {s: summ[s]["overall"]["recall@10"] for s in SYSTEMS},
                      "bootstrap_multi_r10": head}, indent=2))
