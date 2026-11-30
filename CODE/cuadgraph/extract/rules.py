import re
from ..parsing.align import normalize
from .. import config

MONTHS = r"(?:January|February|March|April|May|June|July|August|September|October|November|December|Jan\.?|Feb\.?|Mar\.?|Apr\.?|Jun\.?|Jul\.?|Aug\.?|Sept?\.?|Oct\.?|Nov\.?|Dec\.?)"
DATE_RE = re.compile(
    rf"\b(?:{MONTHS}\s+\d{{1,2}}(?:st|nd|rd|th)?,?\s+\d{{4}}"
    rf"|\d{{1,2}}(?:st|nd|rd|th)?\s+(?:day\s+of\s+)?{MONTHS},?\s+\d{{4}}"
    rf"|(?:the\s+)?\d{{1,2}}(?:st|nd|rd|th)?\s+day\s+of\s+{MONTHS},?\s+\d{{4}}"
    r"|\d{1,2}/\d{1,2}/\d{2,4})", re.I)
RELATIVE_RE = re.compile(r"\b(upon (?:the )?(?:signing|execution)|date of (?:the )?(?:last )?(?:signature|execution)|"
                         r"date (?:first|last) (?:written|signed|set forth) above|date (?:on which|that) .{0,40}?(?:signed|executed))",
                         re.I)
NUM = r"(?:\d+|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|fifteen|twenty|thirty|forty|forty-five|sixty|ninety|one hundred twenty|one hundred eighty)"
DURATION_RE = re.compile(rf"\b{NUM}(?:\s*\(\d+\))?\s+(?:calendar\s+|business\s+)?(?:days?|months?|years?)\b", re.I)
GOV_RE = re.compile(r"governed\s+by.{0,80}?laws?\s+of\s+(?:the\s+)?(?:(?:State|Commonwealth|Province|Republic|Kingdom)\s+of\s+)?"
                    r"([A-Z][A-Za-z.]*(?:\s+[A-Z][A-Za-z.]*){0,3})", re.S)
PARTY_INTRO_RE = re.compile(r"\b(?:by\s+and\s+between|between|by\s+and\s+among|among)\s+(.+)", re.I | re.S)
ALIAS_RE = re.compile(r"\(\s*(?:each\s+|individually\s+)?(?:the\s+|a\s+)?(?:hereinafter\s+)?(?:referred\s+to\s+(?:herein\s+)?as\s+)?"
                      r"(?:the\s+)?[\"“”']([^\"“”']{2,40})[\"“”']", re.I)
NEG_RE = re.compile(r"\b(not|never|no)\b", re.I)
COND_RE = re.compile(r"\b(unless|except|provided\s+that|subject\s+to|if)\b", re.I)
NOTICE_CTX = re.compile(r"notice", re.I)
NONRENEW_CTX = re.compile(r"renew|terminat|expir", re.I)
SUBJECT_OK = {"contract", "this agreement", "agreement", "the agreement"}


ABBREV = re.compile(r"(?:\b(?:Inc|Corp|Co|Ltd|L\.?L\.?C|L\.?P|N\.?A|S\.?A|No|Nos|Mr|Mrs|Ms|Dr|St|Jr|Sr|U\.S|vs|etc|i\.e|e\.g|Sec)|\b[A-Z])\.$")


def sentences(text: str):
    start = 0
    for m in re.finditer(r"[.;](?=\s|$)", text):
        end = m.end()
        if text[m.start()] == "." and ABBREV.search(text[max(start, end - 8):end]):
            continue
        seg = text[start:end]
        if seg.strip():
            yield start + (len(seg) - len(seg.lstrip())), seg.strip()
        start = end
    seg = text[start:]
    if seg.strip():
        yield start + (len(seg) - len(seg.lstrip())), seg.strip()


def _qualifiers(sent: str):
    c = COND_RE.search(sent)
    return {"negated": bool(NEG_RE.search(sent)), "condition": sent[c.start():c.start() + 200] if c else None}


def _clean_party(piece: str) -> tuple:
    alias = ALIAS_RE.search(piece)
    head = re.split(r"\(|,\s*(?:a|an)\s|,\s*(?:with|having|whose|located|organized|incorporated)\b|\s+(?:a|an)\s+[A-Z][a-z]+\s+(?:corporation|company|limited)",
                    piece, maxsplit=1)[0]
    head = re.sub(r"^\s*(?:and\s+)?(?:the\s+)?", "", head).strip(" ,;:\n\t\"“”")
    return head, (alias.group(1).strip() if alias else None)


def parties_from(sent: str) -> list:
    m = PARTY_INTRO_RE.search(sent)
    if not m:
        return []
    rest = m.group(1)
    pieces = re.split(r",?\s+and\s+(?=[A-Z])|;\s*(?:and\s+)?", rest)
    out = []
    for p in pieces[:4]:
        name, alias = _clean_party(p)
        if 2 <= len(name) <= 100 and re.match(r"[A-Z0-9]", name) and not re.match(r"(?i)(the\s+)?parties\b", name):
            out.append((name, alias))
    return out


def alias_table(texts: list) -> dict:
    from ..graph.schema import norm_name
    table = {}
    for t in texts:
        for _, s in sentences(t):
            for name, alias in parties_from(s):
                if alias and norm_name(alias) != norm_name(name):
                    table.setdefault(norm_name(alias), norm_name(name))
    return table


def extract_rules(chunk: dict, categories=None) -> list:
    cid = chunk["contract_id"]
    want = lambda p: categories is None or config.PREDICATE_CATEGORY[p] in categories
    out = []

    def emit(pred, obj, sent, relative=False):
        out.append({"subject": cid, "predicate": pred, "object": obj, "quote": sent, "relative": relative,
                    **_qualifiers(sent)})
    for _, s in sentences(chunk["text"]):
        if want("HAS_PARTY"):
            for name, _alias in parties_from(s):
                emit("HAS_PARTY", name, s)
        if want("GOVERNED_BY"):
            m = GOV_RE.search(s)
            if m:
                emit("GOVERNED_BY", re.sub(r"[.,]+$", "", m.group(1).strip()), s)
        if want("EFFECTIVE_ON") and re.search(r"effective", s, re.I):
            d = DATE_RE.search(s)
            if d:
                emit("EFFECTIVE_ON", d.group(0), s)
            else:
                r = RELATIVE_RE.search(s)
                if r:
                    emit("EFFECTIVE_ON", r.group(0), s, relative=True)
        if want("REQUIRES_NOTICE") and NOTICE_CTX.search(s) and NONRENEW_CTX.search(s):
            d = DURATION_RE.search(s)
            if d:
                emit("REQUIRES_NOTICE", d.group(0), s)
    return out


def accept(rel: dict, chunk: dict) -> tuple:
    p = rel.get("predicate")
    if p not in config.PREDICATES:
        return False, "predicate not in schema"
    subj = normalize(str(rel.get("subject", "")))
    if subj != normalize(chunk["contract_id"]) and subj not in SUBJECT_OK:
        return False, "subject is not the contract"
    obj = str(rel.get("object", "")).strip()
    if not obj:
        return False, "empty object"
    typ = config.PREDICATE_OBJECT_TYPE[p]
    if typ == "Date" and not (DATE_RE.search(obj) or (rel.get("relative") and RELATIVE_RE.search(obj))):
        return False, "object is not an explicit or relative date"
    if typ == "Duration" and not DURATION_RE.search(obj):
        return False, "object is not a duration"
    if typ in ("Party", "Jurisdiction") and (len(obj) > 120 or DATE_RE.search(obj)):
        return False, "object type mismatch"
    q = normalize(str(rel.get("quote", "")))
    if not q or q not in normalize(chunk["text"]):
        return False, "quote not in source passage"
    if normalize(obj) not in q:
        return False, "object not in quote"
    return True, None
