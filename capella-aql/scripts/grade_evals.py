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
    if isinstance(result, bool):
        return [str(result).lower()]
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
    elif mode == "string":
        ok = isinstance(r, str) and r.strip() == exp
    elif mode == "text":
        text = "".join(got)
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


SIRIUS = ("interpreter", "diagram", "title-block")
STATIC_ONLY = ("title-block-static", "m2doc-template")
M2DOC_TAG = re.compile(r"\{m:(.*?)\}")


def static_problems(q, check):
    """Check a query (or each {m:...} tag of an M2Doc template) with aql_check.py."""
    import aql_check  # noqa: E402
    context = {"title-block-static": "title-block", "m2doc-template": "m2doc"}.get(check["context"], check["context"])
    if check["context"] == "m2doc-template":
        exprs, loopvars = [], {}
        for tag in M2DOC_TAG.findall(q):
            tag = tag.strip()
            m = re.match(r"^for\s+(\w+)\s*\|\s*(.*)$", tag, re.S)
            if m:
                loopvars[m.group(1)] = ("viewpoint::DRepresentation" if "representationByDescriptionName" in m.group(2)
                                        else None)
                exprs.append(m.group(2))
            elif re.match(r"^let\s+(\w+)\s*=", tag):
                m = re.match(r"^let\s+(\w+)\s*=\s*(.*)$", tag, re.S)
                loopvars[m.group(1)] = None
                exprs.append(m.group(2))
            elif tag in ("endfor", "endlet", "endif", "else") or tag.startswith("if ") or tag.startswith("elseif "):
                exprs.append(tag[3:] if tag.startswith("if ") else None)
            else:
                exprs.append(tag)
        exprs = [e for e in exprs if e]
        if not exprs:
            return ["no {m:...} expression found"]
    else:
        exprs, loopvars = [strip_form(q)], {}
    probe = aql_check.Checker(context)
    variables = {"self": aql_check.parse_type(check["self_type"], probe) if check.get("self_type") else {aql_check.ANY}}
    for v, t in loopvars.items():
        variables[v] = aql_check.parse_type(t, probe) if t else {aql_check.ANY}
    out = []
    for e in exprs:
        r = aql_check.check_expression(e, context, variables)
        out += [f"{d['severity']}: {aql_check.shorten(d['message'])} (in {e[:80]})" for d in r["diagnostics"]
                if d["severity"] in ("ERROR", "WARNING") or "not found" in d["message"]]
    return out


def runs_of(case_dir):
    for config in sorted(os.listdir(case_dir)):
        cdir = os.path.join(case_dir, config)
        if not os.path.isdir(cdir):
            continue
        subs = sorted(glob.glob(os.path.join(cdir, "run-*")))
        for r in subs or [cdir]:
            if not os.path.isdir(os.path.join(r, "outputs")) or not os.listdir(os.path.join(r, "outputs")):
                continue  # a run that never started (e.g. stopped by a usage limit)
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

    # evaluate the queries, grouped by self; a case may give several (self, expected) pairs
    def selves_of(check):
        return check.get("per_self") or [[check["self"], check.get("expected")]]

    runnable = [t for t in todo if t[3] and spec[t[2]]["context"] not in STATIC_ONLY]
    selves = sorted({s for _, _, c, _ in runnable for s, _ in selves_of(spec[c]) if s})
    ids = {}
    if selves:
        for e, res in zip(selves, check_recipes.run(args.model, None, [f"({e}).id" for e in selves])):
            v = res.get("result")
            ids[e] = v[0] if isinstance(v, list) and len(v) == 1 else v
    groups = {}
    for t in runnable:
        for i, (s, _) in enumerate(selves_of(spec[t[2]])):
            groups.setdefault(s, []).append((t, i))
    results = {}  # run_id -> [result per self]
    for s, ts in groups.items():
        exprs = []
        for (_, _, case, q), _ in ts:
            e = strip_form(q)
            for a, b in spec[case].get("substitute", {}).items():
                e = e.replace(a, b)
            exprs.append(e)
        for (t, i), res in zip(ts, check_recipes.run(args.model, ids[s] if s else None, exprs)):
            results.setdefault(t[0], {})[i] = res

    for run_id, rdir, case, q in todo:
        check = spec[case]
        rs = results.get(run_id, {})
        res = rs.get(0, {})
        answer_path = os.path.join(rdir, "outputs", "answer.md")
        answer = open(answer_path, encoding="utf-8").read() if os.path.exists(answer_path) else ""
        exps = []
        for n, text in enumerate(check["graders"], 1):
            key = str(n)
            if run_id in manual and key in manual[run_id]:
                passed, ev = manual[run_id][key]
            elif q is None:
                passed, ev = False, "no outputs/query.txt"
            elif text.startswith("query.txt holds one AQL expression"):
                probs = [p for i in sorted(rs) for p in problems(rs[i], check["context"])]
                probs = list(dict.fromkeys(probs))
                passed, ev = (not probs), ("; ".join(probs) if probs else "no syntax error, no validation error")
            elif text.startswith("Static check"):
                probs = static_problems(q, check)
                passed, ev = (not probs), ("; ".join(probs)[:400] if probs else "aql_check.py: no error, no warning")
            elif "starts with the aql: prefix" in text:
                passed, ev = q.startswith("aql:"), f"query: {q[:120]}"
            elif "is an M2Doc expression" in text:
                passed, ev = bool(re.match(r"^\{m:.*\}$", q)) and "aql:" not in q, f"query: {q[:120]}"
            elif text.startswith("Evaluated on the IFE sample"):
                used = capella_services_used(res) if check["context"] in SIRIUS else []
                if used:
                    passed, ev = False, (f"needs review: uses the Capella service(s) {', '.join(used)}, "
                                         f"which the offline runner cannot evaluate")
                elif check.get("per_self"):
                    oks, evs = [], []
                    for i, (s, exp) in enumerate(check["per_self"]):
                        ok, e = compare(dict(check, expected=exp), rs.get(i, {}))
                        oks.append(ok)
                        evs.append(f"{s.split(chr(39))[1] if chr(39) in s else s}: {'ok' if ok else 'expected ' + json.dumps(exp) + ', ' + e}")
                    passed, ev = all(oks), "; ".join(evs)[:600]
                else:
                    passed, ev = compare(check, res)
            elif "enumeration literal pa::PhysicalComponentNature::NODE" in text:
                passed = "PhysicalComponentNature::NODE" in q or ".toString()" in q
                ev = f"query: {q[:200]}"
            elif "starts from the diagram element" in text or "reads self.target" in text:
                passed = bool(re.search(r"self\.target\b", q)) and (".type" in q or "type" not in text.split("then")[-1])
                ev = f"query: {q[:200]}"
            elif "uses no Capella Java service" in text:
                bad = [v for v in res.get("validation") or [] if "Couldn't find the '" in v]
                passed, ev = not bad, ("; ".join(bad)[:300] if bad else "only standard AQL services")
            elif text.startswith("The template selects"):
                passed = bool(re.search(r"(representationByDescriptionName|asImageByRepresentationDescriptionName)\(\s*'Logical Architecture Blank'", q))
                ev = f"template: {q[:300]}"
            elif text.startswith("Each diagram is inserted as an image"):
                passed = bool(re.search(r"\.asImage\(|asImageByRepresentationDescriptionName\(", q))
                ev = f"template: {q[:300]}"
            elif "SiriusSession" in text:
                passed = "SiriusSession" in answer
                ev = "answer.md mentions SiriusSession" if passed else "answer.md does not mention SiriusSession"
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
