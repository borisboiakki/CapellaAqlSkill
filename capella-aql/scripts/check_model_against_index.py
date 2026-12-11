#!/usr/bin/env python3
"""Check the metamodel index against a real .capella model file.

Every element type and every attribute / child-element name found in the
model must exist in data/metamodel.json (with inheritance). This proves the
index uses the same names that Capella stores, which are the names AQL uses.

Usage:
    python check_model_against_index.py MODEL.capella [--stats]

--stats also prints how many instances of each type the model holds (handy
for picking realistic test queries on the IFE sample).
"""
from __future__ import annotations

import argparse
import re
import sys
import xml.etree.ElementTree as ET
from collections import Counter

from mm import load

XSI_TYPE = "{http://www.w3.org/2001/XMLSchema-instance}type"
IGNORED_ATTRS = {"id", "href"}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("model")
    ap.add_argument("--stats", action="store_true")
    a = ap.parse_args()
    mm = load()
    uri_to_pkg = {d["nsURI"]: p for p, d in mm.packages.items() if d.get("nsURI")}

    # xmlns prefix -> nsURI, read from the raw file (ElementTree drops prefixes)
    raw = open(a.model, encoding="utf-8").read()
    prefix_uri = dict(re.findall(r'xmlns:([\w.\-]+)="([^"]+)"', raw[:20000]))

    def qtype(xsi: str) -> str | None:
        prefix, name = xsi.split(":", 1)
        pkg = uri_to_pkg.get(prefix_uri.get(prefix, ""))
        return f"{pkg}::{name}" if pkg else None

    tree = ET.parse(a.model)
    counts: Counter[str] = Counter()
    errors: Counter[str] = Counter()
    foreign: Counter[str] = Counter()

    def visit(el: ET.Element, etype: str | None) -> None:
        if etype is None:
            return
        if etype not in mm.classifiers:
            errors[f"unknown type {etype}"] += 1
            return
        counts[etype] += 1
        names = {f["name"] for _, f in mm.all_features(etype)}
        for attr in el.attrib:
            if attr.startswith("{") or attr in IGNORED_ATTRS:
                continue
            if attr not in names:
                errors[f"{etype}: no feature '{attr}'"] += 1
        for child in el:
            tag = child.tag.split("}")[-1]
            if tag not in names:
                errors[f"{etype}: no feature '{tag}'"] += 1
                continue
            owner_feat = mm.feature(etype, tag)[1]
            if owner_feat["kind"] == "attribute":
                continue  # many-valued attribute written as child elements
            xsi = child.get(XSI_TYPE)
            if xsi:
                ct = qtype(xsi)
                if ct is None:
                    foreign[xsi.split(":")[0]] += 1  # extension metamodel (e.g. a viewpoint)
                    continue
            else:
                ct = owner_feat["type"]
            visit(child, ct)

    root = tree.getroot()
    # The root is written <prefix:Type ...>, so its namespace gives the package.
    uri, name = root.tag[1:].split("}")
    rtype = f"{uri_to_pkg.get(uri)}::{name}"
    visit(root, rtype)

    total = sum(counts.values())
    print(f"model elements checked: {total} of {len(counts)} distinct types")
    if foreign:
        print("elements from extension metamodels (not checked):", dict(foreign))
    if errors:
        print(f"MISMATCHES ({sum(errors.values())}):")
        for k, v in errors.most_common():
            print(f"  {v:5}  {k}")
    else:
        print("OK: every type and feature name in the model exists in the index")
    if a.stats:
        print("\ninstances per type:")
        for t, n in counts.most_common():
            print(f"  {n:6}  {t}")
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()
