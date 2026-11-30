import hashlib, random, re, unicodedata
from collections import Counter, defaultdict
from .. import config

ATTRIBUTION = ("CUAD v1, The Atticus Project, CC BY 4.0 (https://www.atticusprojectai.org/cuad); "
               "Hendrycks et al., 'CUAD: An Expert-Annotated NLP Dataset for Legal Contract Review', 2021.")
MAX_BYTES, MAX_PAGES, MIN_CATS = 20 * 1024 * 1024, 50, 4


def pdf_stats(data: bytes) -> dict:
    from pypdf import PdfReader
    import io
    r = PdfReader(io.BytesIO(data))
    n = len(r.pages)
    text_pages = 0
    if n <= MAX_PAGES:
        for p in r.pages:
            try:
                if len((p.extract_text() or "").strip()) >= 20:
                    text_pages += 1
            except Exception:
                pass
    return {"pages": n, "text_coverage": text_pages / n if n else 0.0}


def eligible(info: dict, min_cov: float) -> bool:
    return (info["bytes"] <= MAX_BYTES and info["pages"] <= MAX_PAGES and info["text_coverage"] >= min_cov
            and len(info["categories_present"]) >= MIN_CATS)


def company_prefix(name: str) -> str:
    head = name.split("_", 1)[0]
    return re.sub(r"[\W_]+", "", unicodedata.normalize("NFKC", head).casefold())


class UnionFind:
    def __init__(self, items):
        self.p = {i: i for i in items}

    def find(self, x):
        while self.p[x] != x:
            self.p[x] = self.p[self.p[x]]; x = self.p[x]
        return x

    def union(self, a, b):
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.p[max(ra, rb)] = min(ra, rb)


def families(titles: list, texts: dict, threshold: float = 0.90) -> dict:
    titles = sorted(titles)
    uf = UnionFind(titles)
    by_prefix = defaultdict(list)
    for t in titles:
        by_prefix[company_prefix(t)].append(t)
    for group in by_prefix.values():
        for t in group[1:]:
            uf.union(group[0], t)
    if len(titles) > 1:
        from sklearn.feature_extraction.text import TfidfVectorizer
        from sklearn.metrics.pairwise import cosine_similarity
        X = TfidfVectorizer().fit_transform([texts.get(t, "")[:5000] for t in titles])
        S = cosine_similarity(X)
        for i in range(len(titles)):
            for j in range(i + 1, len(titles)):
                if S[i, j] >= threshold:
                    uf.union(titles[i], titles[j])
    return {t: uf.find(t) for t in titles}


def select(infos: dict, n: int, seed: int = config.SEED, min_pos: int = 15) -> list:
    rng = random.Random(seed)
    pool = sorted(infos)
    rng.shuffle(pool)
    chosen = []
    counts = Counter()
    for cat in sorted(config.CATEGORIES, key=lambda c: sum(c in infos[t]["categories_present"] for t in pool)):
        for t in pool:
            if counts[cat] >= min_pos or len(chosen) >= n:
                break
            if t not in chosen and cat in infos[t]["categories_present"]:
                chosen.append(t)
                counts.update(infos[t]["categories_present"])
    for t in pool:
        if len(chosen) >= n:
            break
        if t not in chosen:
            chosen.append(t); counts.update(infos[t]["categories_present"])
    return sorted(chosen)


def _assign(fams: dict, order: list, sizes: dict) -> dict:
    load = {s: 0 for s in sizes}
    out = {}
    for fid in order:
        s = max(sizes, key=lambda k: ((sizes[k] - load[k]) / sizes[k], -list(sizes).index(k)))
        for t in fams[fid]:
            out[t] = s
        load[s] += len(fams[fid])
    return out


def shortfalls(split: dict, cats: dict, min_per_split: int = 3) -> dict:
    short = {}
    for s in ("validation", "test"):
        for c in config.CATEGORIES:
            k = sum(1 for t, sp in split.items() if sp == s and c in cats[t])
            if k < min_per_split:
                short[f"{s}:{c}"] = k
    return short


def make_splits(family_of: dict, cats: dict, sizes: dict = None, seed: int = config.SEED, tries: int = 200):
    sizes = sizes or config.SPLIT_SIZES
    fams = defaultdict(list)
    for t, f in family_of.items():
        fams[f].append(t)
    rng = random.Random(seed)
    best = None
    for _ in range(tries):
        ids = sorted(fams)
        rng.shuffle(ids)
        order = sorted(ids, key=lambda f: -len(fams[f]))
        split = _assign(fams, order, sizes)
        sf = shortfalls(split, cats)
        score = (sum(3 - v for v in sf.values()), _size_error(split, sizes))
        if best is None or score < best[0]:
            best = (score, split, sf)
        if not sf and score[1] == 0:
            break
    return best[1], best[2]


def _size_error(split, sizes):
    c = Counter(split.values())
    return sum(abs(c[s] - n) for s, n in sizes.items())


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()
