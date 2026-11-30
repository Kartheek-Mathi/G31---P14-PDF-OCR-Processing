# Start here

1. Read `readme.md`, then follow `DOCS/demo_runbook.md` to rebuild the CUAD pipeline and launch the Streamlit demo (`streamlit run CODE/cuadgraph/app/streamlit_app.py`).
2. Review the demo deck `SUBMISSION/group31-project14-fa26-group-demo-presentation.pptx`. All numbers come from `EVALUATIONS/cuad/results/` via `CODE/tools/build_demo_cuad.py`. Rebuild it after any new results.
3. `project_metadata.json` lists the planned ownership per member. Each member adds concrete evidence; the team sets the four attestation flags only after checking them.
4. Run `python CODE/tools/validate_submission.py --mode demo` before the demo upload and `--mode full` before the final report upload.
5. Read `DOCS/cuad_deviations.md` for every place the implementation departs from, or fills a gap in, the proposal.

The synthetic workflow pilot (`python CODE/run.py seed` then `python CODE/run.py serve`) is kept and reported separately.
