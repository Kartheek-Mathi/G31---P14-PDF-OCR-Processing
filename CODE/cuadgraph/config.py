from pathlib import Path

SEED = 573
LLM_SEEDS = (573, 574, 575)
LLM_OPTIONS = {"temperature": 0, "seed": SEED}

CATEGORIES = (
    "Parties", "Agreement Date", "Effective Date", "Expiration Date", "Renewal Term",
    "Notice Period To Terminate Renewal", "Governing Law", "Termination For Convenience",
)
PREDICATES = ("HAS_PARTY", "GOVERNED_BY", "EFFECTIVE_ON", "REQUIRES_NOTICE")
NODE_TYPES = ("Contract", "Clause", "Party", "Date", "Jurisdiction", "Duration")
PREDICATE_OBJECT_TYPE = {"HAS_PARTY": "Party", "GOVERNED_BY": "Jurisdiction",
                         "EFFECTIVE_ON": "Date", "REQUIRES_NOTICE": "Duration"}
PREDICATE_CATEGORY = {"HAS_PARTY": "Parties", "GOVERNED_BY": "Governing Law",
                      "EFFECTIVE_ON": "Effective Date", "REQUIRES_NOTICE": "Notice Period To Terminate Renewal"}

RRF_K = 60
CHUNK_WP = 200
OVERLAP_WP = 40
BUDGET_TOKENS = 2000
POOL_SIZE = 100
SEED_COUNT = 5
N_CONTRACTS = 120
SPLIT_SIZES = {"train": 72, "validation": 24, "test": 24}
ENCODER = "sentence-transformers/all-MiniLM-L6-v2"
QWEN_TOKENIZER = "Qwen/Qwen2.5-7B-Instruct"
LLM_MODEL = "qwen2.5:7b-instruct"
OLLAMA_URL = "http://127.0.0.1:11434"

CODE = Path(__file__).resolve().parents[1]
ROOT = CODE.parent
DATA = ROOT / "DATA" / "cuad"
RAW = DATA / "raw"
CACHE = DATA / "cache"
SCANS = DATA / "scans"
MANIFEST = DATA / "manifest.json"
DB = CACHE / "cuadgraph.sqlite3"
EVAL = ROOT / "EVALUATIONS" / "cuad"
RESULTS = EVAL / "results"
FIGURES = EVAL / "figures"
RUN_LOG = EVAL / "run_log.jsonl"
DEVIATIONS = ROOT / "DOCS" / "cuad_deviations.md"

import os as _os
for _d in (Path(_os.environ.get("ProgramFiles", "C:/Program Files")) / "Tesseract-OCR",):
    if (_d / "tesseract.exe").exists() and str(_d) not in _os.environ.get("PATH", ""):
        _os.environ["PATH"] = str(_d) + _os.pathsep + _os.environ.get("PATH", "")
