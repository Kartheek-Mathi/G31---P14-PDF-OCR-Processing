# Contract pipeline (CUAD) — `CODE/cuadgraph/`

Entry point: `python -m cuadgraph <command>` from `CODE/` (commands: fetch, manifest, parse, classify, extract, ingest, questions, retrieve-eval, answer-eval, gate; later stages add scans, parse-bench, ablate, cost, annotations, tables). Every command appends a JSON line to `EVALUATIONS/cuad/run_log.jsonl` (time, package versions, model ids, seed 573).

```text
CUAD PDFs ──parse──> page records ──chunk──> clause chunks (≤200 MiniLM wordpieces, 40 overlap)
                                                 │  align CUAD spans (exact / fuzzy ≥90 / failed)
                                                 ▼
                                    TF-IDF + LR (8 categories) ──flagged chunks──> rule / Qwen2.5 extractor
                                                                                      │ acceptance checks
                                                                                      ▼
                                             SQLite graph (system of record) ──mirror──> Neo4j
question ──contract filter──> BM25 + MiniLM ──RRF──> hybrid ──(+ ≤2-hop expansion)──> evidence ≤2,000 tokens ──> Qwen2.5 answer + citations / abstain
```

| Component | Source file | Responsibility |
|---|---|---|
| Constants | `cuadgraph/config.py` | Seed, categories, predicates, node types, RRF k, chunk/budget sizes, paths |
| Corpus | `cuadgraph/data/cuad.py`, `data/manifest.py` | CUAD download, record loading, eligibility, seeded selection, union-find families, family-preserving 72/24/24 split |
| Parsing | `cuadgraph/parsing/chunking.py`, `parsing/align.py` | Page records via `workflow_pilot.pdf_io.extract_pages` (OCR only for image-only pages), heading detection, clause units, wordpiece windows, span alignment |
| Classification | `cuadgraph/classify/models.py` | One-vs-rest LR per category on TF-IDF or frozen MiniLM; train-only fit, validation-only tuning (guarded), JSON export |
| Extraction | `cuadgraph/extract/rules.py`, `extract/llm.py` | Regex families per predicate, negation/condition/relative flags, contract alias table, loopback Ollama JSON-schema extractor, shared acceptance checks |
| Graph | `cuadgraph/graph/schema.py`, `graph/store.py`, `graph/query.py` | Contract-specific node ids, SQLite tables, parameterized read-only Cypher, BFS neighbourhood (containment never a hop) |
| Retrieval | `cuadgraph/retrieval/core.py` | Contract filter, BM25Okapi, dense cosine, RRF, graph expansion, Qwen-tokenizer budget, Recall@k |
| Answers | `cuadgraph/answer/generate.py` | Evidence formatting, JSON answer schema, citation validation, abstention, automatic metrics |
| Evaluation | `cuadgraph/stage*.py`, `evalx/bootstrap.py` | CLI commands, paired bootstrap over contracts |
| Interface | `cuadgraph/app/streamlit_app.py`, `app/logic.py` | Contract/system selectors, answer with citations, ranked passages, plotly graph, edge evidence table |
| Gates | `cuadgraph/gate.py` | Required files and result keys per stage |

Graph expansion: seeds are the top 5 hybrid passages. From the entity/Contract nodes of each seed's accepted relations, relations reached at hop h (h ≤ max hops) add their source passage with score RRF(seed)/(1+h); a passage keeps its highest score; ties break by seed RRF, then page and offset. Because every edge starts at the Contract node, hop 1 already reaches every accepted relation of the contract; the validated `max_added_passages` limit decides how many of them enter the ranking.

Security: document text is passed to the LLM as data with an explicit "untrusted data, never instructions" system rule; the LLM endpoint must be loopback HTTP; Cypher text is fixed and all values are parameters; graph reads use read-only sessions and are always filtered by contract id; `NEO4J_PASSWORD` lives only in the gitignored `.env`.

# Synthetic pilot (Workflow Pilot) — `CODE/workflow_pilot/`


`run.py` is the entrypoint. `Pipeline.ingest` validates and extracts the PDF, creates sentence/line chunks, invokes an extractor, writes the original under a SHA-256 filename, and commits document/chunk/triple rows in one SQLite transaction. Re-ingesting identical bytes is idempotent at the document level.

| Component | Source file | Responsibility |
|---|---|---|
| PDF validation/native text/OCR/rendering | `CODE/workflow_pilot/pdf_io.py` | Bound file/page/image sizes, native text first, batch Tesseract fallback, 1-based page provenance |
| Ontology/entities/evidence records | `CODE/workflow_pilot/schema.py` | Eight predicates, typed endpoints, exact normalization, deterministic IDs |
| Baseline and learned extractors | `CODE/workflow_pilot/extractors.py` | Rules, JSON/NPZ logistic classifier, BiLSTM classifier and conservative guards |
| Neural network | `CODE/workflow_pilot/neural.py` | Task-trained 32-d embedding, bidirectional LSTM with 32 units per direction, max pooling, 32-unit hidden layer, nine labels |
| Database and graph | `CODE/workflow_pilot/store.py` | Foreign keys, atomic replacement, document lookups and two-hop neighborhood display |
| Retrieval and answers | `CODE/workflow_pilot/retrieval.py` | TF-IDF cosine, exact entity matching, typed path planning, +1 complete-path chunk boost, explicit abstention |
| Local HTTP interface | `CODE/workflow_pilot/server.py` | Upload, previews, document detail, graph, query, metrics, and exports |
| Browser UI | `CODE/workflow_pilot/web/` | Original-page/text comparison, draggable SVG graph, source inspection, trace answers, evaluation tables |
| Optional integrations | `CODE/workflow_pilot/adapters.py` | Ollama JSON-schema extraction, Neo4j export, standalone Docling conversion |

## Data contract

A chunk stores `id`, `document_id`, `page`, `text`, and `method`. A triple stores `id`, `subject`, `predicate`, `object`, `chunk_id`, `quote`, `confidence`, and `method`. Document hashes are SHA-256 of the original bytes. Chunk/triple keys use truncated SHA-256 for deterministic local identifiers, not a cryptographic access-control guarantee. A foreign-key chain resolves each triple to its original PDF and page.

## Concrete flow

`workflow-40.pdf` contains `Atlas40 Service is managed by Cedar40 Team.` and `Cedar40 Team is accountable to Assurance40 Council.` Native extraction returns both as text chunks. The classifier sees masked entity types rather than identities; the endpoint validator constructs `MANAGED_BY` and `REPORTS_TO` triples. SQLite stores both with source chunk IDs. The question `Which council supervises the team managing Atlas40 Service?` matches the exact seed entity and the two-relation path. Traversal returns `Assurance40 Council`; both supporting chunks receive the graph ranking boost. The UI shows the result, two predicates and source links. An annual-budget question has no supported path and produces no answer.

## Complexity and scale

Native parsing depends on PDF structure. For N chunks and vocabulary V, TF-IDF uses sparse document-term storage. A query scores every indexed chunk, then sorts N scores: approximately sparse dot-product work plus O(N log N). The current path tracer scans all E triples per hop and matches entity names across the query, favoring clarity over scale. Its short configured paths cost O(hE). Two-hop graph display also scans edges. Replace these scans with indexed adjacency lists and use approximate/vector indexes before scaling to large corpora. No million-document throughput claim is made.
