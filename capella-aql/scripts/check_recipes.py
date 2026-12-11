#!/usr/bin/env python3
"""Run the recipes of references/capella-recipes.md on the IFE sample and compare with the expected results.

Each recipe is a ``### Rn. Title`` section with one ```aql block (the query; several lines are
joined with spaces) followed by a test comment holding JSON:

    <!-- test: {"self": "<AQL from the model root giving one element>", "size": 4,
                "contains": ["Media Server <la::LogicalComponent>"], "result": 23} -->

Keys (all optional):
  self      expression evaluated from the SystemEngineering root; its single element is used as
            ``self`` (default: the root itself)
  result    exact expected result (JSON value as printed by the runner)
  size      expected size of a collection result
  contains  strings that must appear in the result (list items, or substrings of a string result)
  allow     substrings of validation messages that are accepted (e.g. a Capella-only service)
  skip      reason the recipe cannot run outside Capella (diagrams, Capella Java services);
            the query is still parsed and must have no syntax error

A query fails on a syntax error, a validation ERROR, a "not found" / "Couldn't find" message,
an evaluation error, or a result that differs from the expectations. Every recipe needs a test.

Usage: check_recipes.py --model "In-Flight Entertainment System.capella" [--show] [--only R12,R13]
  --show   print every result (to write the expectations of a new recipe)
Exit code 1 if a recipe fails.
"""

import argparse
import json
import os
import re
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RECIPES = os.path.join(ROOT, "references", "capella-recipes.md")
HEADING = re.compile(r"^###\s+(R\d+)\.\s+(.*)$")
TEST = re.compile(r"^<!--\s*test:\s*(\{.*\})\s*-->\s*$")


def parse(path):
    """Return a list of recipes: dict(id, title, line, query, test)."""
    recipes, cur, in_block, block = [], None, False, []
    with open(path, encoding="utf-8") as fh:
        for n, line in enumerate(fh, 1):
            s = line.strip()
            m = HEADING.match(s)
            if m and not in_block:
                cur = {"id": m.group(1), "title": m.group(2), "line": n, "query": None, "test": None}
                recipes.append(cur)
                continue
            if s.startswith("```"):
                if in_block:
                    in_block = False
                    if cur is not None and info == "aql" and cur["query"] is None:
                        cur["query"] = " ".join(x.strip() for x in block if x.strip())
                else:
                    in_block, info, block = True, s[3:].strip(), []
                continue
            if in_block:
                block.append(line)
                continue
            t = TEST.match(s)
            if t and cur is not None:
                try:
                    cur["test"] = json.loads(t.group(1))
                except json.JSONDecodeError as e:
                    sys.exit(f"{path}:{n}: bad test JSON: {e}")
    return recipes


def strip_prefix(q):
    return q[4:].lstrip() if q.startswith("aql:") else q


def run(model, self_id, exprs):
    import aql_runner  # noqa: E402
    with tempfile.NamedTemporaryFile("w", suffix=".aql", delete=False, encoding="utf-8") as tmp:
        tmp.write("\n".join(exprs) + "\n")
    try:
        args = (["--self-id", self_id] if self_id else []) + ["-f", tmp.name]
        res = aql_runner.run_expressions(model, args)
    finally:
        os.unlink(tmp.name)
    if len(res) != len(exprs):
        sys.exit(f"runner returned {len(res)} results for {len(exprs)} expressions")
    return res


def problems_of(r, allow):
    probs = list(r.get("syntaxErrors") or [])
    for v in r.get("validation") or []:
        if (v.startswith("ERROR") or "not found" in v or "Couldn't find" in v) \
                and not any(a in v for a in allow):
            probs.append(v.replace("\n", " | "))
    if r.get("error") and not any(a in r["error"] for a in allow):
        probs.append("evaluation error: " + r["error"])
    return probs


def compare(r, test):
    errs, res = [], r.get("result")
    if "result" in test and res != test["result"]:
        errs.append(f"result {json.dumps(res)[:300]} != expected {json.dumps(test['result'])}")
    if "size" in test and r.get("size") != test["size"]:
        errs.append(f"size {r.get('size')} != expected {test['size']}")
    for c in test.get("contains", []):
        ok = (c in res) if isinstance(res, list) else (isinstance(res, str) and c in res)
        if not ok:
            errs.append(f"missing {c!r}")
    return errs


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--model", required=True)
    ap.add_argument("--file", default=RECIPES)
    ap.add_argument("--show", action="store_true")
    ap.add_argument("--only", help="comma-separated recipe ids")
    args = ap.parse_args()
    sys.path.insert(0, os.path.join(ROOT, "scripts"))

    recipes = parse(args.file)
    if args.only:
        keep = set(args.only.split(","))
        recipes = [r for r in recipes if r["id"] in keep]
    failures = []
    ids = [r["id"] for r in recipes]
    for dup in {i for i in ids if ids.count(i) > 1}:
        failures.append((dup, [f"duplicate recipe id {dup}"]))
    for r in recipes:
        if r["query"] is None:
            failures.append((r["id"], ["no ```aql block"]))
        elif r["test"] is None:
            failures.append((r["id"], ["no <!-- test: … --> comment"]))
    todo = [r for r in recipes if r["query"] is not None and r["test"] is not None]

    # resolve the self elements (one runner call), then group the recipes by self
    selves = sorted({r["test"]["self"] for r in todo if r["test"].get("self")})
    self_ids = {}
    if selves:
        for expr, res in zip(selves, run(args.model, None, [f"({e}).id" for e in selves])):
            v = res.get("result")
            if isinstance(v, list):
                v = v[0] if len(v) == 1 else None
            if not isinstance(v, str):
                self_ids[expr] = None
                for r in todo:
                    if r["test"].get("self") == expr:
                        failures.append((r["id"], [f"self expression does not give one element: {expr} -> {res.get('result')}"]))
            else:
                self_ids[expr] = v
    groups = {}
    for r in todo:
        s = r["test"].get("self")
        if s and self_ids.get(s) is None:
            continue
        groups.setdefault(self_ids.get(s) if s else None, []).append(r)

    checked = 0
    for sid, rs in groups.items():
        for r, res in zip(rs, run(args.model, sid, [strip_prefix(x["query"]) for x in rs])):
            checked += 1
            test = r["test"]
            if "skip" in test:
                errs = list(res.get("syntaxErrors") or [])
            else:
                errs = problems_of(res, test.get("allow", [])) + compare(res, test)
            if args.show:
                print(f"{r['id']} {r['title']}\n  {strip_prefix(r['query'])}")
                for v in res.get("validation") or []:
                    print("  [validation] " + v.replace("\n", " | "))
                print(f"  = {json.dumps(res.get('result'), ensure_ascii=False)[:1500]}  (size {res.get('size')}, {res.get('type')})")
            if errs:
                failures.append((r["id"], errs))

    for rid, errs in failures:
        r = next((x for x in recipes if x["id"] == rid), None)
        where = f"{os.path.relpath(args.file, ROOT)}:{r['line']}" if r else rid
        print(f"FAIL {rid} ({where})")
        for e in errs:
            print("    " + e)
    print(f"{len(recipes)} recipes, {checked} run, {len({f[0] for f in failures})} failing")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
