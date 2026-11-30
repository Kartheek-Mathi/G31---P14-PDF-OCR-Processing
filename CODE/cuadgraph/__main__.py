import argparse, sys

COMMANDS = ("fetch", "manifest", "parse", "classify", "extract", "ingest", "questions", "retrieve-eval",
            "answer-eval", "scans", "parse-bench", "ablate", "cost", "annotations", "tables", "gate")


def main(argv=None):
    ap = argparse.ArgumentParser(prog="cuadgraph")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for c in COMMANDS:
        p = sub.add_parser(c)
        if c == "gate":
            p.add_argument("stage")
        if c == "extract":
            p.add_argument("--extractor", choices=["rules", "llm"], default="rules")
    a = ap.parse_args(argv)
    if a.cmd == "gate":
        from .gate import run_gate
        return 0 if run_gate(a.stage) else 1
    import importlib
    name = "cmd_" + a.cmd.replace("-", "_")
    fn = None
    for mod in ("commands", "stage2", "stage3", "stage4", "stage5", "stage7", "stage8", "stage9"):
        try:
            m = importlib.import_module(f"cuadgraph.{mod}")
        except ModuleNotFoundError as e:
            if e.name != f"cuadgraph.{mod}":
                raise
            continue
        fn = getattr(m, name, None) or fn
        if fn:
            break
    if fn is None:
        print(f"{a.cmd}: not implemented yet"); return 2
    return fn(a) or 0


if __name__ == "__main__":
    sys.exit(main())
