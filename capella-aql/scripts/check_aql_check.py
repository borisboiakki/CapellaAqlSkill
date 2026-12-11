#!/usr/bin/env python3
"""Compare the static checker (aql_check.py) with AQL's own validator (the offline runner).

For each query, both tools give an outcome: ERROR (syntax error, validation ERROR, or a "not found"
message, which AQL reports as INFO on a collection), WARNING, or OK. The checker runs with
``--context aql`` (standard AQL services, like the runner) and the type of the runner's ``self``;
its Capella traps (source "trap") are left out of the comparison: AQL accepts those queries.

Queries:
  examples   ```aql blocks of references/*.md and verification/*.md (self = the model root)
  recipes    references/capella-recipes.md, with the self of each recipe's test
  cases      tests/aql-check-cases.aql (mistakes and type-inference probes; self = the root)
  mutations  the examples and recipes with one change each: a misspelled feature, class, service
             or enumeration literal, '->' swapped with '.', a numeric literal turned into a Real
The ```aql-wrong blocks (documented mistakes) must also get at least one diagnostic from the checker.

Usage: check_aql_check.py --model "In-Flight Entertainment System.capella" [--no-mutations] [--show]
  --show   print every disagreement in full (both outputs)
Exit code 1 if an outcome differs or a documented mistake goes unreported.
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

import aql_check  # noqa: E402
import aqlparse  # noqa: E402
import check_recipes  # noqa: E402

ROOT_TYPE = "capellamodeller::SystemEngineering"
FENCE = re.compile(r"^```(\S*)\s*$")


def blocks(path, kind):
    info = None
    with open(path, encoding="utf-8") as fh:
        for n, line in enumerate(fh, 1):
            m = FENCE.match(line.strip())
            if m:
                info = None if info is not None else m.group(1)
                continue
            if info == kind and line.strip():
                yield n, line.strip()


def doc_files():
    return sorted(f for f in glob.glob(os.path.join(ROOT, "references", "*.md"))
                  + glob.glob(os.path.join(ROOT, "verification", "*.md")))


# ------------------------------------------------------------------------------ mutations
FEATURE = re.compile(r"(?<=[.])([a-z][A-Za-z0-9_]{2,})\b(?!\s*\()")
CALL = re.compile(r"(?<=[.>])([a-z][A-Za-z0-9_]{2,})(?=\()")
TYPE = re.compile(r"\b([a-z][a-z0-9_]*)::([A-Z][A-Za-z0-9_]{2,})\b(?!::)")
LITERAL = re.compile(r"\b([a-z][a-z0-9_]*::[A-Z][A-Za-z0-9_]*)::([A-Z][A-Z0-9_]{2,})\b")
ARROW = re.compile(r"->(?=(select|reject|collect|size|first|isEmpty|notEmpty|sortedBy|exists|forAll)\b)")
DOT_COLL = re.compile(r"(?<=[)a-z])\.(?=(select|size|first|isEmpty|sortedBy|exists)\()")
INT = re.compile(r"(?<![\w.'])(\d+)(?![\w.'])")


def mutations(q):
    """Yield (kind, mutated query): at most two of each kind, deterministic."""
    def first_two(rx, repl, kind):
        out = 0
        for m in rx.finditer(q):
            if out == 2:
                break
            new = q[:m.start()] + repl(m) + q[m.end():]
            if new != q and not inside_string(q, m.start()):
                out += 1
                yield kind, new
    yield from first_two(FEATURE, lambda m: m.group(1)[:-1], "feature")
    yield from first_two(CALL, lambda m: m.group(1) + "x", "service")
    yield from first_two(TYPE, lambda m: f"{m.group(1)}::{m.group(2)[:-1]}", "type")
    yield from first_two(LITERAL, lambda m: f"{m.group(1)}::{m.group(2)[:-1]}", "literal")
    yield from first_two(ARROW, lambda m: ".", "arrow->dot")
    yield from first_two(DOT_COLL, lambda m: "->", "dot->arrow")
    yield from first_two(INT, lambda m: m.group(1) + ".0", "real")
    yield from class_swaps(q)


SWAP_CLASSES = ("la::LogicalComponent", "la::LogicalFunction", "pa::PhysicalComponent", "cs::Part",
                "fa::ComponentExchange", "fa::FunctionalExchange", "ctx::SystemFunction", "oa::Entity",
                "cs::Interface", "information::ExchangeItem", "interaction::Scenario",
                "fa::FunctionalChain", "capellacommon::State", "cs::PhysicalLink", "la::CapabilityRealization",
                "ctx::Capability", "capellacore::Constraint", "fa::ComponentPort", "cs::Component",
                "modellingcore::AbstractNamedElement")


def class_swaps(q):
    """The first two type literals of the query, each replaced by three other classes."""
    done = 0
    for m in TYPE.finditer(q):
        if done == 2:
            return
        if inside_string(q, m.start()):
            continue
        done += 1
        here = f"{m.group(1)}::{m.group(2)}"
        start = sum(map(ord, q + here)) % len(SWAP_CLASSES)
        picks = [c for c in SWAP_CLASSES[start:] + SWAP_CLASSES[:start] if c != here][:3]
        for c in picks:
            yield "class swap", q[:m.start()] + c + q[m.end():]


def inside_string(q, pos):
    return q[:pos].count("'") % 2 == 1


# ------------------------------------------------------------------------------- outcomes
def runner_outcome(r):
    if r.get("syntaxErrors"):
        return "ERROR"
    if r.get("error") and "validation" not in r and "result" not in r:
        return "ERROR"  # AQL itself failed on the query (e.g. a ClassCastException in its parser)
    worst = "OK"
    for v in r.get("validation") or []:
        if v.startswith("ERROR") or "not found" in v or "Couldn't find" in v:
            return "ERROR"
        if v.startswith("WARNING"):
            worst = "WARNING"
    return worst


def checker_outcome(r):
    worst = "OK"
    for d in r["diagnostics"]:
        if d["source"] == "trap":
            continue
        if d["severity"] == "ERROR" or "not found" in d["message"] or "Couldn't find" in d["message"]:
            return "ERROR"
        if d["severity"] == "WARNING":
            worst = "WARNING"
    return worst


def lines(msg):
    """Lines of a message, without the wrappers whose inner lines AQL orders as its sets do."""
    out = set()
    wrapped = "(Nothing(" in msg
    for x in msg.split("\n"):
        x = re.sub(r" \(x\d+\)$", "", x)
        x = re.sub(r"^Empty collection: ", "", x)
        x = re.sub(r"^Couldn't find the '\w+\(Nothing\(", "", x)
        x = re.sub(r"\)(,[\w.=]+)*\)' service$", "", x) if wrapped else x
        if x:
            out.add(x)
    return out


def runner_messages(r):
    """Message lines of the runner's syntax errors and validation (severity removed)."""
    out = {re.sub(r" \(x\d+\)$", "", v) for v in (r.get("syntaxErrors") or [])}
    if out:
        return out  # after a syntax error AQL's recovery adds its own follow-up messages
    for v in (r.get("validation") or []):
        out |= lines(re.sub(r"^(ERROR|WARNING|INFO): ", "", v))
    # AQL prints a {a | b} type literal set as Java objects (EClassImpl@…): not comparable
    return {x for x in out if "Impl@" not in x}


def checker_messages(r):
    out = set()
    syntax = [d for d in r["diagnostics"] if d["source"] == "syntax"]
    for d in syntax or r["diagnostics"]:
        if d["source"] != "trap":
            out |= lines(d["message"])
    return out


def self_types(expr):
    """Static type of the single element given by a recipe's self expression."""
    checker = aql_check.Checker("aql", {"self": {("EC", ROOT_TYPE)}})
    ast, diags = aqlparse.parse(expr)
    if ast is None:
        return None
    types = checker.check(ast, dict(checker.base_vars))
    out = {checker.elem(t) for t in types if t[0] != "Nothing"}
    out = {t for t in out if t[0] != "Nothing"}
    return out or None


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--model", required=True)
    ap.add_argument("--no-mutations", action="store_true")
    ap.add_argument("--show", action="store_true")
    ap.add_argument("--write-expected", action="store_true",
                    help="save the runner's outcomes and messages for the cases (tests/aql-check-expected.json)")
    args = ap.parse_args()

    # (origin, query, self expression or None)
    queries = []
    for f in doc_files():
        if os.path.basename(f) == "capella-recipes.md":
            continue
        for n, e in blocks(f, "aql"):
            queries.append((f"{os.path.relpath(f, ROOT)}:{n}", e, None, "example"))
    for r in check_recipes.parse(check_recipes.RECIPES):
        if r["query"] and r["test"]:
            queries.append((r["id"], check_recipes.strip_prefix(r["query"]), r["test"].get("self"), "recipe"))
    cases = os.path.join(ROOT, "tests", "aql-check-cases.aql")
    with open(cases, encoding="utf-8") as fh:
        for n, line in enumerate(fh, 1):
            if line.strip() and not line.lstrip().startswith("#"):
                queries.append((f"tests/aql-check-cases.aql:{n}", line.strip(), None, "case"))
    if not args.no_mutations:
        seen = {q for _, q, _, _ in queries}
        for origin, q, s, kind in list(queries):
            if kind == "case":
                continue
            for mk, mq in mutations(q):
                if mq not in seen:
                    seen.add(mq)
                    queries.append((f"{origin} [{mk}]", mq, s, "mutation"))

    # self elements for the runner (ids) and for the checker (types)
    selves = sorted({s for _, _, s, _ in queries if s})
    ids, stypes = {}, {}
    for expr, res in zip(selves, check_recipes.run(args.model, None, [f"({e}).id" for e in selves])):
        v = res.get("result")
        v = v[0] if isinstance(v, list) and len(v) == 1 else v
        ids[expr] = v if isinstance(v, str) else None
        stypes[expr] = self_types(expr)
    groups = {}
    for item in queries:
        s = item[2]
        if s and (ids.get(s) is None or stypes.get(s) is None):
            print(f"skipped {item[0]}: no single self element for {s}")
            continue
        groups.setdefault(s, []).append(item)

    disagreements, counts, expected, msg_diff = [], {}, [], []
    for s, items in groups.items():
        variables = {"self": stypes[s] if s else {("EC", ROOT_TYPE)}}
        results = check_recipes.run(args.model, ids[s] if s else None, [q for _, q, _, _ in items])
        for (origin, q, _, kind), rr in zip(items, results):
            cr = aql_check.check_expression(q, "aql", variables)
            a, b = runner_outcome(rr), checker_outcome(cr)
            c = counts.setdefault(kind, [0, 0])
            c[0] += 1
            if a != b:
                c[1] += 1
                disagreements.append((origin, q, a, b, rr, cr))
            rm, cm = runner_messages(rr), checker_messages(cr)
            if kind == "case":
                expected.append({"expression": q, "outcome": a, "messages": sorted(rm)})
            # a syntax error: AQL's error recovery adds its own messages, one in common is enough
            same = (rm & cm) if rr.get("syntaxErrors") else rm <= cm
            if a == b and not same:
                msg_diff.append((origin, q, sorted(rm - cm), sorted(cm - rm)))

    # documented mistakes must be reported (a trap counts)
    unreported = []
    for f in doc_files():
        for n, e in blocks(f, "aql-wrong"):
            cr = aql_check.check_expression(e, "interpreter", {"self": {("EC", ROOT_TYPE)}})
            if not any(d["severity"] in ("ERROR", "WARNING") for d in cr["diagnostics"]):
                unreported.append(f"{os.path.relpath(f, ROOT)}:{n}: {e}")

    for origin, q, a, b, rr, cr in disagreements:
        print(f"DIFF {origin}: runner {a}, checker {b}\n  {q}")
        if args.show:
            for v in (rr.get("syntaxErrors") or []) + (rr.get("validation") or []):
                print("    runner : " + v.replace("\n", " | "))
            for d in cr["diagnostics"]:
                print(f"    checker: {d['severity']} {d['message']}".replace("\n", " | "))
    for origin, q, missing, extra in msg_diff:
        print(f"MESSAGES {origin}: {q}\n    runner only : {missing}\n    checker only: {extra}")
    if args.write_expected:
        path = os.path.join(ROOT, "tests", "aql-check-expected.json")
        with open(path, "w", encoding="utf-8") as fh:
            json.dump({"model": os.path.basename(args.model), "self": ROOT_TYPE, "cases": expected}, fh,
                      indent=1, ensure_ascii=False)
            fh.write("\n")
        print(f"wrote {os.path.relpath(path, ROOT)} ({len(expected)} cases)")
    for u in unreported:
        print(f"UNREPORTED mistake {u}")
    total = sum(c[0] for c in counts.values())
    print(", ".join(f"{k}: {c[0]} ({c[1]} differing)" for k, c in counts.items()))
    print(f"{total} queries compared, {len(disagreements)} differing; "
          f"{len(unreported)} documented mistake(s) unreported")
    if msg_diff:
        print(f"{len(msg_diff)} case(s) with the same outcome but other messages")
    return 1 if disagreements or unreported or msg_diff else 0


if __name__ == "__main__":
    sys.exit(main())
