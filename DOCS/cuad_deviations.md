# Deviations from the proposal and implementation choices (CUAD pipeline)

Each entry states what we did where the proposal was silent or could not be followed exactly. Results affected by an entry say so in the results files.

## Environment and models
- **LLM hardware.** The presenting machine has a 4 GB RTX 3050 laptop GPU and 16 GB RAM (15.7 GB usable). We kept the proposal's Qwen2.5-7B-Instruct (`qwen2.5:7b-instruct`, Q4_K_M via Ollama) with partial GPU offload. The 10-passage validation pilot measured a median of 12.5 s per extraction call, so no cap on flagged passages was needed (projected run under 4 h). Frozen in `EVALUATIONS/cuad/results/llm_freeze.json`.
- **LLM options.** Besides temperature 0 and seed 573 we set `num_ctx` = 4096 so few-shot examples plus a passage fit in context.
- **LlamaParse and the OpenAI-compatible provider** are not built (both optional in the proposal).

## Data
- **Selection.** 510 CUAD contracts → 400 eligible (≤ 50 pages, ≤ 20 MiB, native text on ≥ 90 % of pages, ≥ 4 of the 8 categories) → 120 sampled with seed 573. No relaxation was needed. Split 72/24/24 exactly; 119 near-duplicate families (one family of two). See `split_report.json`.
- **Pages without text.** 7 of 1,770 pages had no usable text after native extraction and OCR; they produce no chunks. Two image-only pages were OCR'd with Tesseract.
- **Questions are generated from CUAD annotations** with fixed templates (24 single-clause, 24 multi-clause, 12 unanswerable on test; 12/12/6 on validation), not written by annotators. Every file carries `provenance: "CUAD-derived, auto-generated; human review pending"`.
- **Human annotation** (180 passages, 90 questions, page transcriptions, three-person agreement/adjudication) is not done yet; the repository provides templates and scripts only. Entity/triplet F1, semantic support and human correctness ratings are reported as "pending human annotation".

## Parsing, alignment, classification
- **Alignment failures** include spans that align only to text we drop (clause units shorter than 8 characters, pages without text); they count as end-to-end misses.
- **Embedding classifier** runs on CPU (sentence-transformers, normalized 384-d).

## Extraction and graph
- **Where rules run.** A predicate's rules run only on flagged passages whose classifier-positive categories include that predicate's category (HAS_PARTY ← Parties, GOVERNED_BY ← Governing Law, EFFECTIVE_ON ← Effective Date, REQUIRES_NOTICE ← Notice Period To Terminate Renewal). The LLM sees every flagged passage.
- **Flagged passages are few.** With the validated per-category thresholds, 190 passages across the 48 validation and test contracts are flagged, so the top-40-per-contract cap rarely binds. Graphs are therefore small.
- **Extraction scope.** Extraction runs on validation and test contracts. Training contracts supply only the few-shot examples.
- **Few-shot examples.** One example per predicate (the limit allows up to three). Each comes from the lexicographically first training contract whose gold passage gives an accepted rule triple, and the example output is that rule triple. No test or validation data is used.
- **Neo4j uniqueness.** One uniqueness constraint on (id, graph) of a shared `CuadNode` label; no other indexes.
- **Graph shape.** All four predicates are Contract → X edges. From any seed passage with a relation, hop 1 reaches every accepted relation of the same contract. The validated `max_added_passages` limit is what controls expansion.

## Retrieval and answers
- **Retrieval query text** is the question with its `Contract "<title>":` prefix removed. The prefix is used only by the contract filter.
- **Code layout.** The BM25, dense, RRF, expansion and budget functions live in one module (`cuadgraph/retrieval/core.py`) rather than six files.
- **Citation precision** is an automatic proxy: a citation is correct when the cited chunk is among the CUAD-derived gold evidence chunks of the question. Blinded human ratings are pending.

## Packaging
- **Submission validator.** `CODE/tools/validate_submission.py` gains a `--mode demo` that checks the demo deliverables. Team-only items (attestations, member evidence, final report, PDF export without LibreOffice) are listed as pending instead of blocking. `--mode full` (the default) is unchanged.
- **Demo PDF.** LibreOffice is not installed on the build machine, so only the PPTX is generated. The team exports the PDF from PowerPoint.

## Retrieval run history (graph expansion)
- **Run 1 had a bug.** Seed passages were counted against `max_added_passages`, so at the validated limit expansion added nothing. The files are kept as `EVALUATIONS/cuad/results/*_run1_expansion_bug.*`. We fixed it (seeds keep their own score and never use an expansion slot), re-tuned on validation, and evaluated on test once more. The headline numbers come from that second run.
- **Measured outcome: zero difference.** Hybrid + graph expansion equals hybrid on every test question at k = 5 and 10. The cause is the proposal's scoring rule, not missing edges. An expanded passage scores RRF(seed)/(1+h), which is at most about half of the top seed's RRF. Top-10 hybrid passages already score above that. An expanded passage that is already in the hybrid pool keeps its own, higher RRF. Expansion therefore only promotes passages from far down the ranking (for example rank 107 → 48) and never reaches the top 10. Every validation grid setting tied, and the tie rule picked max_hops = 1, max_added_passages = 5. We report this negative result as measured and have not changed the scoring rule.

## Answer run history
- **Citation format.** In the first answers the model cited the whole passage tag (`[doc p.N chunk_id]`), not the bare chunk id. We changed the citation check once to accept a tag that names exactly one supplied chunk id, stored the raw model output, and restarted the run from empty. Citations naming no supplied id, or more than one, are still dropped and counted in `invalid_citations_dropped`.
- **Interrupted and resumed run.** The run was stopped and resumed from its per-answer cache several times because the 16 GB build machine ran low on memory. The local model server's memory grew over time and was restarted between answers. Every answer used the same frozen model, options (temperature 0, seed 573, 4,096-token context) and evidence budget.
- **One question times out.** Test question `tes-026` hit the 600-second request timeout for dense, hybrid and hybrid + graph. It is recorded as one invalid output per system. One of these timeouts had first been put down to low memory and re-asked; it timed out again with ample free memory, so it is kept as a genuine failure. BM25 answered the question normally.
