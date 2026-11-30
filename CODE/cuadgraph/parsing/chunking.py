import hashlib, re
from .. import config

HEADING_RE = re.compile(r"^(\d+(\.\d+)*\.?|ARTICLE [IVXLC\d]+|Section \d+)\b.*")
UNIT_START_RE = re.compile(r"^\s*(\d+(\.\d+)*\.?\s|ARTICLE [IVXLC\d]+|Section \d+|\(?[a-zA-Z]\)\s|\(?[ivx]+\)\s|[A-Z]\.\s)")


def is_heading(line: str) -> bool:
    s = line.strip()
    if not s:
        return False
    if HEADING_RE.match(s):
        return True
    letters = [ch for ch in s if ch.isalpha()]
    return bool(letters) and s.upper() == s and len(s.split()) <= 12


def _lines(text: str):
    pos = 0
    for line in text.splitlines(keepends=True):
        yield pos, line
        pos += len(line)


def heading_for(text: str, start: int) -> str:
    found = ""
    for pos, line in _lines(text):
        if pos > start:
            break
        if is_heading(line):
            found = line.strip()
    return found


def clause_units(text: str) -> list:
    bounds = [0]
    for pos, line in _lines(text):
        if pos and (not line.strip() or UNIT_START_RE.match(line)):
            bounds.append(pos)
    bounds.append(len(text))
    units = []
    for a, b in zip(bounds, bounds[1:]):
        seg = text[a:b]
        lead = len(seg) - len(seg.lstrip())
        trail = len(seg.rstrip())
        a2, b2 = a + lead, a + trail
        if b2 - a2 >= 8:
            units.append((a2, b2))
    return units


def chunk_id(doc: str, page: int, start: int) -> str:
    return hashlib.sha256(f"{doc}|{page}|{start}".encode("utf-8")).hexdigest()[:24]


def chunk_page(doc: str, page: int, text: str, offsets_fn, max_wp: int = config.CHUNK_WP,
               overlap: int = config.OVERLAP_WP) -> list:
    out = []
    for a, b in clause_units(text):
        unit = text[a:b]
        offs = offsets_fn(unit)
        if not offs:
            continue
        if len(offs) <= max_wp:
            spans = [(0, len(offs))]
        else:
            spans, i, step = [], 0, max_wp - overlap
            while True:
                spans.append((i, min(i + max_wp, len(offs))))
                if i + max_wp >= len(offs):
                    break
                i += step
        for i, j in spans:
            s = a + (offs[i][0] if i else 0)
            e = a + (offs[j - 1][1] if j < len(offs) else len(unit))
            out.append({"id": chunk_id(doc, page, s), "contract_id": doc, "page": page, "start": s, "end": e,
                        "heading": heading_for(text, s), "text": text[s:e], "wordpieces": j - i})
    return out


_TOK = None


def minilm_offsets(text: str) -> list:
    global _TOK
    if _TOK is None:
        from transformers import AutoTokenizer
        _TOK = AutoTokenizer.from_pretrained(config.ENCODER)
    enc = _TOK(text, add_special_tokens=False, return_offsets_mapping=True, truncation=False)
    return [tuple(o) for o in enc["offset_mapping"]]
