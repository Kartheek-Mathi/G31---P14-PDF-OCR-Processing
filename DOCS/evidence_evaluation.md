# Evidence reference and multi-hop evaluation protocol

## Recall@5 / Recall@10 reference evidence

Each answerable question has one **evidence unit per required CUAD category**. The initial reference passages are the chunks aligned to CUAD expert spans. Recall@k is the fraction of required evidence units for which at least one accepted reference passage appears in the top-k. `complete@k` is true only when every required evidence unit is recovered.

CUAD annotations are not assumed exhaustive at the passage level. `retrieve-eval` pools top-10 passages returned by all retrieval methods that are not already references and writes `EVALUATIONS/cuad/results/evidence_candidates.csv`. Reviewers judge these candidates **without the retrieval-system name**. A genuinely correct passage is entered in `evidence_adjudication.csv` with its category and an `accept` decision. On the next evaluation run it becomes an **alias for that evidence unit**, so all methods receive credit if they retrieve it. Candidates are never auto-promoted by the system. This directly addresses fair comparison when a correct passage was missing from the initial annotation.

## Automated span verification

Every accepted extracted relation retains document id, page/chunk id and an exact source quotation. Extraction rejects a relation if the quotation is not present in the parsed source passage or if the extracted object is not supported by that quote. This is a syntactic provenance gate; semantic relation support remains separately reviewable.

## 1-hop vs multi-hop analysis

Questions retain the proposal's `single`, `multi`, and `unanswerable` types. In addition, test questions receive an analysis-only `hop_class`: `1-hop`, `multi-hop`, or `unlinked`, computed from connectivity among accepted evidence-bearing relation edges. The label is assigned after question creation and is never supplied to a retriever. Results therefore can distinguish multi-clause aggregation from genuine graph traversal requirements.
