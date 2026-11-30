import pytest
from cuadgraph.retrieval import core as RC
from cuadgraph.evalx.bootstrap import paired_bootstrap
from cuadgraph.graph import store, query as Q
from cuadgraph import stage4


def test_rrf_hand_computed_missing_contributes_zero():
    s = RC.rrf([["a", "b", "c"], ["b", "d"]])
    assert s["a"] == pytest.approx(1 / 61)
    assert s["b"] == pytest.approx(1 / 62 + 1 / 61)
    assert s["c"] == pytest.approx(1 / 63)
    assert s["d"] == pytest.approx(1 / 62)


class FakeGraph:
    backend = "fake"

    def __init__(self, edges):
        self.e = edges

    def edges(self, cid):
        assert cid
        return self.e


def test_expansion_scoring_and_dedupe_max():
    edges = [(1, "K::Contract::K", "K::Party::p", "s1"), (2, "K::Contract::K", "K::Jurisdiction::j", "x"),
             (3, "K::Party::p", "K::Date::d", "y")]
    scores = {"s1": 0.03, "s2": 0.02, "x": 0.001}
    pos = {"s1": (1, 0), "s2": (1, 10), "x": (2, 0), "y": (3, 0)}
    nodes = {"s1": {"K::Contract::K", "K::Party::p"}}
    ranking, info = RC.expand(scores, pos, FakeGraph(edges), "K", lambda c: nodes.get(c, set()), 1, 10, n_seeds=2)
    final = {c: i for i, c in enumerate(ranking)}
    assert set(info["added"]) == {"x", "y"}
    r1, i1 = RC.expand(scores, pos, FakeGraph(edges), "K", lambda c: nodes.get(c, set()), 1, 1, n_seeds=2)
    assert i1["added"] == ["x"] and r1.index("x") < r1.index("y") if "y" in r1 else i1["added"] == ["x"]
    assert ranking == ["s1", "s2", "x", "y"]


def test_hop_limits_and_containment_not_a_hop():
    edges = [(1, "C", "A", "c1"), (2, "A", "B", "c2"), (3, "B", "D", "c3")]
    g = FakeGraph(edges)
    assert [(c, h) for _, c, h in Q.neighbors(g, "K", {"C"}, 1)] == [("c1", 1)]
    assert [(c, h) for _, c, h in Q.neighbors(g, "K", {"C"}, 2)] == [("c1", 1), ("c2", 2)]
    assert Q.neighbors(FakeGraph([]), "K", {"C"}, 2) == []


def test_contract_filter():
    titles = ["ACME_2001-EX-10-SUPPLY AGREEMENT", "BETA_2002-EX-10-LICENSE"]
    assert RC.resolve_contract('Contract "acme_2001-ex-10-supply  agreement": who?', titles)[0] == titles[0]
    assert RC.resolve_contract("Who are the parties?", titles) == (None, "no contract reference")
    assert RC.resolve_contract('Contract "GAMMA": who?', titles)[1] == "0 matching contracts"
    assert RC.resolve_contract('Contract "X": who?', ["X", "x"])[1] == "2 matching contracts"
    assert RC.query_text('Contract "X": what is the governing law?') == "what is the governing law?"


def test_budget_respects_limit():
    text = {"a": "w " * 900, "b": "w " * 900, "c": "w " * 100, "d": "w " * 150}
    count = lambda t: len(t.split())
    assert RC.fit_budget(["a", "b", "c", "d"], text, 2000, count) == ["a", "b", "c"]
    assert RC.fit_budget(["a", "b", "c", "d"], text, 1000, count) == ["a"]


def test_recall_units():
    gold = {"Parties": {"p1", "p2"}, "Governing Law": {"g1"}}
    assert RC.recall_at(["x", "p2", "y"], gold, 2) == (0.5, False)
    assert RC.recall_at(["g1", "p1"], gold, 2) == (1.0, True)


def test_bootstrap_reproducible():
    rows = [{"contract_id": f"K{i % 5}", "hybrid": (i % 3) / 2, "hybrid_graph": (i % 4) / 3} for i in range(30)]
    a = paired_bootstrap(rows, "hybrid", "hybrid_graph", n=2000)
    b = paired_bootstrap(rows, "hybrid", "hybrid_graph", n=2000)
    assert a == b and a["ci95"][0] <= a["diff"] <= a["ci95"][1] and a["n_contracts"] == 5


def test_questions_use_split_only_and_no_test_in_tuning():
    man = {"contracts": [{"contract_id": f"K{i}", "split": "validation" if i < 6 else "test", "title_for_questions": f"K{i}",
                          "categories_absent": ["Renewal Term"]} for i in range(12)]}
    gold = {f"K{i}": {c: ({f"c{i}{j}"} if c != "Renewal Term" else set()) for j, c in enumerate(stage4.PHRASE)}
            for i in range(12)}
    from collections import defaultdict
    gold = {k: defaultdict(set, v) for k, v in gold.items()}
    qs = stage4.generate_questions(man, defaultdict(lambda: defaultdict(set), gold), "validation")
    assert qs and all(q["split"] == "validation" and int(q["contract_id"][1:]) < 6 for q in qs)
    assert all(q["provenance"].startswith("CUAD-derived") for q in qs)
    from collections import Counter
    assert max(Counter(q["contract_id"] for q in qs).values()) <= 3
