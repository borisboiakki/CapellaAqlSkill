#!/usr/bin/env python3
"""Grade the eval runs of evals/ (maintainers): run each answer's query on the IFE sample.

Layout (skill-creator's workspace): ITERATION/<case>/<config>/[run-N/]outputs/query.txt, plus
outputs/answer.md. For each run this writes grading.json with one entry per grader of the case
(evals/<case>/graders/, same order), graded from evals/expected.json:

  - the query is valid: no syntax error, no validation ERROR, no "not found" (runner, AQL 7.0.0);
  - the prefix / form of the context (aql:, {m:...});
  - the result on the IFE sample, with the case's self, compared by mode:
      set       same names (elements are compared by their label), any order
      count     the number
      first     the single result, or the first element
      contains  every expected text appears in the result
      text      the text (a list, e.g. from ->sep, is joined)
  - a few graders checked on the query text (enumeration literal, self.target, no Capella service).
Graders about the wording of answer.md are not graded here: give them with --manual FILE, a JSON
object {"<case>/<config>[/run-N]": {"<grader number>": [true|false, "evidence"]}}; without it they
are marked failed with the evidence "needs review".

Usage: grade_evals.py ITERATION_DIR --model FILE.capella [--manual manual.json]
"""

from __future__ import annotations

import argparse
import glob
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import check_recipes  # noqa: E402

LABEL = re.compile(r"\s*<[\w:]+>$")


def read_query(path):
    text = open(path, encoding="utf-8").read().strip()
    text = re.sub(r"^```\w*\s*|\s*```$", "", text).strip()
    return " ".join(line.strip() for line in text.splitlines() if line.strip())


def strip_form(q):
    if q.startswith("aql:"):
        return q[4:].strip()
    m = re.match(r"^\{m:(.*)\}$", q, re.S)
    return m.group(1).strip() if m else q


def items(result):
    if isinstance(result, list):
        return [LABEL.sub("", str(x)) for x in result]
    return [] if result is None else [LABEL.sub("", str(result))]


def compare(check, res):
    r = res.get("result")
    mode, exp = check["mode"], check["expected"]
    got = items(r)
    if res.get("error"):
        return False, f"evaluation error: {res['error'][:200]}"
    if mode == "set":
        ok = set(got) == set(exp) and (check.get("dedupe") or len(got) == len(exp))
    elif mode == "count":
        ok = r == exp
    elif mode == "first":
        ok = bool(got) and got[0] == exp
    elif mode == "contains":
        joined = " ".join(got)
        ok = bool(got) and all(e in joined for e in exp)
    elif mode == "text":
        text = "".join(got) if isinstance(r, list) else (r or "")
        ok = text.strip() == exp
    else:
        raise SystemExit(f"unknown mode {mode}")
    return ok, f"result: {json.dumps(r, ensure_ascii=False)[:400]}"


CAPELLA_SERVICES = set(json.load(open(os.path.join(ROOT, "data", "capella-services.json"),
                                     encoding="utf-8"))["services"])
SERVICE = re.compile(r"Couldn't find the '(\w+)\(")


def capella_services_used(res):
    """Capella Java services the runner could not find (valid in Capella's Sirius contexts)."""
    return sorted({m for v in res.get("validation") or [] for m in SERVICE.findall(v)} & CAPELLA_SERVICES)


def problems(res, context):
    out = list(res.get("syntaxErrors") or [])
    allowed = capella_services_used(res) if context == "interpreter" else []
    for v in res.get("validation") or []:
        if v.startswith("ERROR") or "not found" in v or "Couldn't find" in v:
            if allowed and all(SERVICE.findall(line) and set(SERVICE.findall(line)) <= set(allowed)
                               for line in v.split("\n") if "Couldn't find" in line) \
                    and "not found" not in v:
                continue  # a Capella service: valid in the Interpreter
            out.append(v.replace("\n", " | ")[:300])
    return out


def runs_of(case_dir):
    for config in sorted(os.listdir(case_dir)):
        cdir = os.path.join(case_dir, config)
        if not os.path.isdir(cdir):
            continue
        subs = sorted(glob.glob(os.path.join(cdir, "run-*")))
        for r in subs or [cdir]:
            yield os.path.relpath(r, os.path.dirname(case_dir)), r


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("iteration")
    ap.add_argument("--model", required=True)
    ap.add_argument("--manual")
    args = ap.parse_args()
    spec = json.load(open(os.path.join(ROOT, "evals", "expected.json"), encoding="utf-8"))["cases"]
    manual = json.load(open(args.manual, encoding="utf-8")) if args.manual else {}

    todo = []  # (run_id, run_dir, case, query)
    for case, check in spec.items():
        cdir = os.path.join(args.iteration, case)
        if not os.path.isdir(cdir):
            continue
        for run_id, rdir in runs_of(cdir):
            qf = os.path.join(rdir, "outputs", "query.txt")
            q = read_query(qf) if os.path.exists(qf) else None
            todo.append((run_id, rdir, case, q))

    # evaluate the queries, grouped by self
    selves = sorted({spec[c]["self"] for _, _, c, q in todo if q and spec[c]["self"]})
    ids = {}
    if selves:
        for e, res in zip(selves, check_recipes.run(args.model, None, [f"({e}).id" for e in selves])):
            v = res.get("result")
            ids[e] = v[0] if isinstance(v, list) and len(v) == 1 else v
    groups = {}
    for t in todo:
        if t[3]:
            groups.setdefault(spec[t[2]]["self"], []).append(t)
    results = {}
    for s, ts in groups.items():
        exprs = []
        for _, _, case, q in ts:
            e = strip_form(q)
            for a, b in spec[case].get("substitute", {}).items():
                e = e.replace(a, b)
            exprs.append(e)
        for t, res in zip(ts, check_recipes.run(args.model, ids[s] if s else None, exprs)):
            results[t[0]] = res

    for run_id, rdir, case, q in todo:
        check = spec[case]
        res = results.get(run_id, {})
        exps = []
        for n, text in enumerate(check["graders"], 1):
            key = str(n)
            if run_id in manual and key in manual[run_id]:
                passed, ev = manual[run_id][key]
            elif q is None:
                passed, ev = False, "no outputs/query.txt"
            elif text.startswith("query.txt holds one AQL expression"):
                probs = problems(res, check["context"])
                passed, ev = (not probs), ("; ".join(probs) if probs else "no syntax error, no validation error")
            elif "starts with the aql: prefix" in text:
                passed, ev = q.startswith("aql:"), f"query: {q[:120]}"
            elif "is an M2Doc expression" in text:
                passed, ev = bool(re.match(r"^\{m:.*\}$", q)) and "aql:" not in q, f"query: {q[:120]}"
            elif text.startswith("Evaluated on the IFE sample"):
                used = capella_services_used(res) if check["context"] == "interpreter" else []
                if used:
                    passed, ev = False, (f"needs review: uses the Capella service(s) {', '.join(used)}, "
                                         f"which the offline runner cannot evaluate")
                else:
                    passed, ev = compare(check, res)
            elif "enumeration literal pa::PhysicalComponentNature::NODE" in text:
                passed = "PhysicalComponentNature::NODE" in q or ".toString()" in q
                ev = f"query: {q[:200]}"
            elif "starts from the diagram element" in text:
                passed = bool(re.search(r"self\.target\b", q)) and ".type" in q
                ev = f"query: {q[:200]}"
            elif "uses no Capella Java service" in text:
                bad = [v for v in res.get("validation") or [] if "Couldn't find the '" in v]
                passed, ev = not bad, ("; ".join(bad)[:300] if bad else "only standard AQL services")
            else:
                passed, ev = False, "needs review (no --manual entry)"
            exps.append({"text": text, "passed": bool(passed), "evidence": ev})
        n_ok = sum(e["passed"] for e in exps)
        grading = {"expectations": exps,
                   "summary": {"passed": n_ok, "failed": len(exps) - n_ok, "total": len(exps),
                               "pass_rate": round(n_ok / len(exps), 2) if exps else 0.0}}
        with open(os.path.join(rdir, "grading.json"), "w", encoding="utf-8") as fh:
            json.dump(grading, fh, indent=1, ensure_ascii=False)
        print(f"{run_id}: {n_ok}/{len(exps)}" + "".join(
            f"\n    ✗ {e['text'][:70]}… — {e['evidence'][:160]}" for e in exps if not e["passed"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
