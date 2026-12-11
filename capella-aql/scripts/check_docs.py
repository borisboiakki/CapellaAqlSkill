#!/usr/bin/env python3
"""Check that every metamodel name quoted in the hand-written references exists.

Scans `code spans` and fenced code in markdown files and reports:
  - `pkg::Class` or `pkg::Enum::LITERAL` that is not in the index
  - `.feature` navigations (and bare camelCase names in code spans) that no class declares

Generated files (references/metamodel/ and the GENERATED references) are skipped. Quoted string
literals ('...') and spans holding Java package names (org.…) or URIs (http://…) are ignored. AQL
and M2Doc service names come from data/aql-services.json and data/m2doc-services.json.

A file can declare intentional unknown names (e.g. a misspelling used as a test) with an HTML
comment: <!-- check_docs: ignore .nam oWorld --> (the names as the report prints them).

Usage:
    python check_docs.py [FILE.md ...]     (default: hand-written references, verification checks, SKILL.md)
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from mm import load

ROOT = Path(__file__).resolve().parent.parent
QNAME = re.compile(r"\b([a-z]+)::([A-Z]\w*)(?:::([A-Z_][A-Z0-9_]*))?")
NAV = re.compile(r"\.([a-z]\w*)\b(?!\s*\()")      # .feature  (not .service( )
BARE = re.compile(r"^[a-z][a-zA-Z]*[A-Z]\w*$")     # camelCase identifier alone

# AQL keywords / services and common words that are not metamodel features.
NOT_FEATURES = {
    "self", "true", "false", "null", "let", "in", "if", "then", "else", "endif", "and", "or", "not",
    "xor", "implies", "md", "py", "json", "capella", "aird", "ecore", "html", "allInstances",
    "eAllContents", "eContents", "eContainer", "eClass", "eInverse", "oclIsKindOf", "oclIsTypeOf",
    "oclAsType", "filter", "select", "reject", "collect", "closure", "size", "isEmpty", "notEmpty",
    "first", "last", "asSet", "asSequence", "sortedBy", "exists", "forAll", "any", "includes",
    "excludes", "toString", "toUpper", "toLower", "contains", "startsWith", "endsWith", "union",
    "flatten", "sep", "getLabel", "getFullLabel", "hasUnnamedLabel", "destroy", "eGet", "isUnique",
    "lookup", "path", "refs", "search", "subtypes", "feature", "class", "enum", "packages", "target",
    "eContainerOrSelf", "matches", "replaceAll", "substring", "trim", "concat", "count", "sum",
    "indexOf", "at", "reverse", "including", "excluding", "dropRight", "drop", "insertAt",
    # Sirius variables and view features (contexts.md)
    "view", "diagram", "container", "containerView", "sourceView", "targetView", "element",
    "elementView", "sourceNode", "targetNode", "activatedFilters", "selection",
    # file extensions and placeholders
    "g4", "docx", "genconf", "odesign", "aql", "f", "x", "xs", "op",
}

# generated references: their names come from upstream documentation, not from this skill
GENERATED = {"aql-services-reference.md", "m2doc-services.md", "semantic-browser-queries.md"}


def service_names() -> set[str]:
    names = set()
    aql = json.loads((ROOT / "data" / "aql-services.json").read_text(encoding="utf-8"))
    for services in aql["classes"].values():
        names |= {s["name"] for s in services}
    m2doc = ROOT / "data" / "m2doc-services.json"
    if m2doc.exists():
        for g in json.loads(m2doc.read_text(encoding="utf-8"))["groups"]:
            for s in g["services"]:
                m = re.search(r"\.(\w+)\(", s["signature"])
                if m:
                    names.add(m.group(1))
    return names


def known_features(mm) -> set[str]:
    names = {f["name"] for c in mm.classifiers.values() for f in c.get("features", [])}
    names |= {o["name"] for c in mm.classifiers.values() for o in c.get("operations", [])}
    return names


def check(path: Path, mm, feats: set[str]) -> list[str]:
    text = path.read_text(encoding="utf-8")
    spans = re.findall(r"```.*?```", text, flags=re.S) + re.findall(r"`([^`\n]+)`", text)
    problems = []
    ignored = {n for m in re.finditer(r"<!--\s*check_docs:\s*ignore\s+(.*?)-->", text)
               for n in m.group(1).split()}
    for span in spans:
        if re.search(r"\borg\.[a-z]|https?://", span):  # Java packages, namespaces, URIs: not AQL
            continue
        span = re.sub(r"'(?:[^'\\\n]|\\.)*'", "''", span)  # string literals
        for pkg, cls, lit in QNAME.findall(span):
            if pkg not in mm.packages:  # placeholder such as package::Class
                continue
            q = f"{pkg}::{cls}"
            c = mm.classifiers.get(q)
            if c is None:
                problems.append(f"unknown type {q}")
            elif lit and lit not in c.get("literals", []):
                problems.append(f"unknown literal {q}::{lit}")
        for name in NAV.findall(span):
            if name not in feats and name not in NOT_FEATURES:
                problems.append(f"unknown feature .{name}")
        s = span.strip()
        if BARE.match(s) and s not in feats and s not in NOT_FEATURES:
            problems.append(f"unknown feature {s}")
    return sorted(p for p in set(problems) if p.split()[-1] not in ignored)


def main() -> None:
    mm = load()
    feats = known_features(mm) | service_names()
    files = [Path(p) for p in sys.argv[1:]] or \
        sorted((ROOT / "references").glob("*.md")) + sorted((ROOT / "verification").glob("*.md")) \
        + [ROOT / "SKILL.md"]
    bad = 0
    for f in files:
        if not f.exists() or "metamodel" in f.parent.name or f.name in GENERATED:
            continue
        probs = check(f, mm, feats)
        bad += len(probs)
        print(f"{f.relative_to(ROOT) if f.is_relative_to(ROOT) else f}: "
              + ("OK" if not probs else f"{len(probs)} problem(s)"))
        for p in probs:
            print(f"   {p}")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
