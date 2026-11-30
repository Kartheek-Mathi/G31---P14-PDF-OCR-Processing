import csv, json, random, time
from . import config
from .commands import write_json
from .run_log import log_run, timed
from .graph import store
from .retrieval import core as RC
from .answer import generate as G


def answer_one(ret, client, system, question, exp=None):
    r = ret.rank(system, question, exp)
    if r["failure"]:
        return {"abstained": True, "answer": G.ABSTAIN, "claims": [], "evidence": [], "failure": r["failure"],
                "invalid_citations": 0, "invalid_output": False, "seconds": 0.0}
    text_of = {i: ret.chunks[i]["text"] for i in r["ranking"]}
    ev = RC.fit_budget(r["ranking"], text_of)
    t0 = time.perf_counter()
    try:
        payload = client.chat(G.messages(question, G.format_evidence(ev, ret.chunks)), G.ANSWER_SCHEMA, timeout=600)
    except Exception as e:
        payload = None
    out = G.postprocess(payload, ev)
    out.update({"evidence": ev, "failure": None, "seconds": round(time.perf_counter() - t0, 2), "payload": payload})
    return out


def cmd_answer_eval(a):
    from .extract.llm import Ollama
    from .stage4 import Retriever, load_questions, SYSTEMS, main_graph
    from .stage2 import _gold_spans
    from .commands import load_manifest
    client = Ollama()
    if not client.available():
        write_json("answers.json", {"status": "not run", "reason": "LLM unavailable (Ollama model missing)"})
        print("not run"); return 0
    ret = Retriever(store.connect(), main_graph())
    qs = load_questions("test")
    spans = _gold_spans(load_manifest())
    cache_p = config.CACHE / "answers_seed573.jsonl"
    cache = {}
    if cache_p.exists():
        for l in cache_p.read_text(encoding="utf-8").splitlines():
            if l.strip():
                d = json.loads(l); cache[(d["qid"], d["system"])] = d
    with timed() as tm, open(cache_p, "a", encoding="utf-8") as f:
        for k, q in enumerate(qs):
            for s in SYSTEMS:
                if (q["qid"], s) in cache:
                    continue
                r = answer_one(ret, client, s, q["question"])
                r.update({"qid": q["qid"], "system": s})
                cache[(q["qid"], s)] = r
                f.write(json.dumps(r) + "\n"); f.flush()
            (config.CACHE / "answers_progress.txt").write_text(f"{k + 1}/{len(qs)} {time.strftime('%H:%M:%S')}\n")
    res = {"status": "ok", "model": client.model, "options": client.options, "budget_tokens": config.BUDGET_TOKENS,
           "tokenizer": RC.tokenizer_name(), "graph": ret.graph_name, "n_questions": len(qs), "systems": {},
           "notes": "citation precision is an automatic proxy vs gold evidence chunks; human correctness ratings pending"}
    for s in SYSTEMS:
        recs = []
        for q in qs:
            r = cache[(q["qid"], s)]
            if not r.get("failure"):
                r = {**r, **G.postprocess(r.get("payload"), r["evidence"])}
                cache[(q["qid"], s)] = r
            gold_chunks = {c for v in q["gold"].values() for c in v}
            gold_texts = [sp["text"] for sp in spans[q["contract_id"]] if sp["category"] in q["categories"]]
            recs.append({**r, "type": q["type"], "categories": q["categories"], "gold_chunks": gold_chunks,
                         "gold_texts": gold_texts})
        m = G.metrics(recs)
        secs = sorted(r["seconds"] for r in recs if r["seconds"])
        m["answer_seconds"] = {"median": secs[len(secs) // 2], "p95": secs[int(0.95 * (len(secs) - 1))]} if secs else {}
        res["systems"][s] = m
    write_json("answers.json", res)
    rng = random.Random(config.SEED)
    rows = [(q, s) for q in qs for s in SYSTEMS]
    rng.shuffle(rows)
    key = []
    with open(config.RESULTS / "human_rating_sheet.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["item", "question", "answer", "cited_chunks", "correct(1/0)", "rater", "notes"])
        for n, (q, s) in enumerate(rows, 1):
            r = cache[(q["qid"], s)]
            w.writerow([n, q["question"], r["answer"], " ".join(c for cl in r["claims"] for c in cl["citations"]), "", "", ""])
            key.append({"item": n, "qid": q["qid"], "system": s})
    write_json("human_rating_key_do_not_open_before_rating.json", key)
    log_run("S5", "answer-eval", tm.seconds, models={"llm": client.model}, notes={s: res["systems"][s]["abstention_accuracy"]
                                                                                    for s in SYSTEMS})
    print(json.dumps({s: {k: v for k, v in m.items() if k in ("abstention_accuracy", "citation_precision_proxy_vs_gold_evidence",
                                                                "citation_coverage", "token_f1_short_answers")}
                      for s, m in res["systems"].items()}, indent=2))
