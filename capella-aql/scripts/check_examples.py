#!/usr/bin/env python3
"""Check that the AQL examples of the reference documents parse and validate.

Every fenced block whose info string is ``aql`` holds one expression per line. Each expression is
run with the offline runner (scripts/aql_runner.py, needs Java 11+) on a Capella model, with
``self`` = the model's SystemEngineering element, and must give no syntax error, no validation
ERROR and no "not found" message (an unknown feature on a collection is only reported as INFO).
``aql-wrong`` blocks (documented mistakes) and other blocks are not checked.

Usage: check_examples.py --model "In-Flight Entertainment System.capella" [FILE.md ...]
Default files: references/*.md (but capella-recipes.md, see check_recipes.py) and verification/*.md. Exit code 1 if an example fails.
"""

import argparse
import glob
import os
import re
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FENCE = re.compile(r"^```(\S*)\s*$")


def extract(path):
    """Yield (line_number, expression) for each line of each ```aql block."""
    info = None
    with open(path, encoding="utf-8") as fh:
        for n, line in enumerate(fh, 1):
            m = FENCE.match(line.strip())
            if m:
                info = None if info is not None else m.group(1)
                continue
            if info == "aql" and line.strip():
                yield n, line.strip()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--model", required=True, help=".capella file (the IFE sample model)")
    ap.add_argument("files", nargs="*")
    args = ap.parse_args()
    # capella-recipes.md has its own checker (check_recipes.py): its recipes need a chosen self
    files = args.files or sorted(f for f in glob.glob(os.path.join(ROOT, "references", "*.md"))
                                 + glob.glob(os.path.join(ROOT, "verification", "*.md"))
                                 if os.path.basename(f) != "capella-recipes.md")
    examples = []
    for f in files:
        for n, expr in extract(f):
            examples.append((os.path.relpath(f, ROOT), n, expr))
    if not examples:
        print("no aql examples found")
        return 0

    sys.path.insert(0, os.path.join(ROOT, "scripts"))
    import aql_runner  # noqa: E402  (same directory)

    with tempfile.NamedTemporaryFile("w", suffix=".aql", delete=False, encoding="utf-8") as tmp:
        for _, _, expr in examples:
            tmp.write(expr + "\n")
    try:
        results = aql_runner.run_expressions(args.model, ["-f", tmp.name])
    finally:
        os.unlink(tmp.name)
    if len(results) != len(examples):
        sys.exit(f"runner returned {len(results)} results for {len(examples)} examples")

    failures = 0
    for (f, n, expr), r in zip(examples, results):
        problems = list(r.get("syntaxErrors") or [])
        # a misspelled feature on a collection is only an INFO ("Empty collection: Feature x not found")
        problems += [v for v in (r.get("validation") or [])
                     if v.startswith("ERROR") or "not found" in v or "Couldn't find" in v]
        if r.get("error"):
            problems.append(r["error"])
        if problems:
            failures += 1
            print(f"{f}:{n}: {expr}")
            for p in problems:
                print("    " + p.replace("\n", " "))
    print(f"{len(examples)} examples checked, {failures} failing")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
