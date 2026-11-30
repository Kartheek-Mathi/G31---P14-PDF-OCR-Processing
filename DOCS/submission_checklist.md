# Submission checklist

## DEMO (due December 2, 2026)

| Requirement | Status |
|---|---|
| About 10 slides covering cover, problem, architecture/algorithms, datasets, evaluations, UI, project plan | `SUBMISSION/group31-project14-fa26-group-demo-presentation.pptx` and `.pdf` (10 slides) |
| GitHub repository with readme and CODE / DATA / EVALUATIONS | This repository |
| Repository link on the last slide | https://github.com/Kartheek-Mathi/G31---P14-PDF-OCR-Processing |
| Live demo or screenshots | Streamlit contract app, workflow pilot app, `EVALUATIONS/cuad/screenshots/` |
| One uploader per group | Team decides |

## Before uploading

- Each member adds evidence (files, commits, result logs, reviewed sections) to `project_metadata.json`, and the team sets the four attestation flags after checking them.
- Confirm compliance with the course AI-use policy, including any required disclosure.
- Confirm the instructor can open the repository.
- Run `python CODE/tools/validate_submission.py --mode demo`.

## Rebuild

```bash
python CODE/tools/build_demo_cuad.py
python CODE/tools/validate_submission.py --mode demo
```

## Canvas file names

Files in this repository use lowercase names. For the Canvas uploads, rename copies to the course pattern:

```text
Group31-Project14-FA26-Group-DEMO-Presentation.pdf
Group31-Project14-F26-Final Project Report.pdf
```

The report pattern uses **F26**; the demo uses **FA26**. The final report (5–10 pages) is due December 9, 2026.
