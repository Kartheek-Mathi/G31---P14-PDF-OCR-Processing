# PDF/OCR Processing for Workflow Digitalization

CSE 573 Semantic Web Mining · Fall 2026 · Project 14 · Group 31

Jatin Kumar Reddimalla · Kartheek Mathi · Sai Sreekar Kallem

## What we built

Contracts are long, and the answer to a simple question ("who are the parties, and what is the notice period?") is often spread across several clauses on different pages. We wanted a tool that answers questions like that and shows its work: every answer points back to the exact passage and page it came from.

You pick a contract and ask a question. The system finds the relevant passages, answers with citations, and draws a small graph of the parties, dates, jurisdictions and notice periods it found, where every edge links back to the sentence it came from. If the contract doesn't contain enough evidence, it says so instead of guessing.

This is a class project, not a legal tool. Please don't use it for legal advice.

![Streamlit demo](EVALUATIONS/cuad/screenshots/streamlit_demo.png)

## How it works

1. **Read the PDF.** We take the text layer with pypdf. Pages without text (scans) go through Tesseract OCR.
2. **Split into chunks.** Clause-aware chunks of up to 200 wordpieces, keeping the page number.
3. **Classify clauses.** TF-IDF + logistic regression, compared with frozen MiniLM embeddings + logistic regression, over 8 CUAD categories.
4. **Extract relations.** A rule-based extractor and Qwen2.5-7B-Instruct (running locally through Ollama) produce four relation types: `HAS_PARTY`, `GOVERNED_BY`, `EFFECTIVE_ON`, `REQUIRES_NOTICE`. A relation is only kept if its quoted sentence really appears in the passage.
5. **Build the graph.** Relations are stored in SQLite (and optionally mirrored to Neo4j) with document, page and quote.
6. **Retrieve.** We compare BM25, dense (MiniLM), a hybrid of the two (reciprocal rank fusion), and the hybrid plus graph expansion.
7. **Answer.** The same local model answers from the retrieved passages with citations, or abstains.

## Data

- **CUAD v1** (The Atticus Project, CC BY 4.0): 120 commercial contracts sampled from the 510 in CUAD, split 72 train / 24 validation / 24 test. Near-duplicate contracts stay in the same split. Test labels are never used for training or tuning.
- **Eight categories:** Parties, Agreement Date, Effective Date, Expiration Date, Renewal Term, Notice Period To Terminate Renewal, Governing Law, Termination For Convenience.
- **Questions:** 60 test questions generated from CUAD annotations: 24 single-clause, 24 multi-clause and 12 unanswerable.
- **Workflow pilot:** before moving to contracts, we tested every stage on 48 small generated workflow PDFs where we knew the right answers. That pilot is kept in `CODE/workflow_pilot/` and its results are reported separately.

The CUAD PDFs themselves are not in the repo; the pipeline downloads them.

## What we found so far

Contract pipeline (test split):

| What we measured | Result |
|---|---|
| CUAD answer spans matched to our chunks | 98.4% |
| Clause classification, macro-F1 | TF-IDF 0.648 · MiniLM 0.529 |
| Multi-clause Recall@10 | BM25 0.806 · dense 0.785 · hybrid 0.868 · hybrid + graph 0.868 |
| Abstention accuracy (hybrid / hybrid + graph) | 63.3% / 63.3% |

The honest headline: **graph expansion did not improve retrieval yet.** Hybrid and hybrid + graph returned the same top 10 for every test question. Two reasons: every relation hangs off the contract node, so the graph is a star rather than a chain of linked facts, and passages added by expansion score too low to enter the top 10. Fixing this is our main task before the final report.

Workflow pilot (48 generated PDFs):

| What we measured | Result |
|---|---|
| Evidence Recall@5, keyword search vs graph + keyword search | 74.1% vs 100% |
| Relation F1 on reworded sentences: rules / TF-IDF / BiLSTM | 0.000 / 0.833 / 0.708 |
| Tesseract OCR on 4 scanned pages | 3.8% character error rate, 3.7% word error rate |

On the pilot, following graph links clearly helps with two-hop questions. The contract results above show that this doesn't carry over automatically, which is what we're working on.

All numbers come from files in `EVALUATIONS/cuad/results/` and `EVALUATIONS/results/metrics.json`.

## Running it

You need Python 3.11 or 3.12. These steps are for Windows Command Prompt; on macOS or Linux, activate with `source .venv/bin/activate`.

```bat
python -m venv .venv
.venv\Scripts\activate.bat
pip install -r requirements-lock.txt
python -m pytest -q
```

The tests run offline and should end with `97 passed, 1 skipped` (the skipped one needs Neo4j).

**Quick look at the workflow pilot** (no downloads):

```bat
python CODE\run.py seed
python CODE\run.py serve
```

Then open http://127.0.0.1:8000.

**The contract demo:**

```bat
cd CODE
python -m cuadgraph fetch
python -m cuadgraph manifest
python -m cuadgraph parse
python -m cuadgraph classify
python -m cuadgraph extract --extractor rules
cd ..
streamlit run CODE\cuadgraph\app\streamlit_app.py
```

Then open http://localhost:8501.

Optional extras:

- **Ollama** with `qwen2.5:7b-instruct` for LLM extraction (`python -m cuadgraph extract --extractor llm`) and written answers.
- **Docker** for the Neo4j mirror (`python -m cuadgraph ingest`, with `NEO4J_PASSWORD` set in `.env`).
- **Tesseract** for scanned pages.

Everything else works without them. To regenerate the results, run `questions`, `retrieve-eval` and `answer-eval` from `CODE/`. More detail is in [DOCS/demo_runbook.md](DOCS/demo_runbook.md).

## What's in the repo

```text
CODE/cuadgraph/        contract pipeline and Streamlit app
CODE/workflow_pilot/   workflow pilot (web app, extractors, graph view)
CODE/tests/            offline tests
CODE/tools/            deck builder, submission checks, pilot scripts
DATA/                  CUAD manifest and questions, pilot PDFs and labels
EVALUATIONS/           results, figures and screenshots
DOCS/                  architecture, runbook, deviations from the proposal, sources
SUBMISSION/            DEMO presentation
```

## Feedback we addressed

- **Fair Recall@k references.** Reference passages come from CUAD spans matched to chunks. Passages a retriever finds that aren't in the references go into a blind review sheet, and accepted ones count as correct on the next run. Details in [DOCS/evidence_evaluation.md](DOCS/evidence_evaluation.md).
- **Quote verification.** An extracted relation is rejected if its quoted sentence isn't in the parsed passage.
- **1-hop vs multi-hop questions.** The evaluation now labels each question by how many graph hops its evidence needs. These labels appear after the next `retrieve-eval` run.

## Still to do (before December 9)

- Rerun retrieval with reviewed evidence and report 1-hop vs multi-hop results
- Fix graph expansion so it can add passages that matter
- Scan/OCR benchmark on contracts (Tesseract vs Docling vs SmolDocling)
- Ablations, human answer ratings, runtime and cost

Where we differ from the proposal is written down in [DOCS/cuad_deviations.md](DOCS/cuad_deviations.md).

## Team

| Member | Main responsibility |
|---|---|
| Jatin Kumar Reddimalla | Data and splits, PDF/OCR parsing, TF-IDF classifier |
| Kartheek Mathi | Graph schema, triplet extraction, entity normalization, Neo4j |
| Sai Sreekar Kallem | Retrieval, graph expansion, interface, answer evaluation |

## Credits

CUAD v1 by The Atticus Project (CC BY 4.0). Models: Qwen2.5-7B-Instruct and all-MiniLM-L6-v2. Other libraries and tools are listed in [third_party_notices.md](third_party_notices.md), with references in [DOCS/sources.md](DOCS/sources.md).
