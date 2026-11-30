# Work plan and contribution record

## Status

Completed: CUAD corpus manifest and family-preserving 72/24/24 split; PDF parsing and clause-aware chunking; TF-IDF and frozen-MiniLM clause classifiers; rule and Qwen2.5 triplet extraction; evidence-linked graph (SQLite, optional Neo4j mirror); BM25, dense, hybrid and graph-expansion retrieval; cited answers with abstention; Streamlit interface. The synthetic workflow pilot (48 PDFs) is kept and reported separately.

## Remaining tasks

| Task | Deadline | Owner |
|---|---|---|
| Adjudicate newly retrieved evidence passages; rerun Recall@5/@10 with accepted aliases | Dec 1, 2026 | Sai Sreekar Kallem |
| Report 1-hop vs multi-hop retrieval results | Dec 1, 2026 | Sai Sreekar Kallem |
| Scan/OCR benchmark (300/150 dpi, blur and skew; Tesseract, Docling, SmolDocling) | Dec 1, 2026 | Jatin Kumar Reddimalla |
| Extraction ablations and semantic-support annotation of relations | Dec 1, 2026 | Kartheek Mathi |
| DEMO submission and live demonstration | Dec 2, 2026 | All members |
| Human answer ratings, runtime/cost and error analysis, reproducibility checks | Dec 8, 2026 | All members |
| Final report submission | Dec 9, 2026 | All members |

## Division of work

| Member | Primary ownership |
|---|---|
| Jatin Kumar Reddimalla | Corpus and split manifests, PDF/OCR adapters, common data schema, TF-IDF classifier and parsing benchmark |
| Kartheek Mathi | Graph schema, rule/LLM triplets, entity normalization, Neo4j ingestion, extraction comparison, frozen-embedding classifier |
| Sai Sreekar Kallem | BM25/dense/hybrid retrieval, graph expansion, source-linked interface, retrieval and answer evaluation |

Cross-review rotation: Jatin reviews Kartheek, Kartheek reviews Sai Sreekar, Sai Sreekar reviews Jatin. Each member records completed work and evidence (files, commits, result logs) in `project_metadata.json`.
