from pathlib import Path
from cuadgraph.evalx.evidence import load_adjudicated_aliases, effective_gold, relation_hop_label


def test_adjudicated_aliases_extend_not_replace_gold(tmp_path: Path):
    p = tmp_path / "a.csv"
    p.write_text("qid,category,candidate_chunk_id,decision\nq1,Parties,c2,accept\nq1,Parties,c3,reject\n", encoding="utf-8")
    a = load_adjudicated_aliases(p)
    q = {"qid":"q1", "gold":{"Parties":["c1"]}}
    assert effective_gold(q, a)["Parties"] == {"c1", "c2"}


def test_hop_labels():
    q1={"type":"single","gold":{"A":["c1"]}}
    assert relation_hop_label(q1, [("c1","x","y")]) == "1-hop"
    q2={"type":"multi","gold":{"A":["c1"],"B":["c2"]}}
    assert relation_hop_label(q2, [("c1","x","y"),("c2","y","z")]) == "1-hop"
    q3={"type":"multi","gold":{"A":["c1"],"B":["c2"],"C":["c3"]}}
    assert relation_hop_label(q3, [("c1","a","b"),("c3","b","c"),("c2","c","d")]) == "multi-hop"
