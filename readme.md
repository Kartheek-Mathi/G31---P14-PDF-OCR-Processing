# PDF/OCR Processing for Workflow Digitalization

Jatin Kumar Reddimalla · Kartheek Mathi · Sai Sreekar Kallem

## Overview

An evidence-linked document understanding pipeline that converts commercial contract PDFs into a provenance-preserving knowledge graph and supports source-cited question answering.

Contract questions frequently require evidence from multiple clauses located on different pages, for example identifying the contracting parties together with the renewal notice period. Given a contract and a natural-language question, the system:

- retrieves the supporting passages;
- generates an answer with citations to document, page and chunk;
- presents the relevant entity–relation subgraph, where every edge is traceable to its source sentence.

When the retrieved evidence is insufficient, the system abstains. It distinguishes insufficient evidence from a confirmed absence of the provision.

The system is a research prototype and does not provide legal advice.

## System Architecture

| Stage | Method |
|---|---|
| Document parsing | Native text extraction with pypdf; Tesseract OCR for image-only pages |
| Chunking | Clause-aware segmentation, maximum 200 wordpieces with 40-wordpiece overlap; page identifiers retained |
| Clause classification | One-vs-rest logistic regression on TF-IDF (1,2)-gram features, compared with frozen all-MiniLM-L6-v2 embeddings |
| Relation extraction | Rule-based extractor and Qwen2.5-7B-Instruct (local inference via Ollama, temperature 0, JSON-schema output) |
| Graph construction | SQLite system of record with optional Neo4j mirror; contract-scoped node identifiers |
| Retrieval | BM25, dense retrieval (MiniLM), hybrid reciprocal rank fusion (k = 60), and hybrid retrieval with graph expansion |
| Answer generation | Citation-grounded answers from a 2,000-token evidence budget, with abstention |

**Relation schema:** `HAS_PARTY`, `GOVERNED_BY`, `EFFECTIVE_ON`, `REQUIRES_NOTICE`.

**Acceptance rules for extracted relations:**
- the relation must pass schema validation;
- its quoted sentence must appear verbatim in the parsed passage;
- its object must appear in that quotation.

Negations, conditions and relative dates remain attached to the evidence.

## Dataset

| Component | Description |
|---|---|
| Corpus | CUAD v1 (The Atticus Project, CC BY 4.0); 120 commercial contracts sampled from 510 with seed 573 |
| Split | 72 train / 24 validation / 24 test; near-duplicate contract families are confined to a single split |
| Categories | Parties, Agreement Date, Effective Date, Expiration Date, Renewal Term, Notice Period To Terminate Renewal, Governing Law, Termination For Convenience |
| Test questions | 60 questions derived from CUAD annotations: 24 single-clause, 24 multi-clause, 12 unanswerable |
| Controlled pilot | 48 generated workflow PDFs with known ground truth, used to validate each pipeline stage |

Test annotations are excluded from training, hyperparameter selection and graph construction. Source contract PDFs are downloaded by the pipeline and are not stored in the repository.

## Experimental Results

### Contract Pipeline (Test Split)

| Metric | Result |
|---|---|
| Span alignment coverage | 98.4% |
| Clause classification, macro-F1 | TF-IDF 0.648 · MiniLM 0.529 |
| Multi-clause Recall@10 | BM25 0.806 · Dense 0.785 · Hybrid 0.868 · Hybrid + Graph 0.868 |
| Abstention accuracy | Hybrid 63.3% · Hybrid + Graph 63.3% |

Graph expansion produced no measurable retrieval gain on the contract corpus. Its top-10 rankings were identical to hybrid retrieval for every test question, for two reasons:

- **Graph shape:** all extracted relations originate at the contract node, which yields a star-shaped graph without multi-hop entity chains.
- **Expansion scoring:** expanded passages are scored below the hybrid top-10 threshold.

### Controlled Pilot (48 Generated Documents)

| Metric | Result |
|---|---|
| Evidence Recall@5 | TF-IDF 74.1% · Graph + TF-IDF 100% |
| Relation macro-F1 on unseen phrasing | Rules 0.000 · TF-IDF + LR 0.833 · BiLSTM 0.708 |
| OCR on image-only pages (4 pages) | CER 3.8% · WER 3.7% |

On the controlled pilot, graph traversal recovers the full evidence for two-hop questions. The contract results show that this benefit depends on the graph containing multi-hop entity chains.

Result files: `EVALUATIONS/cuad/results/` and `EVALUATIONS/results/metrics.json`.

## Installation and Usage

**Requirements:** Python 3.11 or 3.12. The commands below are for Windows Command Prompt. On macOS or Linux, activate the environment with `source .venv/bin/activate`.

```bat
python -m venv .venv
.venv\Scripts\activate.bat
pip install -r requirements-lock.txt
python -m pytest -q
```

The test suite runs offline. The expected result is `97 passed, 1 skipped`; the skipped test requires a live Neo4j instance.

### Controlled Pilot Application

```bat
python CODE\run.py seed
python CODE\run.py serve
```

Available at http://127.0.0.1:8000.

### Contract Pipeline and Interface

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

Available at http://localhost:8501.

### Optional Components

| Component | Purpose |
|---|---|
| Ollama with `qwen2.5:7b-instruct` | LLM relation extraction (`python -m cuadgraph extract --extractor llm`) and answer generation |
| Docker | Neo4j mirror (`python -m cuadgraph ingest`, with `NEO4J_PASSWORD` set in `.env`) |
| Tesseract OCR | Text recognition for image-only pages |

To regenerate the evaluation results, run `questions`, `retrieve-eval` and `answer-eval` from `CODE/`. Detailed operating instructions are in [DOCS/demo_runbook.md](DOCS/demo_runbook.md).

## Repository Structure

```text
CODE/cuadgraph/        Contract pipeline and Streamlit interface
CODE/workflow_pilot/   Controlled pilot application, extractors and graph view
CODE/tests/            Offline test suite
CODE/tools/            Presentation builder, validation and pilot scripts
DATA/                  CUAD manifest and questions; pilot documents and annotations
EVALUATIONS/           Results, figures and screenshots
DOCS/                  Architecture, runbook, design notes and references
SUBMISSION/            Project presentation
```

## Evaluation Methodology

- **Reference evidence:** reference passages are derived by aligning CUAD answer spans to chunks.
- **Additional correct passages:** relevant passages that retrievers return outside the references are pooled into a blinded adjudication sheet. Accepted passages are counted as valid evidence when the evaluation is rerun ([DOCS/evidence_evaluation.md](DOCS/evidence_evaluation.md)).
- **Provenance verification:** extracted relations are rejected when the quoted sentence is absent from the parsed passage.
- **Hop analysis:** each question is labelled 1-hop or multi-hop according to the graph distance between its evidence passages, so the effect of graph traversal can be assessed separately from multi-clause retrieval.
- **Statistical testing:** the hybrid vs hybrid + graph comparison uses a paired 95% bootstrap confidence interval, resampled over contracts (10,000 resamples).

## Contributors

| Contributor | Responsibilities |
|---|---|
| Jatin Kumar Reddimalla | Corpus construction and data splits, PDF/OCR parsing, common data schema, TF-IDF classification |
| Kartheek Mathi | Graph schema, relation extraction, entity normalization, Neo4j integration |
| Sai Sreekar Kallem | Retrieval and graph expansion, user interface, answer evaluation |
