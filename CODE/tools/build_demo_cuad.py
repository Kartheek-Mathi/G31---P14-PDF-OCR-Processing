import json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "CODE"))
from pptx import Presentation
from pptx.util import Inches, Pt
from pptx.dml.color import RGBColor

RES = ROOT / "EVALUATIONS" / "cuad" / "results"
FIG = ROOT / "EVALUATIONS" / "cuad" / "figures"
SHOT = ROOT / "EVALUATIONS" / "cuad" / "screenshots" / "streamlit_demo.png"
OUT = ROOT / "SUBMISSION" / "group31-project14-fa26-group-demo-presentation.pptx"
NAVY = RGBColor(0x1F, 0x3A, 0x5F)


def load(name):
    p = RES / name
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def get(d, *path, fmt="{:.3f}", default="not run"):
    for k in path:
        if not isinstance(d, dict) or k not in d or d[k] is None:
            return default
        d = d[k]
    return fmt.format(d) if fmt and isinstance(d, (int, float)) and not isinstance(d, bool) else str(d)


def pct(x):
    return "not run" if x is None else f"{100 * x:.1f}%"


def slide(prs, title, bullets=(), notes=""):
    s = prs.slides.add_slide(prs.slide_layouts[5])
    s.shapes.title.text = title
    s.shapes.title.text_frame.paragraphs[0].font.size = Pt(30)
    s.shapes.title.text_frame.paragraphs[0].font.color.rgb = NAVY
    if bullets:
        tb = s.shapes.add_textbox(Inches(0.5), Inches(1.4), Inches(12.3), Inches(5.6)).text_frame
        tb.word_wrap = True
        for i, b in enumerate(bullets):
            p = tb.paragraphs[0] if i == 0 else tb.add_paragraph()
            lvl = 1 if b.startswith("  ") else 0
            p.text = ("• " if lvl == 0 else "– ") + b.strip()
            p.level = lvl
            p.font.size = Pt(18 if lvl == 0 else 15)
            p.space_after = Pt(6)
    if notes:
        s.notes_slide.notes_text_frame.text = notes
    return s


def table(s, rows, left, top, width, height, size=13):
    t = s.shapes.add_table(len(rows), len(rows[0]), Inches(left), Inches(top), Inches(width), Inches(height)).table
    for i, r in enumerate(rows):
        for j, v in enumerate(r):
            c = t.cell(i, j); c.text = str(v)
            for p in c.text_frame.paragraphs:
                p.font.size = Pt(size); p.font.bold = i == 0
    return t


def retrieval_figure(ret):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    FIG.mkdir(parents=True, exist_ok=True)
    systems = ["bm25", "dense", "hybrid", "hybrid_graph"]
    fig, ax = plt.subplots(figsize=(7, 3.6), dpi=150)
    w = 0.38
    for k, (sub, col) in enumerate((("single", "#8da0cb"), ("multi", "#fc8d62"))):
        vals = [ret["systems"][s][sub]["recall@10"] or 0 for s in systems]
        ax.bar([i + (k - 0.5) * w for i in range(4)], vals, w, label=f"{sub}-clause", color=col)
        for i, v in enumerate(vals):
            ax.text(i + (k - 0.5) * w, v + 0.01, f"{v:.2f}", ha="center", fontsize=8)
    ax.set_xticks(range(4)); ax.set_xticklabels(systems); ax.set_ylim(0, 1.1); ax.set_ylabel("Recall@10 (test)")
    ax.legend(frameon=False, fontsize=8); ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    p = FIG / "retrieval_recall10.png"
    fig.savefig(p, metadata={"Software": "matplotlib"}); plt.close(fig)
    return p


def main():
    meta = json.loads((ROOT / "project_metadata.json").read_text(encoding="utf-8"))
    split, cls, aln = load("split_report.json"), load("classification.json"), load("alignment.json")
    ext, frz, neo = load("extraction_stats.json"), load("llm_freeze.json"), load("neo4j.json")
    ret, cfg, ans = load("retrieval.json"), load("graph_expansion_config.json"), load("answers.json")
    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
    prs.core_properties.author = "Group 31"
    prs.core_properties.last_modified_by = "Group 31"
    prs.core_properties.title = "Group 31 Project 14 demo"
    prs.core_properties.comments = ""

    s = slide(prs, "PDF/OCR Processing for Workflow Digitalization",
              ["Source-linked question answering over commercial contracts (CUAD v1)",
               "Group 31 · Project 14 · CSE 573 Semantic Web Mining, Fall 2026",
               "Jatin Kumar Reddimalla · Kartheek Mathi · Sai Sreekar Kallem",
               f"Demo: {meta.get('demo_date') or 'date pending'}"],
              "Introduce the team and the goal: answer contract questions with cited source passages and a graph view.")
    slide(prs, "Problem and research questions",
          ["Given an English commercial contract and a question: return an answer, supporting passages (doc/page) and "
           "a graph neighbourhood; distinguish 'insufficient evidence' from confirmed absence",
           "RQ1: how do parsing choices and scan degradation affect extraction?",
           "RQ2: does graph expansion improve multi-clause evidence retrieval over lexical, dense and hybrid retrieval?",
           "RQ3: accuracy / latency / resource trade-offs",
           "Headline comparison for this demo: hybrid vs hybrid + graph expansion (Recall@10, multi-clause, paired bootstrap)",
           "Not legal advice; prototype only"])
    s = slide(prs, "Pipeline")
    steps = ["PDF parse\n(native text;\nTesseract for\nimage-only pages)", "Clause-aware\nchunks ≤200 WP\n(40 overlap)",
             "TF-IDF + LR\nclassifier\n(8 categories)", "Rule / Qwen2.5\nextraction →\nSQLite + Neo4j",
             "BM25 · MiniLM ·\nRRF hybrid ·\n+ graph expansion", "Answer with\ncitations or\nabstain"]
    for i, t in enumerate(steps):
        b = s.shapes.add_shape(1, Inches(0.4 + i * 2.13), Inches(2.6), Inches(1.95), Inches(1.9))
        b.text_frame.text = t
        for p in b.text_frame.paragraphs:
            p.font.size = Pt(13)
    tb = s.shapes.add_textbox(Inches(0.5), Inches(5.0), Inches(12.3), Inches(1.8)).text_frame
    tb.word_wrap = True
    tb.text = ("All systems share the same parser output, chunks, questions, answer model and a 2,000-token evidence budget; "
               "retrieval is restricted to the contract named in the question. Graph expansion follows ≤2 extracted-relation "
               "hops from the top-5 hybrid seeds; score = seed RRF / (1 + hops).")
    tb.paragraphs[0].font.size = Pt(15)
    s = slide(prs, "Data and splits (CUAD v1, CC BY 4.0)")
    rows = [["", "train", "validation", "test"]]
    if split:
        rows.append(["contracts"] + [str(split["split_counts"].get(k, 0)) for k in ("train", "validation", "test")])
        for c in ("Parties", "Governing Law", "Effective Date", "Notice Period To Terminate Renewal",
                  "Termination For Convenience"):
            rows.append([c] + [str(split["per_split_category"][k][c]["positive_contracts"]) for k in ("train", "validation", "test")])
    table(s, rows, 0.5, 1.4, 7.5, 3.6)
    tb = s.shapes.add_textbox(Inches(8.4), Inches(1.4), Inches(4.5), Inches(5)).text_frame
    tb.word_wrap = True
    tb.text = (f"{get(split, 'n_cuad', fmt='{}')} CUAD contracts → {get(split, 'n_eligible', fmt='{}')} eligible "
               f"(≤50 pages, native text, ≥4 of 8 categories) → {get(split, 'n_selected', fmt='{}')} sampled with seed 573.\n\n"
               f"Near-duplicate families: {get(split, 'n_families', fmt='{}')}; whole families stay in one split.\n\n"
               "Questions are generated from CUAD annotations (test: 24 single, 24 multi-clause, 12 unanswerable); "
               "human review pending.")
    for p in tb.paragraphs:
        p.font.size = Pt(15)
    s = slide(prs, "Parsing, alignment and clause classification")
    rows = [["model", "val macro-F1", "test macro-F1", "test micro-F1"]]
    for m, lab in (("tfidf", "TF-IDF (1,2)-gram + LR"), ("minilm", "frozen MiniLM + LR")):
        rows.append([lab, get(cls, m, "validation", "macro_f1"), get(cls, m, "test", "macro_f1"), get(cls, m, "test", "micro_f1")])
    table(s, rows, 0.5, 1.4, 8, 1.6)
    tb = s.shapes.add_textbox(Inches(0.5), Inches(3.4), Inches(12.3), Inches(3.5)).text_frame
    tb.word_wrap = True
    cov = cls.get("alignment_coverage", {}) if cls else {}
    tb.text = (f"Span alignment coverage (CUAD answer text → parsed chunks): {pct(cov.get('all'))} overall; failures count as "
               "end-to-end misses.\nC ∈ {0.1, 1, 10} and per-label thresholds chosen on validation only; test evaluated once.\n"
               f"Low-support categories (fewer than 3 validation positives): {', '.join(cls['flagged_low_support']['tfidf']) or 'none' if cls else 'not run'}.\n"
               "RQ1 scan benchmark (300/150 dpi, blur+skew; Tesseract/Docling/SmolDocling): pending, scheduled after the demo.")
    for p in tb.paragraphs:
        p.font.size = Pt(15)
    s = slide(prs, "Extraction and evidence graph")
    rows = [["extractor", "flagged passages", "candidates", "accepted", "HAS_PARTY", "GOVERNED_BY", "EFFECTIVE_ON", "REQUIRES_NOTICE"]]
    for e in ("rules", "llm"):
        d = (ext or {}).get(e, {})
        rows.append([e, get(d, "flagged_chunks", fmt="{}"), get(d, "candidates", fmt="{}"), get(d, "accepted", fmt="{}")] +
                    [get(d, "accepted_by_predicate", p, fmt="{}") for p in ("HAS_PARTY", "GOVERNED_BY", "EFFECTIVE_ON", "REQUIRES_NOTICE")])
    table(s, rows, 0.4, 1.4, 12.5, 1.4, size=12)
    tb = s.shapes.add_textbox(Inches(0.5), Inches(3.2), Inches(12.3), Inches(3.6)).text_frame
    tb.word_wrap = True
    tb.text = (f"LLM: {get(frz, 'model_tag')} ({get(frz, 'quantization')}), temperature 0, seed 573, loopback Ollama only; "
               "few-shot examples from training contracts only.\n"
               "Accepted = schema-valid, subject is the contract, quote found in the passage, object found in the quote. "
               "Quotation match is not proof: semantic support awaits human annotation.\n"
               f"Neo4j mirror: {get(neo, 'status')}. Contract-specific node ids, so two parties called 'Company' never merge; "
               "fuzzy name matches are review candidates only.")
    for p in tb.paragraphs:
        p.font.size = Pt(15)
    s = slide(prs, "Retrieval: hybrid vs hybrid + graph expansion (test)")
    if ret:
        rows = [["system", "R@5 all", "R@10 all", "R@10 single", "R@10 multi", "complete@10 multi", "median s"]]
        for sy in ("bm25", "dense", "hybrid", "hybrid_graph"):
            d = ret["systems"][sy]
            rows.append([sy, get(d, "overall", "recall@5"), get(d, "overall", "recall@10"), get(d, "single", "recall@10"),
                         get(d, "multi", "recall@10"), get(d, "multi", "complete@10"), get(d, "latency_seconds", "median", fmt="{:.3f}")])
        table(s, rows, 0.4, 1.3, 7.6, 2.6, size=12)
        s.shapes.add_picture(str(retrieval_figure(ret)), Inches(8.2), Inches(1.3), width=Inches(4.9))
        b = ret["bootstrap_hybrid_graph_minus_hybrid"]["multi_recall@10"]
        t = ret["target_plus5pp_multi_recall@10"]
        tb = s.shapes.add_textbox(Inches(0.5), Inches(4.3), Inches(12.3), Inches(2.8)).text_frame
        tb.word_wrap = True
        diff = "not run" if b["diff"] is None else f"{100 * b['diff']:+.1f} pp"
        ci = "n/a" if b["ci95"][0] is None else f"[{100 * b['ci95'][0]:+.1f}, {100 * b['ci95'][1]:+.1f}] pp"
        tb.text = (f"Multi-clause Recall@10, hybrid+graph − hybrid: {diff}, 95% paired bootstrap CI over contracts {ci} "
                   f"(n = {b['n_questions']} questions, {b['n_contracts']} contracts, 10,000 resamples).\n"
                   f"Proposal target +5 pp: {'met' if t['met'] else 'not met'}.\n"
                   + ("" if b["diff"] else "Why: an expanded passage scores seed RRF / (1 + hops), about half of a seed's score, "
                      "which never beats a top-10 hybrid passage; already-ranked passages keep their own higher RRF "
                      "(details in DOCS/cuad_deviations.md).\n") +
                   f"Graph: {ret['graph']} extractor; expansion limits frozen on validation (max hops "
                   f"{ret['expansion_config']['max_hops']}, max added {ret['expansion_config']['max_added_passages']}).\n"
                   "Fair-reference update for final rerun: pooled non-reference top-10 passages are blinded and human-adjudicated; accepted passages become valid evidence aliases. 1-hop vs multi-hop split: added to the evaluation code, reported after the rerun.")
        for p in tb.paragraphs:
            p.font.size = Pt(15)
    else:
        slide_text = s.shapes.add_textbox(Inches(0.5), Inches(1.5), Inches(12), Inches(1)).text_frame
        slide_text.text = "Retrieval evaluation: not run"
    s = slide(prs, "Interface and answers")
    if SHOT.exists():
        s.shapes.add_picture(str(SHOT), Inches(0.4), Inches(1.3), height=Inches(5.9))
    tb = s.shapes.add_textbox(Inches(8.3), Inches(1.3), Inches(4.8), Inches(5.9)).text_frame
    tb.word_wrap = True
    if ans and ans.get("status") == "ok":
        lines = ["Streamlit: contract + system selector, answer with citations, ranked passages, graph neighbourhood; "
                 "selecting an edge shows its quote, page and extractor.", "Test answers (automatic metrics):"]
        for sy in ("hybrid", "hybrid_graph"):
            d = ans["systems"][sy]
            lines.append(f"{sy}: abstention acc. {pct(d['abstention_accuracy'])}, citation precision (proxy vs gold) "
                         f"{pct(d['citation_precision_proxy_vs_gold_evidence'])}, coverage {pct(d['citation_coverage'])}")
        lines.append("Human correctness ratings: pending (blinded sheet exported).")
    else:
        lines = ["Streamlit interface (see live demo).", f"Answer evaluation: {get(ans, 'status')} {get(ans, 'reason', default='')}"]
    tb.text = "\n".join(lines)
    for p in tb.paragraphs:
        p.font.size = Pt(13)
    slide(prs, "Project plan: tasks, deadlines and division of work",
          ["Completed: CUAD corpus manifest + family-preserving 72/24/24 split; parser/chunker; TF-IDF and MiniLM classifiers; rule/Qwen triplets; evidence graph; BM25/dense/hybrid/graph retrieval; Streamlit UI",
           "Nov 29-Dec 1: adjudicate newly retrieved evidence passages; rerun Recall@5/@10 with accepted passage aliases; report 1-hop vs multi-hop analysis; finish scan/OCR benchmark and ablations",
           "Dec 2: submit DEMO PDF and demonstrate source-linked Q&A + graph evidence",
           "Dec 3-8: complete human ratings, runtime/cost/error analysis, reproducibility checks and final report",
           "Dec 9: final report submission",
           "Jatin: corpus/splits, PDF/OCR, common schema, TF-IDF + parsing benchmark · Kartheek: triplets, entity normalization, graph/Neo4j, extraction comparison · Sreekar: retrieval, graph expansion, UI and answer evaluation"])
    slide(prs, "Repository and third-party components",
          [f"Repository: {meta.get('repository_url') or 'URL pending'}",
           "Data: CUAD v1 (The Atticus Project, CC BY 4.0)",
           "Models: Qwen2.5-7B-Instruct (via Ollama), all-MiniLM-L6-v2 (sentence-transformers)",
           "Libraries/services: rank-bm25, scikit-learn, Neo4j, Streamlit, plotly, networkx, rapidfuzz, pypdf, pypdfium2, "
           "Tesseract OCR; Docling and SmolDocling for the scan benchmark",
           "Contribution records: project_metadata.json"])
    OUT.parent.mkdir(parents=True, exist_ok=True)
    prs.save(OUT)
    print(f"wrote {OUT.relative_to(ROOT)} ({len(prs.slides)} slides)")


if __name__ == "__main__":
    main()
