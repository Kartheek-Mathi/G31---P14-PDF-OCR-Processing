from __future__ import annotations
import csv, json
from pathlib import Path
from collections import defaultdict, deque


def load_adjudicated_aliases(path: Path) -> dict[tuple[str, str], set[str]]:
    out = defaultdict(set)
    if not path.exists():
        return out
    with path.open(encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            if str(r.get("decision", "")).strip().lower() in {"accept", "accepted", "yes", "correct", "1"}:
                out[(r["qid"], r["category"])].add(r["candidate_chunk_id"])
    return out


def effective_gold(question: dict, aliases: dict) -> dict[str, set[str]]:
    gold = {cat: set(ids) for cat, ids in question.get("gold", {}).items()}
    for cat in gold:
        gold[cat].update(aliases.get((question["qid"], cat), set()))
    return gold


def write_candidate_sheet(path: Path, questions: list[dict], rows: list[dict], chunks: dict,
                          aliases: dict | None = None, top_k: int = 10) -> int:
    aliases = aliases or {}
    qmap = {q["qid"]: q for q in questions if q.get("type") != "unanswerable"}
    pooled = defaultdict(set)
    for r in rows:
        if r["qid"] in qmap:
            pooled[r["qid"]].update(r.get("top10", [])[:top_k])
    records = []
    for qid, ids in sorted(pooled.items()):
        q = qmap[qid]
        current = effective_gold(q, aliases)
        known = set().union(*current.values()) if current else set()
        for cid in sorted(ids - known):
            c = chunks.get(cid)
            if not c:
                continue
            records.append({
                "qid": qid, "question": q["question"], "candidate_chunk_id": cid,
                "page": c.get("page"), "candidate_text": c.get("text", ""),
                "category": "", "decision": "", "reviewer": "", "notes": ""
            })
    path.parent.mkdir(parents=True, exist_ok=True)
    fields = ["qid", "question", "candidate_chunk_id", "page", "candidate_text",
              "category", "decision", "reviewer", "notes"]
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields); w.writeheader(); w.writerows(records)
    return len(records)


def relation_hop_label(question: dict, relation_rows: list[tuple[str, str, str]]) -> str:
    if question.get("type") == "unanswerable": return "unanswerable"
    if question.get("type") == "single": return "1-hop"
    gold_chunks = set().union(*(set(v) for v in question.get("gold", {}).values()))
    edges = [(c, s, o) for c, s, o in relation_rows if c in gold_chunks]
    if len(edges) < 2: return "unlinked"
    adj = defaultdict(set)
    for _, s, o in edges:
        adj[s].add(o); adj[o].add(s)
    def dist(starts, targets):
        dq = deque((x, 0) for x in starts); seen = set(starts)
        while dq:
            x, d = dq.popleft()
            if x in targets: return d
            for y in adj[x]:
                if y not in seen: seen.add(y); dq.append((y, d + 1))
        return None
    distances = []
    for i, (_, s1, o1) in enumerate(edges):
        for _, s2, o2 in edges[i+1:]:
            d = dist({s1, o1}, {s2, o2})
            if d is not None: distances.append(d)
    if not distances: return "unlinked"
    return "1-hop" if max(distances) == 0 else "multi-hop"
