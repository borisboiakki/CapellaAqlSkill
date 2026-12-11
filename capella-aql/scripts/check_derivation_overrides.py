#!/usr/bin/env python3
"""Check the AQL equivalents of Capella's derived-feature helpers in the metamodel index (maintainers).

build_metamodel_index.py replaces the stored (VIATRA) definition of some derived features with an
AQL expression of what Capella's Java helper computes (derivationSource "Capella Java helper").
This script evaluates, with the offline runner (which runs the helpers themselves), every such
expression on every element of the declaring class and counts the elements where it differs from
the feature's value. Expected: 0 everywhere.

Usage: check_derivation_overrides.py FILE.capella [FILE.capella ...]
"""

import json
import os
import re
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import aql_runner  # noqa: E402


def overrides():
    data = json.load(open(os.path.join(ROOT, "data", "metamodel.json"), encoding="utf-8"))
    for key, cls in data["classifiers"].items():
        for f in cls.get("features", []):
            if f.get("derivationSource") == "Capella Java helper":
                yield key, f


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    items = list(overrides())
    exprs = []
    for cls, f in items:
        expr = re.sub(r"\bself\b", "o", f["derivation"])
        many = f.get("many")
        value = f"o.{f['name']}" if not many else f"o.{f['name']}->asSequence()"
        other = f"({expr})" if not many else f"({expr})->asSequence()"
        exprs.append(f"self.eAllContents({cls})->select(o | {value} <> {other})->size()")
    failures = skipped = 0
    for model in sys.argv[1:]:
        with tempfile.NamedTemporaryFile("w", suffix=".aql", delete=False, encoding="utf-8") as tmp:
            tmp.write("\n".join(exprs) + "\n")
        try:
            results = aql_runner.run_expressions(model, ["-f", tmp.name])
        except SystemExit as e:  # the runner refused the model, e.g. one saved by an older Capella
            skipped += 1
            print(f"{os.path.basename(model)}: skipped: {str(e).splitlines()[-1]}")
            continue
        finally:
            os.unlink(tmp.name)
        for (cls, f), r in zip(items, results):
            bad = r.get("result")
            problems = (r.get("syntaxErrors") or []) + [v for v in r.get("validation") or [] if v.startswith("ERROR")]
            if bad != 0 or problems or r.get("error"):
                failures += 1
                print(f"{os.path.basename(model)}: {cls}.{f['name']}: {bad} differing elements {problems} {r.get('error') or ''}")
    checked = len(sys.argv) - 1 - skipped
    print(f"{len(items)} overrides checked on {checked} model(s) ({skipped} skipped), {failures} failing")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
