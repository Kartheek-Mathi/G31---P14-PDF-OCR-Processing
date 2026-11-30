import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import streamlit as st
from cuadgraph import config
from cuadgraph.app import logic

st.set_page_config(page_title="Contract evidence graph (CUAD)", layout="wide")


@st.cache_resource
def retriever():
    from cuadgraph.stage4 import Retriever, main_graph
    return Retriever(graph_name=main_graph())


@st.cache_resource
def llm():
    from cuadgraph.extract.llm import Ollama
    c = Ollama()
    return c if c.available() else None


def run(system, question):
    from cuadgraph.stage5 import answer_one
    ret = retriever()
    client = llm()
    if client is None:
        r = ret.rank(system, question)
        from cuadgraph.retrieval import core as RC
        ev = RC.fit_budget(r["ranking"], {i: ret.chunks[i]["text"] for i in r["ranking"]}) if not r["failure"] else []
        return {"answer": None, "abstained": None, "claims": [], "evidence": ev, "failure": r["failure"],
                "note": "Answer model unavailable: showing retrieved evidence only."}
    return answer_one(ret, client, system, question)


ret = retriever()
contracts = ret.man["contracts"]
st.sidebar.title("Contract evidence graph")
split = st.sidebar.selectbox("Split", ["test", "validation", "train"], index=0)
pool = [c for c in contracts if c["split"] == split]
contract = st.sidebar.selectbox("Contract", pool, format_func=lambda c: c["contract_id"][:80])
system = st.sidebar.selectbox("Retrieval system", ["hybrid_graph", "hybrid", "dense", "bm25"], index=0)
compare = st.sidebar.toggle("Side-by-side: hybrid vs hybrid+graph", value=False)
examples = logic.example_questions(contract)
ex = st.sidebar.selectbox("Example questions", ["(type your own)"] + examples)
question = st.sidebar.text_area("Question", value=examples[0] if ex == "(type your own)" else ex, height=120)
st.sidebar.caption(f"Graph: {ret.graph_name} extractor · evidence budget {config.BUDGET_TOKENS} tokens · not legal advice")
st.sidebar.caption("Data: CUAD v1, The Atticus Project, CC BY 4.0")

if not question.strip().startswith('Contract "'):
    st.warning('Questions must name the contract as Contract "<title>": … (contract filter).')

st.header("Question")
st.write(question)


def show(system_name, res, key):
    st.subheader(f"System: {system_name}")
    if res.get("failure"):
        st.error(f"Contract filter failure: {res['failure']}")
        return
    if res.get("note"):
        st.info(res["note"])
    elif res["abstained"]:
        st.warning("Abstained: insufficient retrieved evidence (this is not a confirmation that the provision is absent).")
    else:
        st.success(res["answer"])
        for c in res["claims"]:
            st.markdown(f"- {c['text']} — cites: " + (", ".join(f"`{x}`" for x in c["citations"]) or "_none_"))
    st.markdown("**Evidence passages (rank order, within budget)**")
    for n, cid in enumerate(res["evidence"], 1):
        ch = ret.chunks[cid]
        with st.expander(f"{n}. p.{ch['page']} · {cid} · {ch['heading'][:60]}"):
            st.write(ch["text"])


systems = ["hybrid", "hybrid_graph"] if compare else [system]
cols = st.columns(len(systems))
results = {}
for col, s in zip(cols, systems):
    with col:
        with st.spinner(f"Running {s}…"):
            results[s] = run(s, question)
        show(s, results[s], s)

st.header("Graph neighbourhood")
from cuadgraph.graph import store
rels = store.relations(ret.con, ret.graph_name, contract["contract_id"])
ev_ids = set().union(*[set(r.get("evidence", [])) for r in results.values()])
fig = logic.graph_figure(rels, ev_ids)
if fig is None:
    st.info("No accepted relations were extracted for this contract.")
else:
    st.plotly_chart(fig, use_container_width=True)
    rows = logic.edge_rows(rels)
    st.markdown("**Edges** — select a row to see its evidence")
    import pandas as pd
    df = pd.DataFrame(rows)
    sel = st.dataframe(df[["predicate", "object", "page", "extractor", "chunk_id"]], on_select="rerun",
                       selection_mode="single-row", use_container_width=True, hide_index=True)
    picked = sel.selection.rows if sel and hasattr(sel, "selection") else []
    if picked:
        r = rows[picked[0]]
        st.markdown(f"**{r['predicate']} → {r['object']}** (page {r['page']}, extractor `{r['extractor']}`, chunk `{r['chunk_id']}`)")
        st.code(r["quote"], language=None)
        flags = [f for f, v in (("negated", r["negated"]), ("relative date", r["relative"])) if v]
        if flags or r["condition"]:
            st.caption("Qualifiers: " + ", ".join(flags) + (f" · condition: {r['condition']}" if r["condition"] else ""))
        st.caption("Quotation match is not proof of semantic support (human review pending).")
