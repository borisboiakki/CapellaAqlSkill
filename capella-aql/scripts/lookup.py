#!/usr/bin/env python3
"""Look up Capella metamodel types and features for writing AQL queries.

Never guess a type or feature name: check it here first.

Commands:
  class NAME            full description of a class: supertypes, subtypes,
                        every feature (own + inherited) with its owner
  search REGEX          classes, features and enum literals whose name matches
  feature NAME          which classes declare a feature with that name
  subtypes NAME         all (concrete) subtypes of a class
  refs FROM TO          features of FROM that can lead to TO elements
  path FROM TO          navigation chains (up to --depth steps) from FROM to TO
  enum NAME             literals of an enumeration
  packages              the AQL package prefixes and what they hold

NAME may be qualified (la::LogicalComponent) or simple (LogicalComponent).
Add --json for machine-readable output.

Examples:
  python lookup.py class LogicalComponent
  python lookup.py search 'Exchange$'
  python lookup.py path la::LogicalComponent fa::FunctionalExchange
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import deque

from mm import Metamodel, fmt_feature, load


def one(mm: Metamodel, name: str) -> str:
    hits = mm.resolve(name)
    if not hits:
        near = [q for q in mm.classifiers if name.split("::")[-1].lower() in q.lower()][:15]
        sys.exit(f"Unknown type {name!r}." + (f" Close matches: {', '.join(near)}" if near else ""))
    if len(hits) > 1:
        sys.exit(f"Ambiguous type {name!r}: {', '.join(hits)}. Qualify it with the package.")
    return hits[0]


def cmd_class(mm: Metamodel, a) -> object:
    q = one(mm, a.name)
    c = mm.get(q)
    if c["kind"] == "enum":
        return cmd_enum(mm, a)
    feats = mm.all_features(q)
    if a.json:
        return {"type": q, **{k: v for k, v in c.items() if k != "features"},
                "allSuperTypes": mm.all_supertypes(q),
                "concreteSubTypes": mm.concrete_subtypes(q, include_self=False),
                "features": [dict(f, owner=o) for o, f in feats],
                "operations": [dict(o, owner=ow) for ow, o in mm.all_operations(q)]}
    lines = [f"{q}{' (abstract)' if c.get('abstract') else ''}"
             + (f"   [UI label: {c['label']}]" if c.get("label") else "")]
    if c.get("description"):
        lines.append(f"  {c['description']}")
    lines.append(f"  supertypes: {' > '.join(mm.all_supertypes(q)) or '-'}")
    subs = mm.concrete_subtypes(q, include_self=False)
    if subs:
        lines.append(f"  concrete subtypes: {', '.join(subs)}")
    own = [(o, f) for o, f in feats if o == q]
    inherited = [(o, f) for o, f in feats if o != q]
    lines.append(f"\n  own features ({len(own)}):")
    lines += [f"    {fmt_feature(f, long=not a.short)}" for _, f in own] or ["    -"]
    lines.append(f"\n  inherited features ({len(inherited)}):")
    if a.short:
        by_owner: dict[str, list[str]] = {}
        for o, f in inherited:
            by_owner.setdefault(o, []).append(f["name"])
        lines += [f"    {o}: {', '.join(n)}" for o, n in by_owner.items()]
    else:
        lines += [f"    {fmt_feature(f, owner=o, long=False)}" for o, f in inherited]
    ops = mm.all_operations(q)
    if ops:
        lines.append("\n  operations (callable in AQL):")
        lines += [f"    {o['name']}({', '.join(p['name'] for p in o['parameters'])}) : {o['type']}  <- {ow}"
                  for ow, o in ops]
    return "\n".join(lines)


def cmd_search(mm: Metamodel, a) -> object:
    try:
        rx = re.compile(a.pattern, re.I)
    except re.error as e:
        sys.exit(f"Invalid regular expression {a.pattern!r}: {e}")
    classes = [q for q, c in mm.classifiers.items()
               if rx.search(c["name"]) or rx.search(c.get("label", ""))]
    feats = [(q, f) for q, c in mm.classifiers.items() for f in c.get("features", [])
             if rx.search(f["name"])]
    lits = [(q, l) for q, c in mm.classifiers.items() for l in c.get("literals", []) if rx.search(l)]
    if a.json:
        return {"classes": classes, "features": [dict(f, owner=q) for q, f in feats],
                "literals": [{"enum": q, "literal": l} for q, l in lits]}
    out = [f"classes ({len(classes)}):"]
    out += [f"  {q}{' (abstract)' if mm.get(q).get('abstract') else ''}" for q in classes]
    out.append(f"features ({len(feats)}):")
    out += [f"  {q}.{fmt_feature(f, long=False)}" for q, f in feats]
    if lits:
        out.append(f"enum literals ({len(lits)}):")
        out += [f"  {q}::{l}" for q, l in lits]
    return "\n".join(out)


def cmd_feature(mm: Metamodel, a) -> object:
    decl = mm.declaring_classes(a.name)
    if not decl:
        near = sorted({f["name"] for c in mm.classifiers.values() for f in c.get("features", [])
                       if a.name.lower() in f["name"].lower()})[:20]
        sys.exit(f"No feature named {a.name!r}." + (f" Close: {', '.join(near)}" if near else ""))
    if a.json:
        return [dict(f, owner=q, concreteClasses=mm.concrete_subtypes(q)) for q, f in decl]
    out = []
    for q, f in decl:
        out.append(f"{q}.{fmt_feature(f)}")
        out.append(f"      available on: {', '.join(mm.concrete_subtypes(q)) or '(no concrete class)'}")
    return "\n".join(out)


def cmd_subtypes(mm: Metamodel, a) -> object:
    q = one(mm, a.name)
    subs = mm.all_subtypes(q)
    if a.json:
        return {"type": q, "subTypes": subs, "concrete": mm.concrete_subtypes(q)}
    return "\n".join(f"{s}{' (abstract)' if mm.get(s).get('abstract') else ''}" for s in subs) or "(none)"


def compat(mm: Metamodel, ftype: str, target: str) -> str | None:
    """'exact' if every value is a target, 'filter' if only some can be."""
    if not mm.is_class(ftype):
        return None
    if mm.conforms(ftype, target):
        return "exact"
    if mm.conforms(target, ftype) or any(mm.conforms(s, target) for s in mm.all_subtypes(ftype)):
        return "filter"
    return None


def cmd_refs(mm: Metamodel, a) -> object:
    src, dst = one(mm, a.source), one(mm, a.target)
    res = []
    for o, f in mm.all_features(src):
        if f["kind"] == "reference":
            k = compat(mm, f["type"], dst)
            if k:
                res.append((k, o, f))
    if a.json:
        return [dict(f, owner=o, match=k) for k, o, f in res]
    out = [f"references from {src} reaching {dst}:"]
    for k, o, f in res:
        hint = "" if k == "exact" else f"   -> needs ->filter({dst})"
        out.append(f"  .{fmt_feature(f, owner=o, long=False)}{hint}")
    return "\n".join(out if res else out + ["  (none: try `path`)"])


# Types so general that going through them says nothing useful about the path.
GENERIC = {
    "modellingcore::ModelElement", "modellingcore::AbstractNamedElement",
    "modellingcore::TraceableElement", "modellingcore::AbstractType",
    "modellingcore::AbstractTypedElement", "modellingcore::AbstractTrace",
    "capellacore::CapellaElement", "capellacore::NamedElement", "capellacore::Type",
    "emde::ElementExtension", "emde::ExtensibleElement",
}


def cmd_path(mm: Metamodel, a) -> object:
    src, dst = one(mm, a.source), one(mm, a.target)
    results: list[tuple[list[tuple[str, dict]], str]] = []
    queue = deque([(src, [])])
    seen: set[str] = {src}  # BFS: the first visit of a type is the shortest
    while queue:
        cur, chain = queue.popleft()
        if len(chain) >= a.depth:
            continue
        for _, f in mm.all_features(cur):
            if f["kind"] != "reference" or not mm.is_class(f["type"]):
                continue
            new_chain = chain + [(cur, f)]
            k = compat(mm, f["type"], dst)
            if k == "exact" or (k == "filter" and f["type"] not in GENERIC):
                results.append((new_chain, k))
                if k == "exact":
                    continue
            nxt = f["type"]
            if nxt not in seen and nxt not in GENERIC:
                seen.add(nxt)
                queue.append((nxt, new_chain))
    # Paths whose type is exactly right first, then those that only *may*
    # reach the target (a ->filter is needed); shortest first in each group.
    results.sort(key=lambda r: (r[1] != "exact", len(r[0])))
    results = results[: a.limit]
    rows = []
    for chain, k in results:
        expr = "self" + "".join(f".{f['name']}" for _, f in chain)
        if k == "filter":
            expr += f"->filter({dst})"
        rows.append({"aql": expr, "match": k,
                     "steps": [f"{c}.{f['name']}:{f['type']}" for c, f in chain],
                     "derivedSteps": [f["name"] for _, f in chain if f.get("derived")]})
    if a.json:
        return rows
    out = [f"navigation from {src} to {dst} (max {a.depth} steps):",
           "  [exact] every value has the target type; [maybe] only some values can, so ->filter is needed.",
           "  Neither says the path MEANS what was asked (owned* = stored in, not connected to):",
           "  read each step's description with `lookup.py class` before using a path."]
    for r in rows:
        out.append(f"  [{'exact' if r['match'] == 'exact' else 'maybe'}] {r['aql']}")
        out.append(f"      via {' / '.join(r['steps'])}")
    if not rows:
        out.append("  (none found: raise --depth, or go through a common container with eAllContents)")
    return "\n".join(out)


def cmd_enum(mm: Metamodel, a) -> object:
    q = one(mm, a.name)
    c = mm.get(q)
    if c["kind"] != "enum":
        sys.exit(f"{q} is not an enumeration")
    if a.json:
        return {"type": q, "literals": c["literals"]}
    return f"{q}: " + ", ".join(c["literals"]) + \
        f"\n  AQL literal syntax: {q}::{c['literals'][0]}"


def cmd_packages(mm: Metamodel, a) -> object:
    rows = {p: {"classes": sum(1 for c in mm.classifiers.values() if c["package"] == p), **d}
            for p, d in mm.packages.items()}
    if a.json:
        return rows
    return "\n".join(f"{p:16} {r['classes']:4} types  {r.get('nsURI') or ''}" for p, r in rows.items())


def main() -> None:
    # --json and --index are accepted before or after the command.
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--json", action="store_true", default=argparse.SUPPRESS,
                        help="machine-readable output")
    common.add_argument("--index", default=argparse.SUPPRESS,
                        help="path to metamodel.json (default: ../data/metamodel.json)")
    ap = argparse.ArgumentParser(description=__doc__, parents=[common],
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.set_defaults(json=False, index=None)
    sp = ap.add_subparsers(dest="cmd", required=True)

    def sub(name: str):
        return sp.add_parser(name, parents=[common])
    p = sub("class"); p.add_argument("name"); p.add_argument("--short", action="store_true")
    p = sub("search"); p.add_argument("pattern")
    p = sub("feature"); p.add_argument("name")
    p = sub("subtypes"); p.add_argument("name")
    p = sub("refs"); p.add_argument("source"); p.add_argument("target")
    p = sub("path"); p.add_argument("source"); p.add_argument("target")
    p.add_argument("--depth", type=int, default=3); p.add_argument("--limit", type=int, default=15)
    p = sub("enum"); p.add_argument("name")
    sub("packages")
    a = ap.parse_args()
    mm = load(a.index)
    fn = globals()[f"cmd_{a.cmd}"]
    res = fn(mm, a)
    print(json.dumps(res, indent=1) if a.json and not isinstance(res, str) else res)


if __name__ == "__main__":
    main()
