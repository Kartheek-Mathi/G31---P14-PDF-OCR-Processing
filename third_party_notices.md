# Reused components and original project work

## Project-specific code

Contract pipeline (`CODE/cuadgraph/`): CUAD manifest and family-preserving splits, page records and clause-aware chunking, span alignment, TF-IDF and frozen-embedding clause classifiers, rule and LLM relation extractors with acceptance checks, SQLite graph store and Neo4j mirror, BM25/dense/RRF retrieval with graph expansion, answer generation with citation checks, evaluation and bootstrap code, the Streamlit interface, tests, and deck builders.

Synthetic pilot (`CODE/workflow_pilot/`): workflow ontology, deterministic fixture generator, page/evidence data model, extraction wrappers, BiLSTM task model and training loop, retrieval planner and graph boost, FastAPI routes, browser interface, tests, evaluation scripts, and report/demo build scripts.

Individual team authorship and subsequent modifications are recorded in `project_metadata.json`.

## Data

- **CUAD v1** — The Atticus Project, licensed CC BY 4.0 (https://www.atticusprojectai.org/cuad). Hendrycks, Burns, Chen and Ball, "CUAD: An Expert-Annotated NLP Dataset for Legal Contract Review", NeurIPS Datasets and Benchmarks 2021. Contract PDFs/text are downloaded by `python -m cuadgraph fetch` and are not committed; the committed manifest, questions and results are derived from CUAD and keep this attribution.

## Models (downloaded at run time, not bundled)

- **Qwen2.5-7B-Instruct** (Alibaba Qwen team; Apache 2.0), served locally by **Ollama** (`qwen2.5:7b-instruct`, Q4_K_M). Its tokenizer files are used for the 2,000-token evidence budget.
- **all-MiniLM-L6-v2** (sentence-transformers; Apache 2.0) for dense retrieval, chunk wordpiece counting and the frozen-embedding classifier.
- **Docling / SmolDocling** (IBM; MIT / Apache 2.0) for the scan benchmark.

## Libraries and services

Imported, not copied: rank-bm25, sentence-transformers, transformers, huggingface_hub, rapidfuzz, Streamlit, plotly, networkx, psutil, pandas, Docling, Neo4j Python driver, PyTorch, scikit-learn, NumPy, pypdf, pypdfium2/PDFium, FastAPI, Starlette, Pydantic, Uvicorn, python-multipart, Pillow, ReportLab, pytest, httpx, Playwright, matplotlib and python-pptx. Services/tools: Neo4j 5.26 Community (Docker), Tesseract OCR, Chromium, TeX/IEEEtran and LibreOffice (when available). Their license notices remain in their installed distributions; redistribution must retain any required notices.

No third-party font files, model weights, CUAD documents or credentials are bundled. The small `.pt` checkpoint contains the synthetic pilot's task-trained weights; `torch.load(..., weights_only=True)` is used. Classifier models are stored as JSON/NPZ rather than pickle. The course lecture deck is not redistributed.
