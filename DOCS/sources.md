# Source provenance

## Course-provided sources

*CSE 573 Semantic Web Mining: Group Projects*, Fall 2026, course lecture deck. P14 describes PDF/OCR-to-graph workflows, relationship-aware retrieval, subject-predicate-object extraction, entity/link mapping and interactive graph views. The proposal guidance also requests classical baselines alongside AI/deep-learning methods. The software-use slide asks teams to identify their own work and reused components. The private course deck is not redistributed.

The course **Group Project DEMO** and **Final Project Report** announcements specify the slide topics and weights, the GitHub layout with the repository link on the last slide, the 5–10-page report limit and required sections, and the December 2 and December 9, 2026 deadlines.

## Contract pipeline sources

- CUAD v1: Hendrycks, Burns, Chen and Ball, *CUAD: An Expert-Annotated NLP Dataset for Legal Contract Review*, NeurIPS Datasets and Benchmarks 2021, https://arxiv.org/abs/2103.06268 ; data from The Atticus Project, https://www.atticusprojectai.org/cuad , licensed CC BY 4.0 (downloaded from the Hugging Face dataset `theatticusproject/cuad`). Committed manifests, questions and results are CUAD-derived and carry this attribution.
- Cormack, Clarke and Büttcher, *Reciprocal Rank Fusion outperforms Condorcet and individual Rank Learning Methods*, SIGIR 2009 (RRF, k = 60).
- Robertson and Zaragoza, *The Probabilistic Relevance Framework: BM25 and Beyond*, 2009; implementation `rank-bm25` (BM25Okapi).
- Wang et al., *MiniLM*, NeurIPS 2020; model card https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2 .
- Qwen Team, *Qwen2.5 Technical Report*, arXiv:2412.15115, 2024; served with Ollama, https://ollama.com/library/qwen2.5 .
- Efron and Tibshirani, *An Introduction to the Bootstrap*, 1993 (paired percentile bootstrap over contracts).
- Group 31 project proposal, *PDF/OCR Processing for Workflow Digitalization* (course submission; Tables I–II for scope and ownership).

## Public primary technical sources checked during preparation

- Auer et al., *Docling Technical Report*, arXiv:2408.09869, 2024: https://arxiv.org/abs/2408.09869
- Reimers and Gurevych, *Sentence-BERT*, EMNLP 2019: https://arxiv.org/abs/1908.10084
- Edge et al., *From Local to Global: A Graph RAG Approach to Query-Focused Summarization*, arXiv:2404.16130, v2, 2025: https://arxiv.org/abs/2404.16130
- scikit-learn TF-IDF API: https://scikit-learn.org/stable/modules/generated/sklearn.feature_extraction.text.TfidfVectorizer.html
- scikit-learn logistic regression API: https://scikit-learn.org/stable/modules/generated/sklearn.linear_model.LogisticRegression.html
- pypdf extraction documentation: https://github.com/py-pdf/pypdf/blob/main/docs/user/extract-text.md
- Tesseract CLI: https://tesseract-ocr.github.io/tessdoc/Command-Line-Usage.html
- PyTorch LSTM API: https://docs.pytorch.org/docs/stable/generated/torch.nn.LSTM.html
- Ollama structured outputs: https://docs.ollama.com/capabilities/structured-outputs
- Neo4j parameterized queries: https://neo4j.com/docs/python-manual/current/query-simple/
- Docling converter API: https://docling-project.github.io/docling/reference/document_converter/

Public sources establish tool behavior and related-work context, not this project's empirical results. All empirical numbers come from locally executed scripts in `EVALUATIONS/results/`. No numbers from external papers are copied into this project's comparison tables.

## CI

GitHub Actions references: https://github.com/actions/checkout and https://github.com/actions/setup-python .
