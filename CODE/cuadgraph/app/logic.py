import json
from .. import config


def example_questions(contract: dict) -> list:
    from ..stage4 import PHRASE, make_question
    t = contract["title_for_questions"]
    present = [c for c in config.CATEGORIES if c in contract["categories_present"]]
    ex = [make_question(t, [c]) for c in present[:4]]
    if len(present) >= 2:
        ex.append(make_question(t, present[:2]))
    absent = contract.get("categories_absent") or []
    if absent:
        ex.append(make_question(t, [absent[0]]))
    return ex


def edge_rows(relations: list, chunk_ids=None) -> list:
    rows = []
    for r in relations:
        if chunk_ids is not None and r["chunk_id"] not in chunk_ids:
            continue
        rows.append({"predicate": r["predicate"], "object": r["object_text"], "page": r["page"],
                     "chunk_id": r["chunk_id"], "extractor": r["extractor"], "quote": r["quote"],
                     "negated": bool(r["negated"]), "condition": r["condition"] or "", "relative": bool(r["relative"])})
    return rows


def graph_figure(relations: list, highlight_chunks=()):
    import networkx as nx
    import plotly.graph_objects as go
    G = nx.Graph()
    for r in relations:
        s, o = r["subject"], r["object"]
        G.add_node(s, label="Contract", kind="Contract")
        G.add_node(o, label=r["object_text"], kind=config.PREDICATE_OBJECT_TYPE[r["predicate"]])
        G.add_edge(s, o, predicate=r["predicate"], hot=r["chunk_id"] in set(highlight_chunks))
    if not G.nodes:
        return None
    pos = nx.spring_layout(G, seed=config.SEED)
    colors = {"Contract": "#4c72b0", "Party": "#55a868", "Jurisdiction": "#c44e52", "Date": "#8172b2", "Duration": "#ccb974"}
    fig = go.Figure()
    for u, v, d in G.edges(data=True):
        fig.add_trace(go.Scatter(x=[pos[u][0], pos[v][0]], y=[pos[u][1], pos[v][1]], mode="lines",
                                 line={"width": 4 if d["hot"] else 1.5, "color": "#dd8452" if d["hot"] else "#999"},
                                 hoverinfo="text", text=d["predicate"], showlegend=False))
        fig.add_trace(go.Scatter(x=[(pos[u][0] + pos[v][0]) / 2], y=[(pos[u][1] + pos[v][1]) / 2], mode="text",
                                 text=[d["predicate"]], textfont={"size": 9}, showlegend=False, hoverinfo="skip"))
    for kind, col in colors.items():
        ns = [n for n, d in G.nodes(data=True) if d["kind"] == kind]
        if ns:
            fig.add_trace(go.Scatter(x=[pos[n][0] for n in ns], y=[pos[n][1] for n in ns], mode="markers+text",
                                     marker={"size": 18 if kind == "Contract" else 13, "color": col},
                                     text=[G.nodes[n]["label"][:30] for n in ns], textposition="top center", name=kind))
    fig.update_layout(height=420, margin={"l": 10, "r": 10, "t": 10, "b": 10}, xaxis={"visible": False},
                      yaxis={"visible": False}, legend={"orientation": "h"})
    return fig


def load_result(name):
    p = config.RESULTS / name
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None
