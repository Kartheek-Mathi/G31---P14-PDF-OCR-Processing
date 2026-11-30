import re
from .. import config

TOKEN_RE = re.compile(r"\w+")
CONTRACT_RE = re.compile(r'Contract "(.+?)"\s*:')


def tokens(text: str) -> list:
    return TOKEN_RE.findall(text.lower())


def resolve_contract(question: str, titles: list):
    from ..parsing.align import normalize
    m = CONTRACT_RE.search(question)
    if not m:
        return None, "no contract reference"
    want = normalize(m.group(1))
    hits = [t for t in titles if normalize(t) == want]
    if len(hits) != 1:
        return None, f"{len(hits)} matching contracts"
    return hits[0], None


def query_text(question: str) -> str:
    return CONTRACT_RE.sub("", question, count=1).strip()


class BM25Index:
    def __init__(self, chunks: list):
        from rank_bm25 import BM25Okapi
        self.ids = [c["id"] for c in chunks]
        self.bm = BM25Okapi([tokens(c["text"]) or ["_"] for c in chunks], k1=1.5, b=0.75)

    def rank(self, query: str, k: int = config.POOL_SIZE) -> list:
        sc = self.bm.get_scores(tokens(query))
        order = sorted(range(len(self.ids)), key=lambda i: (-sc[i], i))
        return [self.ids[i] for i in order[:k]]


class DenseIndex:
    def __init__(self, ids: list, emb, encode):
        self.ids, self.emb, self.encode = ids, emb, encode

    def rank(self, query: str, k: int = config.POOL_SIZE) -> list:
        import numpy as np
        q = self.encode(query)
        sc = self.emb @ np.asarray(q).ravel()
        order = sorted(range(len(self.ids)), key=lambda i: (-float(sc[i]), i))
        return [self.ids[i] for i in order[:k]]


def rrf(rankings: list, k: int = config.RRF_K) -> dict:
    out = {}
    for r in rankings:
        for i, c in enumerate(r, start=1):
            out[c] = out.get(c, 0.0) + 1.0 / (k + i)
    return out


def order_scores(scores: dict, pos: dict, tie: dict = None) -> list:
    tie = tie or {}
    return sorted(scores, key=lambda c: (-scores[c], -tie.get(c, scores[c]), pos.get(c, (10 ** 9, 0))))


def expand(hybrid_scores: dict, pos: dict, graph, contract_id: str, seed_nodes, max_hops: int, max_added: int,
           n_seeds: int = config.SEED_COUNT) -> tuple:
    from ..graph.query import neighbors
    ranked = order_scores(hybrid_scores, pos)
    seeds = ranked[:n_seeds]
    contrib = {}
    for s in seeds:
        nodes = seed_nodes(s)
        if not nodes:
            continue
        for _rid, chunk, hop in neighbors(graph, contract_id, nodes, max_hops):
            if chunk in seeds:
                continue
            sc = hybrid_scores[s] / (1 + hop)
            if chunk not in contrib or sc > contrib[chunk][0]:
                contrib[chunk] = (sc, hybrid_scores[s], hop)
    added = sorted(contrib.items(), key=lambda kv: (-kv[1][0], pos.get(kv[0], (10 ** 9, 0))))[:max_added]
    final = dict(hybrid_scores)
    tie = {c: v for c, v in hybrid_scores.items()}
    for chunk, (sc, seed_rrf, _h) in added:
        if sc > final.get(chunk, 0.0):
            final[chunk] = sc; tie[chunk] = seed_rrf
    return order_scores(final, pos, tie), {"seeds": seeds, "added": [c for c, _ in added]}


_TOK = {"name": None, "tok": None}


def _tokenizer():
    if _TOK["tok"] is None:
        from transformers import AutoTokenizer
        try:
            _TOK["tok"] = AutoTokenizer.from_pretrained(config.QWEN_TOKENIZER); _TOK["name"] = config.QWEN_TOKENIZER
        except Exception:
            _TOK["tok"] = AutoTokenizer.from_pretrained(config.ENCODER); _TOK["name"] = config.ENCODER + " (fallback)"
    return _TOK["tok"]


def tokenizer_name() -> str:
    _tokenizer(); return _TOK["name"]


def count_tokens(text: str, tok=None) -> int:
    tok = tok or _tokenizer()
    return len(tok(text, add_special_tokens=False)["input_ids"])


def fit_budget(ranked_ids: list, text_of: dict, budget: int = config.BUDGET_TOKENS, counter=None) -> list:
    counter = counter or count_tokens
    out, used = [], 0
    for c in ranked_ids:
        n = counter(text_of[c])
        if used + n > budget:
            break
        out.append(c); used += n
    return out


def recall_at(ranking: list, gold: dict, k: int) -> tuple:
    top = set(ranking[:k])
    units = [bool(top & g) for g in gold.values()]
    return (sum(units) / len(units), all(units)) if units else (None, None)
