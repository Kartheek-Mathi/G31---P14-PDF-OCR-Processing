import json, sqlite3
from pathlib import Path
from .. import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS contracts(contract_id TEXT PRIMARY KEY, sha256 TEXT, split TEXT, pages INTEGER,
  ocr_unavailable INTEGER, attribution TEXT, log TEXT);
CREATE TABLE IF NOT EXISTS pages(contract_id TEXT, page INTEGER, text TEXT, method TEXT, PRIMARY KEY(contract_id, page));
CREATE TABLE IF NOT EXISTS chunks(id TEXT PRIMARY KEY, contract_id TEXT, page INTEGER, start INTEGER, "end" INTEGER,
  heading TEXT, text TEXT, wordpieces INTEGER);
CREATE INDEX IF NOT EXISTS chunks_contract ON chunks(contract_id);
CREATE TABLE IF NOT EXISTS labels(chunk_id TEXT, category TEXT, PRIMARY KEY(chunk_id, category));
CREATE TABLE IF NOT EXISTS chunk_scores(chunk_id TEXT, category TEXT, model TEXT, prob REAL, positive INTEGER,
  PRIMARY KEY(chunk_id, category, model));
CREATE TABLE IF NOT EXISTS nodes(id TEXT, graph TEXT, contract_id TEXT, type TEXT, name TEXT, PRIMARY KEY(id, graph));
CREATE TABLE IF NOT EXISTS relations(rid INTEGER PRIMARY KEY AUTOINCREMENT, graph TEXT, subject TEXT, predicate TEXT,
  object TEXT, object_text TEXT, quote TEXT, contract_id TEXT, page INTEGER, chunk_id TEXT, extractor TEXT,
  accepted INTEGER, reject_reason TEXT, condition TEXT, negated INTEGER, relative INTEGER, semantic_support TEXT);
CREATE INDEX IF NOT EXISTS rel_graph ON relations(graph, contract_id);
"""


def connect(path: Path = None) -> sqlite3.Connection:
    path = Path(path or config.DB)
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(path))
    con.row_factory = sqlite3.Row
    con.executescript(SCHEMA)
    return con


def put_contract(con, cid, sha, split, pages, ocr_unavailable, attribution, log: dict):
    con.execute("INSERT OR REPLACE INTO contracts VALUES(?,?,?,?,?,?,?)",
                (cid, sha, split, pages, ocr_unavailable, attribution, json.dumps(log)))


def chunks(con, contract_id=None, split=None) -> list:
    q = "SELECT c.* FROM chunks c JOIN contracts k ON k.contract_id=c.contract_id WHERE 1=1"
    args = []
    if contract_id is not None:
        q += " AND c.contract_id=?"; args.append(contract_id)
    if split is not None:
        q += " AND k.split=?"; args.append(split)
    q += " ORDER BY c.contract_id, c.page, c.start"
    return [dict(r) for r in con.execute(q, args)]


def labels(con) -> dict:
    out = {}
    for r in con.execute("SELECT chunk_id, category FROM labels"):
        out.setdefault(r[0], set()).add(r[1])
    return out


def relations(con, graph, contract_id=None, accepted_only=True) -> list:
    q = "SELECT * FROM relations WHERE graph=?"
    args = [graph]
    if contract_id is not None:
        q += " AND contract_id=?"; args.append(contract_id)
    if accepted_only:
        q += " AND accepted=1"
    return [dict(r) for r in con.execute(q + " ORDER BY rid", args)]
