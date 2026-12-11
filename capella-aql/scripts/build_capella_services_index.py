#!/usr/bin/env python3
"""Build data/capella-services.json: the Java services Capella's diagram definitions declare (maintainers).

Capella's viewpoint descriptions (`*.odesign`) declare Java service classes (`ownedJavaExtensions`).
In a Capella session, AQL expressions of the Interpreter view, title blocks and diagram definitions
can call any public method of these classes (and of their superclasses) whose first parameter is the
receiver: `self.isActor()` calls `CsServices.isActor(EObject)`. They do not exist in M2Doc.

The index lists, per service name, each signature: receiver type, parameter types and the
declaring class (simple Java type names, as in the source).

Usage: build_capella_services_index.py CAPELLA_SRC [--sirius-standard-services FILE] [-o OUT]
  CAPELLA_SRC   a checkout of https://github.com/eclipse-capella/capella (tag v7.1.1)
  --sirius-standard-services
                StandardServices.java of Sirius (declared by Capella's odesign files too), e.g.
                https://raw.githubusercontent.com/eclipse-sirius/sirius-desktop/v7.4.16/plugins/
                org.eclipse.sirius.common/src/org/eclipse/sirius/common/tools/api/interpreter/StandardServices.java
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "capella-services.json"

COMMENT = re.compile(r"/\*.*?\*/|//[^\n]*", re.S)
STRING = re.compile(r'"(?:\\.|[^"\\])*"')
METHOD = re.compile(
    r"\bpublic\s+((?:(?:static|final|synchronized|abstract)\s+)*)(<[^>{};()]*>\s+)?"
    r"([\w.$]+(?:\s*<[^{};()]*?>)?(?:\s*\[\s*\])*)\s+(\w+)\s*\(([^)]*)\)\s*(?:throws\s+[\w.,\s]+)?\{")
CLASS = re.compile(r"\bclass\s+(\w+)\s*(?:<[^{]*?>)?\s*(?:extends\s+([\w.]+))?")


def strip_generics(t: str) -> str:
    depth, out = 0, []
    for ch in t:
        if ch == "<":
            depth += 1
        elif ch == ">":
            depth -= 1
        elif depth == 0:
            out.append(ch)
    return re.sub(r"\s+", "", "".join(out)).split(".")[-1]


def split_params(params: str) -> list[str]:
    parts, depth, cur = [], 0, []
    for ch in params:
        if ch == "<":
            depth += 1
        elif ch == ">":
            depth -= 1
        if ch == "," and depth == 0:
            parts.append("".join(cur))
            cur = []
        else:
            cur.append(ch)
    if "".join(cur).strip():
        parts.append("".join(cur))
    types = []
    for p in parts:
        p = re.sub(r"@\w+(\([^)]*\))?", "", p).replace("final ", "").strip()
        p = p.rsplit(None, 1)[0] if " " in p else p  # drop the parameter name
        types.append(strip_generics(p).replace("...", "[]"))
    return types


def parse(path: Path) -> tuple[str | None, list[dict]]:
    text = STRING.sub('""', COMMENT.sub("", path.read_text(encoding="utf-8", errors="replace")))
    m = CLASS.search(text)
    superclass = m.group(2) if m else None
    methods = []
    for mm in METHOD.finditer(text):
        name, params = mm.group(4), split_params(mm.group(5))
        if not params or name[0].isupper():  # no receiver, or a constructor
            continue
        methods.append({"name": name, "receiver": params[0], "params": params[1:],
                        "returns": strip_generics(mm.group(3)), "static": "static" in mm.group(1)})
    return superclass, methods


def find_source(src: Path, qualified: str) -> Path | None:
    rel = qualified.replace(".", "/") + ".java"
    hits = [p for p in src.glob(f"**/src/{rel}")]
    return hits[0] if hits else None


def resolve_super(src: Path, cls_file: Path, simple: str) -> Path | None:
    text = cls_file.read_text(encoding="utf-8", errors="replace")
    m = re.search(rf"^import\s+([\w.]+\.{re.escape(simple)})\s*;", text, re.M)
    if m:
        return find_source(src, m.group(1))
    same = cls_file.with_name(simple + ".java")
    return same if same.exists() else None


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("capella_src", type=Path)
    ap.add_argument("--sirius-standard-services", type=Path)
    ap.add_argument("-o", "--output", type=Path, default=OUT)
    args = ap.parse_args()
    src = args.capella_src

    declared: dict[str, list[str]] = {}
    for odesign in sorted(src.glob("**/*.odesign")):
        if "/tests/" in str(odesign):
            continue
        for q in re.findall(r'qualifiedClassName="([^"]+)"', odesign.read_text(encoding="utf-8", errors="replace")):
            declared.setdefault(q, []).append(odesign.name)

    services: dict[str, list[dict]] = {}
    classes = {}
    for q in sorted(declared):
        path = find_source(src, q)
        if path is None and q.endswith(".StandardServices") and args.sirius_standard_services:
            path = args.sirius_standard_services
        if path is None:
            classes[q] = {"odesign": sorted(set(declared[q])), "source": None}
            continue
        chain, seen = [], set()
        while path is not None and path not in seen:
            seen.add(path)
            superclass, methods = parse(path)
            chain.append((path.stem, methods))
            path = resolve_super(src, path, superclass.split(".")[-1]) if superclass else None
        classes[q] = {"odesign": sorted(set(declared[q])), "source": "found",
                      "superclasses": [c for c, _ in chain[1:]]}
        for cls_name, methods in chain:
            for m in methods:
                sig = {"receiver": m["receiver"], "params": m["params"], "returns": m["returns"],
                       "class": cls_name}
                lst = services.setdefault(m["name"], [])
                if sig not in lst:
                    lst.append(sig)

    try:
        tag = subprocess.run(["git", "-C", str(src), "describe", "--tags"], capture_output=True,
                             text=True).stdout.strip() or None
    except OSError:
        tag = None
    data = {"source": "eclipse-capella/capella " + (tag or "?"),
            "note": "public methods (first parameter = receiver) of the Java classes declared by Capella's "
                    "viewpoint descriptions; available in Sirius contexts (Interpreter, title blocks, "
                    "diagram definitions), not in M2Doc",
            "classes": classes,
            "services": dict(sorted(services.items()))}
    args.output.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    n = sum(len(v) for v in services.values())
    print(f"{args.output}: {len(declared)} classes, {len(services)} service names, {n} signatures")


if __name__ == "__main__":
    main()
