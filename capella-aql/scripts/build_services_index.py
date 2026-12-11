#!/usr/bin/env python3
"""Build the AQL standard-library index from the AQL Java sources.

The official AQL documentation is generated from @Documentation annotations
on the service classes; this script reads the same annotations, so the
result matches the AQL version Capella actually ships.

Capella 7.0 / 7.1 run on Sirius 7.4, which uses AQL 7.0.0 from the
Acceleo 3.7.15 release (target platform R202402190857):
    git clone --depth 1 --branch 3.7.15 https://github.com/eclipse-acceleo/acceleo

Usage:
    python build_services_index.py <acceleo-checkout> [-o data/aql-services.json] [--md references/aql-services-reference.md]
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
from pathlib import Path

SERVICES_DIR = "query/plugins/org.eclipse.acceleo.query/src/org/eclipse/acceleo/query/services"
MANIFEST = "query/plugins/org.eclipse.acceleo.query/META-INF/MANIFEST.MF"
SKILL = Path(__file__).resolve().parent.parent

# Upstream @Example results that contradict the implementation (checked with the offline runner
# on AQL 7.0.0). (service, expression) -> (corrected result, reason) or
# (corrected expression, corrected result, reason).
EXAMPLE_FIXES = {
    ("substring", "'HelloWorld'.substring(5)"): (
        "'oWorld'",
        "corrected: upstream documentation says 'World', but the code is 1-based "
        "(self.substring(lower - 1)), so index 5 is the letter o"),
    ("oclAsType", "anEPackage.oclAsType(ecore::EClass)"): (
        "an evaluation error (null)",
        "corrected: upstream documentation says the type is ignored, but AQL 7.0.0 fails "
        "with \"cannot be cast\" for an incompatible type"),
    ("replaceAll", "'TestTest'.replace('.st', 'erminated')"): (
        "'TestTest'.replaceAll('.st', 'erminated')", "'TerminatedTerminated'",
        "corrected: upstream example calls replace, which changes the first match only"),
    ("closure", "Sequence{eCls}->closure(e | e.eContainer())"): (
        "OrderedSet{eCls, subEPkg, ePkg, rootEPkg}",
        "corrected: the result also contains the starting elements"),
    ("sum", "Sequence{1, 2, 3, 4}->sum()"): (
        "10 (a Long)",
        "corrected: the sum of integers is a Long, not a Real"),
}

# Upstream documentation fields that contradict the implementation.
# service name -> {field: corrected value}; a value of None removes the field.
SERVICE_FIXES = {
    "oclAsType": {"comment": "Corrected: upstream says the type is ignored; in AQL 7.0.0 an "
                             "incompatible type gives an evaluation error and a validation ERROR "
                             "\"Nothing will be left after calling oclAsType\"."},
    "sum": {"returns": "Number",
            "comment": "Returns a Long when all elements are integers, a Real (Double) otherwise. "
                       "A Long never equals an Integer literal and does not mix with + or <: "
                       "compare with a Long (x > 2.toLong()) or convert with toString().toInteger() "
                       "(see aql-syntax.md §4)."},
}


def java_string(expr: str) -> str:
    """Join Java string literals ("a" + "b"), unescaping \\" and \\n."""
    parts = re.findall(r'"((?:[^"\\]|\\.)*)"', expr)
    s = "".join(parts)
    return (s.replace('\\"', '"').replace("\\n", "\n").replace("\\t", "\t")
             .replace("\\'", "'").replace("\\\\", "\\"))


def fix_example(service: str, expression: str, result: str) -> dict:
    ex = {"expression": expression, "result": result}
    fix = EXAMPLE_FIXES.get((service, expression))
    if fix:
        if len(fix) == 3:
            ex["expression"], ex["result"], ex["correction"] = fix
        else:
            ex["result"], ex["correction"] = fix
    return ex


def balanced(text: str, start: int) -> int:
    """Index just after the parenthesis matching text[start] == '('."""
    depth, i, in_str = 0, start, False
    while i < len(text):
        c = text[i]
        if in_str:
            if c == "\\":
                i += 1
            elif c == '"':
                in_str = False
        elif c == '"':
            in_str = True
        elif c == "(":
            depth += 1
        elif c == ")":
            depth -= 1
            if depth == 0:
                return i + 1
        i += 1
    raise ValueError("unbalanced")


def field(block: str, name: str) -> str | None:
    m = re.search(rf'\b{name}\s*=\s*((?:"(?:[^"\\]|\\.)*"\s*\+?\s*)+)', block)
    return java_string(m.group(1)) if m else None


SIMPLE_TYPES = {
    "String": "String", "Integer": "Integer", "int": "Integer", "Long": "Integer", "Double": "Real",
    "Float": "Real", "Number": "Real", "Boolean": "Boolean", "boolean": "Boolean", "Object": "Object",
    "EObject": "EObject", "EClass": "type", "EClassifier": "type", "Set<EClass>": "types",
    "Comparable": "Comparable", "LambdaValue": "lambda",
}


def strip_type_params(jtype: str) -> str:
    """Drop a leading generic declaration such as <T> or <T extends Comparable<? super T>>."""
    jtype = jtype.strip()
    if not jtype.startswith("<"):
        return jtype
    depth = 0
    for i, c in enumerate(jtype):
        depth += (c == "<") - (c == ">")
        if depth == 0:
            return jtype[i + 1:].strip()
    return jtype


def simplify(jtype: str) -> str:
    jtype = re.sub(r"\s+", "", strip_type_params(jtype))
    jtype = re.sub(r"\?extends(\w+)", r"\1", jtype)
    if jtype in ("?", "T"):
        return "T"
    if jtype in SIMPLE_TYPES:
        return SIMPLE_TYPES[jtype]
    m = re.match(r"(List|Collection|Set|LinkedHashSet|Sequence|OrderedSet)<(.+)>$", jtype)
    if m:
        kind = {"List": "Sequence", "Collection": "Collection", "Set": "OrderedSet",
                "LinkedHashSet": "OrderedSet"}.get(m.group(1), m.group(1))
        inner = m.group(2)
        if kind == "OrderedSet" and inner in ("EClass", "EClassifier"):
            return "types"
        return f"{kind}({simplify(inner)})"
    return jtype


def parse_file(path: Path) -> list[dict]:
    text = path.read_text(encoding="utf-8")
    out = []
    for m in re.finditer(r"@Documentation\s*\(", text):
        end = balanced(text, m.end() - 1)
        block = text[m.start():end]
        sig = re.search(r"public\s+(?:static\s+)?(?:final\s+)?([\w<>,\s?\[\]]+?)\s+(\w+)\s*\(([^)]*)\)",
                        text[end:end + 2000])
        if not sig:
            continue
        ret, name, params_src = sig.groups()
        params = []
        for p in [p.strip() for p in params_src.split(",") if p.strip()]:
            p = re.sub(r"\bfinal\s+", "", p)
            ptype, pname = p.rsplit(None, 1)
            params.append({"name": pname, "type": simplify(ptype)})
        doc_params = {pm.group(1): java_string(pm.group(2)) for pm in re.finditer(
            r'@Param\s*\(\s*name\s*=\s*"([^"]*)"\s*,\s*value\s*=\s*((?:"(?:[^"\\]|\\.)*"\s*\+?\s*)+)\)',
            block)}
        for p in params:
            if p["name"] in doc_params:
                p["description"] = doc_params[p["name"]]
        examples = [fix_example(name, java_string(e.group(1)), java_string(e.group(2)))
                    for e in re.finditer(
                        r'@Example\s*\(\s*expression\s*=\s*((?:"(?:[^"\\]|\\.)*"\s*\+?\s*)+),\s*'
                        r'result\s*=\s*((?:"(?:[^"\\]|\\.)*"\s*\+?\s*)+)', block)]
        entry = {
            "name": name,
            "receiver": params[0]["type"] if params else None,
            "params": params[1:],
            "returns": simplify(ret),
            "description": field(block, "value"),
        }
        res = field(block, "result")
        if res:
            entry["result"] = res
        comment = field(block, "comment")
        if comment:
            entry["comment"] = comment
        if examples:
            entry["examples"] = examples
        for key, value in SERVICE_FIXES.get(name, {}).items():
            if value is None:
                entry.pop(key, None)
            else:
                entry[key] = value
        out.append(entry)
    return out


OPERATOR_SERVICES = {  # service name -> operator, from the AQL syntax reference
    "not": "not x", "unaryMin": "-x", "add": "x + y", "sub": "x - y", "mult": "x * y",
    "divOp": "x / y", "lessThanEqual": "x <= y", "greaterThanEqual": "x >= y",
    "lessThan": "x < y", "greaterThan": "x > y", "differs": "x <> y  or  x != y",
    "equals": "x = y", "and": "x and y", "or": "x or y", "xor": "x xor y", "implies": "x implies y",
}


def call_form(s: dict) -> str:
    args = ", ".join(p["name"] for p in s["params"])
    recv = s["receiver"] or ""
    arrow = "->" if recv.startswith(("Sequence", "OrderedSet", "Collection")) else "."
    return f"{recv}{arrow}{s['name']}({args})"


def markdown(index: dict) -> str:
    lines = [
        "<!-- Generated by scripts/build_services_index.py from the AQL "
        f"{index['aqlVersion']} sources ({index['source']}). Do not edit by hand. -->\n",
        f"# AQL {index['aqlVersion']} standard services (complete reference)\n",
        "This is the full list of services available in Capella 7.0 / 7.1 (Sirius 7.4, AQL "
        f"{index['aqlVersion']}). For the services you need most often and how to use them, "
        "read `aql-syntax.md` first. A service absent from this list does not exist in this AQL "
        "version (for example OCL's `oclIsUndefined`: write `x <> null`), unless the context adds "
        "it (Capella or M2Doc services, see `contexts.md`).\n",
        "`allInstances` is listed but depends on the host tool: it returns an empty result in the "
        "Capella Interpreter (verified on Capella 7.1.1). Use `eAllContents(type)` from a root.\n",
        "Notation: `receiver.service(args)`; `->` marks services called on a collection. "
        "A call with `.` on a collection applies the service to each element (implicit collect).\n",
    ]
    for cls, services in index["classes"].items():
        lines.append(f"\n## {cls}\n")
        for s in services:
            op = OPERATOR_SERVICES.get(s["name"])
            lines.append(f"### `{call_form(s)}` → `{s['returns']}`" + (f"  (operator `{op}`)" if op else ""))
            if s.get("description"):
                lines.append(s["description"].strip() + "  ")
            for p in s["params"]:
                if p.get("description"):
                    lines.append(f"- `{p['name']}` ({p['type']}): {p['description'].strip()}")
            if s.get("variants"):
                lines.append("Forms: " + ", ".join(f"`{v}`" for v in s["variants"]))
            if s.get("note"):
                lines.append(s["note"])
            if s.get("comment"):
                lines.append(f"Note: {s['comment'].strip()}")
            for e in s.get("examples", []):
                lines.append(f"- `{e['expression']}` = `{e['result']}`"
                             + (f" ({e['correction']})" if e.get("correction") else ""))
            lines.append("")
    return "\n".join(lines) + "\n"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("acceleo", type=Path)
    ap.add_argument("-o", "--output", type=Path, default=SKILL / "data" / "aql-services.json")
    ap.add_argument("--md", type=Path, default=SKILL / "references" / "aql-services-reference.md")
    a = ap.parse_args()

    manifest = (a.acceleo / MANIFEST).read_text(encoding="utf-8")
    version = re.search(r"Bundle-Version:\s*([\d.]+)", manifest).group(1).rstrip(".")
    try:
        tag = subprocess.run(["git", "-C", str(a.acceleo), "describe", "--tags"],
                             capture_output=True, text=True, check=True).stdout.strip()
    except Exception:
        tag = None
    classes: dict[str, list[dict]] = {}
    for f in sorted((a.acceleo / SERVICES_DIR).glob("*.java")):
        services = parse_file(f)
        if services:
            classes[f.stem] = services
    index = {"aqlVersion": version, "source": f"eclipse-acceleo/acceleo {tag}" if tag else "eclipse-acceleo/acceleo",
             "operators": OPERATOR_SERVICES, "classes": classes}
    a.output.write_text(json.dumps(index, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    a.md.write_text(markdown(index), encoding="utf-8")
    n = sum(len(v) for v in classes.values())
    print(f"{a.output}: AQL {version}, {n} service signatures in {len(classes)} classes; wrote {a.md}")


if __name__ == "__main__":
    main()
