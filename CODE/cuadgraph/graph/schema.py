import re, unicodedata
from .. import config


def norm_name(s: str) -> str:
    s = unicodedata.normalize("NFKC", s or "").casefold()
    s = re.sub(r"[^\w\s]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def node_id(contract_id: str, typ: str, name: str) -> str:
    assert typ in config.NODE_TYPES, typ
    return f"{contract_id}::{typ}::{norm_name(name) if typ not in ('Contract', 'Clause') else name}"


def contract_node(contract_id: str) -> str:
    return node_id(contract_id, "Contract", contract_id)


def object_node(contract_id: str, predicate: str, obj: str, aliases: dict = None) -> str:
    typ = config.PREDICATE_OBJECT_TYPE[predicate]
    n = norm_name(obj)
    if aliases and typ == "Party":
        n = aliases.get(n, n)
    return f"{contract_id}::{typ}::{n}"


def review_candidates(contract_id: str, names: list, threshold: float = 92.0) -> list:
    from rapidfuzz import fuzz
    uniq = sorted({norm_name(n) for n in names if norm_name(n)})
    rows = []
    for i, a in enumerate(uniq):
        for b in uniq[i + 1:]:
            s = fuzz.ratio(a, b)
            if s >= threshold:
                rows.append({"contract_id": contract_id, "name_a": a, "name_b": b, "score": round(s, 1)})
    return rows
