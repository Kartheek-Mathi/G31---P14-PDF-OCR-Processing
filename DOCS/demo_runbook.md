# Demo runbook — contract evidence graph (CUAD)

## Before presenting

Review the slides in `SUBMISSION/group31-project14-fa26-group-demo-presentation.pptx` (every number is generated from `EVALUATIONS/cuad/results/` by `CODE/tools/build_demo_cuad.py`). Confirm the instructor can open the repository. The four attestation flags in `project_metadata.json` are set by the team only after checking them. `python CODE/tools/validate_submission.py --mode demo` lists anything still pending.

## From a clean clone (Windows PowerShell; use `source .venv/bin/activate` on macOS/Linux)

```powershell
git clone https://github.com/Kartheek-Mathi/G31---P14-PDF-OCR-Processing
cd G31---P14-PDF-OCR-Processing
py -3.12 -m venv .venv
.venv\Scripts\Activate.ps1
$env:PYTHONUTF8 = "1"
python -m pip install -r requirements-lock.txt     # or requirements-cuad.txt + requirements-dev.txt
cd CODE
python -m cuadgraph fetch            # CUAD v1 from Hugging Face -> DATA/cuad/raw (not committed)
python -m cuadgraph manifest         # re-creates the committed manifest deterministically (seed 573)
python -m cuadgraph parse            # page records + chunks -> DATA/cuad/cache/cuadgraph.sqlite3
python -m cuadgraph classify         # alignment + classifiers (MiniLM embedding takes several minutes on CPU)
python -m cuadgraph extract --extractor rules
# optional LLM graph: install Ollama, then `ollama pull qwen2.5:7b-instruct`
python -m cuadgraph extract --extractor llm
# optional Neo4j mirror: Docker running; put NEO4J_PASSWORD=<random> in .env at the repo root
python -m cuadgraph ingest
cd ..
streamlit run CODE/cuadgraph/app/streamlit_app.py
```

Open the URL Streamlit prints (default http://localhost:8501). The app reads only the local SQLite store, caches and results files; answers use the local Ollama model when it is running, otherwise the app shows retrieved evidence only and says so.

The evaluation steps (`questions`, `retrieve-eval`, `answer-eval`) are needed only to regenerate results; the committed results files already back the slides. Run `python -m pytest -q` from the repository root and `python -m cuadgraph gate S6` from `CODE/` to check the package.

## Concrete demonstration (about 5 minutes of the talk)

1. **Pick a test contract** in the sidebar (test split is the default). Note the contract filter: every question names the contract as `Contract "<title>": …`, and retrieval never leaves that contract.
2. **Single-clause question:** choose the example "what is the governing law?". Show the answer, its cited chunk ids, and the ranked evidence passages with page numbers.
3. **Multi-clause question:** choose the two-category example. Toggle **Side-by-side: hybrid vs hybrid+graph** and compare which required passages each system brings into the evidence budget.
4. **Graph neighbourhood:** point out the Contract node and its Party / Jurisdiction / Date / Duration neighbours; highlighted edges come from passages in the current evidence. Select an edge row to show its quote, page and extractor. Mention that a quotation match is not proof of semantic support.
5. **Abstention:** choose the example for a category the contract does not contain. The system should say "insufficient evidence"; explain that this is not a claim of confirmed absence.
6. **Results slide:** read the headline difference and its 95% bootstrap CI exactly as printed, whether positive or negative.

## Fallbacks

- Ollama not running: the app still retrieves and shows passages; say that answers need the local model.
- Neo4j not running: graph expansion uses the SQLite store, which is the system of record (the parity check showed identical neighbourhoods when Neo4j was up).
- Browser or app failure: use the screenshot in `EVALUATIONS/cuad/screenshots/streamlit_demo.png` and slide 8.

## Questions to be ready for

**Why only four relation types?** The proposal fixes HAS_PARTY, GOVERNED_BY, EFFECTIVE_ON and REQUIRES_NOTICE. Other categories are classified and retrieved but have no edges.

**Are the questions human-written?** No. They are generated from CUAD annotations with fixed templates and are marked "human review pending".

**Is citation precision a human judgement?** No. The reported value is an automatic proxy: a citation counts as correct when it points to a CUAD-derived gold evidence chunk. Human correctness ratings are pending (blinded sheet in `EVALUATIONS/cuad/results/human_rating_sheet.csv`).

**What did each member do?** Answer from `project_metadata.json` and the commit history only.

## Synthetic pilot (separate)

The earlier Workflow Pilot prototype on 48 synthetic workflow PDFs is still runnable (`python CODE/run.py seed`, then `python CODE/run.py serve`, open http://127.0.0.1:8000). Its results in `EVALUATIONS/results/` are reported separately and never merged with CUAD results.
