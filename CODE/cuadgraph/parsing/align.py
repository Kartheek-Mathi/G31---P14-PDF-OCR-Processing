import unicodedata


def normalize_map(text: str):
    out, idx = [], []
    prev_space = True
    for i, ch in enumerate(text):
        n = unicodedata.normalize("NFKC", ch).casefold()
        for c in n:
            if c.isspace():
                if prev_space:
                    continue
                out.append(" "); idx.append(i); prev_space = True
            else:
                out.append(c); idx.append(i); prev_space = False
    while out and out[-1] == " ":
        out.pop(); idx.pop()
    return "".join(out), idx


def normalize(text: str) -> str:
    return normalize_map(text)[0]


def align_span(needle: str, hay_norm: str, hay_idx: list, threshold: float = 90.0):
    n = normalize(needle)
    if not n:
        return {"status": "failed", "start": None, "end": None, "score": 0.0}
    k = hay_norm.find(n)
    if k >= 0:
        return {"status": "exact", "start": hay_idx[k], "end": hay_idx[k + len(n) - 1] + 1, "score": 100.0}
    from rapidfuzz import fuzz
    r = fuzz.partial_ratio_alignment(n, hay_norm, score_cutoff=threshold)
    if r is not None and r.score >= threshold and r.dest_end > r.dest_start:
        return {"status": "fuzzy", "start": hay_idx[r.dest_start], "end": hay_idx[r.dest_end - 1] + 1,
                "score": round(r.score, 2)}
    return {"status": "failed", "start": None, "end": None, "score": 0.0 if r is None else round(r.score, 2)}


def concat_pages(pages: list):
    parts, offsets, pos = [], [], 0
    for p in pages:
        offsets.append((p["page"], pos))
        parts.append(p["text"]); pos += len(p["text"]) + 1
    return "\n".join(parts), offsets


def overlapping_chunks(start: int, end: int, chunks: list, page_offsets: dict) -> list:
    out = []
    for c in chunks:
        a = page_offsets[c["page"]] + c["start"]; b = page_offsets[c["page"]] + c["end"]
        if a < end and start < b:
            out.append(c["id"])
    return out
