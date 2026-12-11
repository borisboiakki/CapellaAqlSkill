#!/usr/bin/env python3
"""Build data/ecore.json: the classes of Ecore itself, in the format of data/metamodel.json (maintainers).

AQL types `eClass()` as `ecore::EClass`, and AQL's type inference of `eContainer()`, `eContents()`
or `eInverse()` includes Ecore classes such as `ecore::EAnnotation`. The static checker
(aql_check.py) needs their features. They come from model/Ecore.ecore in the EMF jar the offline
runner downloads (org.eclipse.emf.ecore, see scripts/aql_runner.py).

Usage: build_ecore_index.py ECORE_JAR_OR_FILE [-o OUT]
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import build_metamodel_index as bmi  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("source", type=Path, help="org.eclipse.emf.ecore-*.jar or Ecore.ecore")
    ap.add_argument("-o", "--output", type=Path, default=ROOT / "data" / "ecore.json")
    args = ap.parse_args()

    with tempfile.TemporaryDirectory() as tmp:
        ecore = args.source
        if ecore.suffix == ".jar":
            with zipfile.ZipFile(ecore) as z:
                z.extract("model/Ecore.ecore", tmp)
            ecore = Path(tmp) / "model" / "Ecore.ecore"
        b = bmi.Builder(Path(tmp))
        tree = bmi.ET.parse(ecore)
        pkg = tree.getroot()
        b.files[ecore.name] = pkg
        b.file_pkg[ecore.name] = pkg.get("name")
        b.parse_package(pkg, ecore.name, parent=None)
        b.add_subtypes()

    # every class is an EObject: make that explicit, as EMF does at run time
    for q, c in b.classifiers.items():
        if c["kind"] == "class" and not c["superTypes"] and q != "ecore::EObject":
            c["superTypes"] = ["ecore::EObject"]
    b.add_subtypes()
    out = {"source": f"EMF {args.source.name}", "packages": b.packages,
           "classifiers": dict(sorted(b.classifiers.items()))}
    args.output.write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    n = sum(1 for c in b.classifiers.values() if c["kind"] == "class")
    print(f"{args.output}: {n} classes, {len(b.classifiers) - n} data types")


if __name__ == "__main__":
    main()
