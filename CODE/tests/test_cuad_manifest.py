from cuadgraph.data import manifest as m
from cuadgraph import config

CATS = list(config.CATEGORIES)


def test_family_union_by_prefix_and_similarity():
    titles = ["ACME_2001-EX-10-A", "Acme_2003-EX-10-B", "BETA_x", "GAMMA_y"]
    texts = {"ACME_2001-EX-10-A": "alpha", "Acme_2003-EX-10-B": "zeta", "BETA_x": "the same long text " * 50,
             "GAMMA_y": "the same long text " * 50}
    fam = m.families(titles, texts)
    assert fam["ACME_2001-EX-10-A"] == fam["Acme_2003-EX-10-B"]
    assert fam["BETA_x"] == fam["GAMMA_y"]
    assert fam["ACME_2001-EX-10-A"] != fam["BETA_x"]


def test_splits_keep_families_whole_and_deterministic():
    titles = [f"C{i:03d}_doc" for i in range(40)]
    fam = {t: ("F0" if i < 4 else t) for i, t in enumerate(titles)}
    cats = {t: CATS for t in titles}
    sizes = {"train": 24, "validation": 8, "test": 8}
    s1, _ = m.make_splits(fam, cats, sizes)
    s2, _ = m.make_splits(fam, cats, sizes)
    assert s1 == s2
    assert len({s1[t] for t in titles[:4]}) == 1
    assert sorted(s1) == sorted(titles)


def test_eligibility_filter():
    ok = {"bytes": 1000, "pages": 10, "text_coverage": 1.0, "categories_present": CATS[:4]}
    assert m.eligible(ok, 0.9)
    assert not m.eligible({**ok, "pages": 51}, 0.9)
    assert not m.eligible({**ok, "bytes": 21 * 1024 * 1024}, 0.9)
    assert not m.eligible({**ok, "text_coverage": 0.8}, 0.9)
    assert not m.eligible({**ok, "categories_present": CATS[:3]}, 0.9)


def test_select_seeded():
    infos = {f"T{i}": {"categories_present": CATS[: 4 + i % 5]} for i in range(60)}
    a = m.select(infos, 30)
    assert a == m.select(infos, 30) and len(a) == 30
