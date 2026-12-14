#!/usr/bin/env python3
"""Check AQL expressions for Capella without Java: syntax, types, features, services and Capella traps.

A pure-Python counterpart of the offline runner's parse + validate steps (no model, no evaluation),
built on the indexes in data/: the Capella 7.0/7.1 metamodel, Ecore, the standard AQL 7.0.0
services, Capella's Java services (Sirius contexts) and the M2Doc services. It follows AQL's own
validator: every sub-expression gets a set of possible types; a feature or service that exists for
none of them is an ERROR, for some of them a WARNING; on a collection it is an INFO "Empty
collection: …" (the result is then always empty, so treat it as a bug too). It adds checks for
Capella traps that AQL accepts silently (an enumeration compared with a string, allInstances(), …).

Usage:
  aql_check.py [options] EXPR [EXPR ...]
  aql_check.py [options] -f FILE        (one expression per line; '#' lines are comments)

Options:
  --context C    where the expression runs (default interpreter):
                   interpreter  Sirius Interpreter view: AQL + Capella Java services
                   title-block  diagram title block (self = the diagram descriptor)
                   diagram      diagram definition (.odesign): AQL + Capella Java services
                   m2doc        M2Doc template: AQL + M2Doc services, no Capella Java services
                   aql          standard AQL only (like the offline runner)
  --self TYPE    the type of self, e.g. la::LogicalComponent (default: unknown, which still checks
                 everything reached through a typed step such as eAllContents(la::LogicalComponent))
  --var N=TYPE   declare another variable (repeatable), e.g. --var view=diagram::DNodeContainer
  --json         one JSON object per expression
  --quiet        print only expressions that have a problem

The 'aql:' prefix and M2Doc's '{m:…}' are removed. Exit code: 1 if an expression has an ERROR, or
an INFO "Empty collection: … not found", 0 otherwise.
TYPE: pkg::Class, String, Integer, Real, Boolean, Sequence(T) or OrderedSet(T).
"""

from __future__ import annotations

import argparse
import difflib
import itertools
import json
import re
import sys
from functools import lru_cache
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import aqlparse  # noqa: E402
from aqlparse import Diagnostic, Node  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"

CONTEXTS = ("interpreter", "title-block", "diagram", "m2doc", "aql")
SIRIUS_CONTEXTS = ("interpreter", "title-block", "diagram")
# Packages that Capella's Sirius sessions register besides the metamodel (diagrams, viewpoints…):
# their types are accepted, their features are not checked.
SIRIUS_PACKAGES = {"diagram", "viewpoint", "description", "style", "filter", "concern", "tool",
                   "validation", "sequence", "table", "tree", "notation", "diagramstyle", "basicfamily"}

# ------------------------------------------------------------------------------------- types
# ('EC', qname)             EClassifierType (class, enum or data type of the index)
# ('CT', java class|None)   ClassType (None = the null literal)
# ('ELT', qname)            EClassifierLiteralType: the value of a type literal (la::LogicalComponent)
# ('ESLT', frozenset)       EClassifierSetLiteralType ({a::B | c::D})
# ('Seq', t) / ('Set', t)   Sequence / OrderedSet of t
# ('Nothing', message)      no value: carries the validation message
# ('Lambda', var, eval, expr)
# ('ANY',)                  unknown: accepted everywhere, checks are skipped
ANY = ("ANY",)
STRING = ("CT", "java.lang.String")
INTEGER = ("CT", "java.lang.Integer")
REAL = ("CT", "java.lang.Double")
BOOLEAN = ("CT", "java.lang.Boolean")
LONG = ("CT", "java.lang.Long")
OBJECT = ("CT", "java.lang.Object")
NULL = ("CT", None)
PRIM_LITERAL = {"String": STRING, "Integer": INTEGER, "Real": REAL, "Boolean": BOOLEAN}
JAVA_BOX = {"boolean": "java.lang.Boolean", "int": "java.lang.Integer", "long": "java.lang.Long",
            "double": "java.lang.Double", "float": "java.lang.Float", "short": "java.lang.Short",
            "byte": "java.lang.Byte", "char": "java.lang.Character"}
NUMBERS = {"java.lang.Integer", "java.lang.Long", "java.lang.Double", "java.lang.Float", "java.lang.Short",
           "java.lang.Byte", "java.math.BigDecimal", "java.math.BigInteger"}


def nothing(msg: str) -> tuple:
    return ("Nothing", msg)


def is_coll(t: tuple) -> bool:
    return t[0] in ("Seq", "Set")


def coll(kind: str, t: tuple) -> tuple:
    return (kind, t)


class Model:
    """The Capella metamodel index plus Ecore, with AQL's containment and inverse inference."""

    def __init__(self):
        mm = json.loads((DATA / "metamodel.json").read_text(encoding="utf-8"))
        ec = json.loads((DATA / "ecore.json").read_text(encoding="utf-8"))
        self.version = mm.get("capellaVersion")
        self.c: dict[str, dict] = {}
        self.c.update(ec["classifiers"])
        self.c.update(mm["classifiers"])
        self.packages = set(mm["packages"]) | set(ec["packages"])
        self.by_simple: dict[str, list[str]] = {}
        for q, c in self.c.items():
            self.by_simple.setdefault(c["name"].lower(), []).append(q)
        self._supers: dict[str, list[str]] = {}
        self._subs: dict[str, list[str]] = {}
        # AQL's EPackageProvider.registerFeatures: features by the class they point to
        self.containing: dict[str, list[tuple[str, dict]]] = {}
        self.inverse: dict[str, list[tuple[str, dict]]] = {}
        for q, c in self.c.items():
            for f in c.get("features", []):
                t = f.get("type")
                if t and self.is_class(t):
                    self.inverse.setdefault(t, []).append((q, f))
                    if f.get("containment"):
                        self.containing.setdefault(t, []).append((q, f))

    # -------------------------------------------------------------- classifiers
    def kind(self, q: str) -> str | None:
        c = self.c.get(q)
        return c["kind"] if c else None

    def is_class(self, q: str) -> bool:
        return self.kind(q) == "class"

    def known(self, q: str) -> bool:
        return q in self.c

    def opaque(self, q: str) -> bool:
        """A type of a Sirius package: accepted, not checked."""
        return q not in self.c and q.split("::")[0] in SIRIUS_PACKAGES

    def name(self, q: str) -> str:
        return q.split("::")[-1]

    def supers(self, q: str) -> list[str]:
        if q not in self._supers:
            seen: list[str] = []
            todo = list(self.c.get(q, {}).get("superTypes", []))
            while todo:
                s = todo.pop(0)
                if s not in seen:
                    seen.append(s)
                    todo.extend(self.c.get(s, {}).get("superTypes", []))
            if self.is_class(q) and q != "ecore::EObject" and "ecore::EObject" not in seen:
                seen.append("ecore::EObject")
            self._supers[q] = seen
        return self._supers[q]

    def subs(self, q: str) -> list[str]:
        if q not in self._subs:
            if q == "ecore::EObject":
                self._subs[q] = [k for k in self.c if self.is_class(k) and k != q]
            else:
                seen: list[str] = []
                todo = list(self.c.get(q, {}).get("subTypes", []))
                while todo:
                    s = todo.pop(0)
                    if s not in seen:
                        seen.append(s)
                        todo.extend(self.c.get(s, {}).get("subTypes", []))
                self._subs[q] = seen
        return self._subs[q]

    def conforms(self, sub: str, sup: str) -> bool:
        return sub == sup or sup in self.supers(sub) or (sup == "ecore::EObject" and self.is_class(sub))

    def feature(self, q: str, name: str) -> dict | None:
        for k in [q] + self.supers(q):
            for f in self.c.get(k, {}).get("features", []):
                if f["name"] == name:
                    return f
        return None

    def feature_names(self, q: str) -> list[str]:
        out = []
        for k in [q] + self.supers(q):
            out += [f["name"] for f in self.c.get(k, {}).get("features", [])]
        return out

    def operations(self, q: str, name: str) -> list[dict]:
        out = []
        for k in [q] + self.supers(q):
            out += [o for o in self.c.get(k, {}).get("operations", []) if o["name"] == name]
        return out

    def all_operation_names(self) -> set[str]:
        return {o["name"] for c in self.c.values() for o in c.get("operations", [])}

    def java(self, q: str) -> str | None:
        """Java instance class of a data type."""
        c = self.c.get(q, {})
        j = c.get("instanceClassName")
        if j:
            return JAVA_BOX.get(j, j)
        return None

    def classes_with_feature(self, name: str) -> list[str]:
        return sorted(q for q, c in self.c.items() if any(f["name"] == name for f in c.get("features", [])))

    # ----------------------------------------------- AQL's EPackageProvider inference
    def _hier(self, q: str) -> list[str]:
        return [q] + self.supers(q) + self.subs(q) + ["ecore::EObject"]

    def containing_features(self, q: str) -> list[tuple[str, dict]]:
        out, seen = [], set()
        for k in self._hier(q):
            for cf in self.containing.get(k, []):
                if id(cf[1]) not in seen:
                    seen.add(id(cf[1]))
                    out.append(cf)
        return out

    def containing_classes(self, q: str) -> list[str]:
        return list(dict.fromkeys(owner for owner, _ in self.containing_features(q)))

    @lru_cache(maxsize=None)
    def all_containing_classes(self, q: str) -> tuple[str, ...]:
        result: dict[int, tuple[str, dict]] = {}
        known: set[str] = set()
        added = self.containing_features(q)
        for cf in added:
            result[id(cf[1])] = cf
        while added:
            nxt = []
            for owner, _f in added:
                if owner not in known:
                    for pf in self.containing_features(owner):
                        if id(pf[1]) not in result:
                            result[id(pf[1])] = pf
                            known.add(owner)
                            nxt.append(pf)
            added = nxt
        return tuple(dict.fromkeys(owner for owner, _ in result.values()))

    def contained_classes(self, q: str) -> list[str]:
        feats = []
        for k in [q] + self.supers(q):
            feats += self.c.get(k, {}).get("features", [])
        for s in self.subs(q):
            feats += self.c.get(s, {}).get("features", [])
        return list(dict.fromkeys(f["type"] for f in feats
                                  if f.get("containment") and f.get("type") and self.is_class(f["type"])))

    @lru_cache(maxsize=None)
    def all_contained_classes(self, q: str) -> tuple[str, ...]:
        result = list(self.contained_classes(q))
        seen = set(result)
        added = list(result)
        while added:
            nxt = []
            for a in added:
                for c in self.contained_classes(a):
                    if c not in seen:
                        seen.add(c)
                        result.append(c)
                        nxt.append(c)
            added = nxt
        return tuple(result)

    def inverse_classes(self, q: str) -> list[str]:
        return list(dict.fromkeys(owner for k in self._hier(q) for owner, _ in self.inverse.get(k, [])))

    def subtypes_top_intersection(self, a: str, b: str) -> list[str]:
        inter = [s for s in self.subs(a) if s in set(self.subs(b))]
        iset = set(inter)
        return [s for s in inter if not (set(self.supers(s)) & iset)]

    def resolve_simple(self, name: str) -> list[str]:
        return self.by_simple.get(name.lower(), [])


class Services:
    """Signatures of the AQL standard services and the context services."""

    def __init__(self):
        aql = json.loads((DATA / "aql-services.json").read_text(encoding="utf-8"))
        self.aql: dict[str, list[dict]] = {}
        for cls, items in aql["classes"].items():
            for s in items:
                self.aql.setdefault(s["name"], []).append(dict(s, cls=cls))
        # NumberServices methods without documentation are not in the index; the index also writes
        # Long as Integer and Float as Real: add the exact signatures
        # (org.eclipse.acceleo.query.services.NumberServices, AQL 7.0.0).
        for t in ("Integer", "Real", "Long", "Float"):
            for op in ("add", "sub", "mult", "divOp"):
                self.aql.setdefault(op, []).append(
                    {"name": op, "receiver": t, "params": [{"name": "b", "type": t}], "returns": t,
                     "cls": "NumberServices"})
        for name, ret, nparams in (("unaryMin", "Long", 0), ("abs", "Long", 0), ("floor", "Long", 0),
                                   ("round", "Long", 0), ("max", "Long", 1), ("min", "Long", 1),
                                   ("div", "Long", 1), ("mod", "Long", 1)):
            self.aql.setdefault(name, []).append(
                {"name": name, "receiver": "Long", "params": [{"name": "r", "type": "Long"}] * nparams,
                 "returns": ret, "cls": "NumberServices"})
        for s in self.aql.get("toLong", []):
            s["returns"] = "Long"  # the index writes Integer; at run time it is a Long (checked with the runner)
        cap = json.loads((DATA / "capella-services.json").read_text(encoding="utf-8"))
        self.capella: dict[str, list[dict]] = cap["services"]
        m2 = json.loads((DATA / "m2doc-services.json").read_text(encoding="utf-8"))
        self.m2doc: dict[str, list[dict]] = {}
        sig = re.compile(r"^(.*?)\.(\w+)\((.*)\)\s*:\s*(.*)$")
        for g in m2["groups"]:
            for s in g.get("services", []):
                m = sig.match(s["signature"])
                if not m:
                    continue
                params = [p.strip() for p in split_top(m.group(3))] if m.group(3).strip() else []
                self.m2doc.setdefault(m.group(2), []).append(
                    {"receiver": m.group(1).strip(), "params": params, "returns": m.group(4).strip(),
                     "group": g["title"]})


def split_top(s: str) -> list[str]:
    out, depth, cur = [], 0, []
    for ch in s:
        if ch in "({<":
            depth += 1
        elif ch in ")}>":
            depth -= 1
        if ch == "," and depth == 0:
            out.append("".join(cur))
            cur = []
        else:
            cur.append(ch)
    out.append("".join(cur))
    return out


@lru_cache(maxsize=1)
def model() -> Model:
    return Model()


@lru_cache(maxsize=1)
def services() -> Services:
    return Services()


# ------------------------------------------------------------------------------ checker
class Checker:
    def __init__(self, context: str = "interpreter", variables: dict[str, set] | None = None):
        self.m = model()
        self.s = services()
        self.context = context
        self.base_vars = variables or {"self": {ANY}}
        self.diags: list[Diagnostic] = []
        self._seen: set = set()

    # ---------------------------------------------------------------- formatting
    def tstr(self, t: tuple) -> str:
        k = t[0]
        if k == "EC":
            return f"EClassifier={self.m.name(t[1])}"
        if k == "CT":
            return t[1] if t[1] else "null"
        if k == "ELT":
            return f"EClassifierLiteral={self.m.name(t[1])}"
        if k == "ESLT":
            return "{" + ", ".join(f"EClassifierLiteral={self.m.name(q)}" for q in sorted(t[1])) + "}"
        if k == "Seq":
            return f"Sequence({self.tstr(t[1])})"
        if k == "Set":
            return f"Set({self.tstr(t[1])})"
        if k == "Lambda":
            return f"Lambda({self.tstr(t[2])}, {self.tstr(t[3])})"
        if k == "Nothing":
            return "Nothing(" + t[1] + ")"
        return "?"

    def short(self, t: tuple) -> str:
        """Readable type for the user."""
        k = t[0]
        if k == "EC":
            q = t[1]
            if self.m.kind(q) == "datatype":
                return (self.m.java(q) or q).replace("java.lang.", "")
            return q
        if k == "CT":
            return (t[1] or "null").replace("java.lang.", "")
        if k == "ELT":
            return f"type {t[1]}"
        if k in ("Seq", "Set"):
            return f"{'Sequence' if k == 'Seq' else 'OrderedSet'}({self.short(t[1])})"
        if k == "ANY":
            return "unknown"
        return self.tstr(t)

    # ----------------------------------------------------------------- reporting
    def report(self, severity: str, message: str, node: Node, hint: str | None = None,
               source: str = "validation") -> None:
        key = (severity, message, node.start, node.end)
        if key in self._seen:
            return
        self._seen.add(key)
        self.diags.append(Diagnostic(severity, source, message, node.start, node.end, hint))

    def finish(self, node: Node, types: set, hint: str | None = None) -> set:
        """AQL's AstValidator.checkWarningsAndErrors."""
        result, msgs, infos = set(), [], []
        for t in types:
            if t[0] == "Nothing":
                msgs.append(t[1])
            else:
                if is_coll(t) and t[1][0] == "Nothing" and node.kind != "collection":
                    infos.append("Empty collection: " + t[1][1])
                result.add(t)
        level = "WARNING" if result else "ERROR"
        for msg in msgs:
            self.report(level, msg, node, hint or self.hint_for(msg, node))
        for msg in infos:
            self.report("INFO", msg, node, hint or self.hint_for(msg, node))
        node.types = result
        node.nothing = {t for t in types if t[0] == "Nothing"}
        return result

    # ---------------------------------------------------------------- assignability
    def jtype(self, t: tuple) -> str | None:
        if t[0] == "CT":
            return t[1]
        if t[0] == "EC":
            k = self.m.kind(t[1])
            if k == "datatype":
                return self.m.java(t[1])
            if k == "enum":
                return "enum"
            return "eobject"
        if t[0] in ("ELT", "ESLT"):
            return "eobject"
        if is_coll(t):
            return "collection"
        return None

    def assignable(self, a: tuple, b: tuple) -> bool:
        """a.isAssignableFrom(b)."""
        if a == b or a == ANY or b == ANY:
            return True
        ka, kb = a[0], b[0]
        if kb == "Nothing":
            return False
        if ka == "EC":
            if self.m.is_class(a[1]) or self.m.opaque(a[1]):
                if kb == "EC" and (self.m.is_class(b[1]) or self.m.opaque(b[1])):
                    if self.m.opaque(a[1]) or self.m.opaque(b[1]):
                        return True
                    return self.m.conforms(b[1], a[1])
                return b == NULL
            ja = self.m.java(a[1]) if self.m.kind(a[1]) == "datatype" else None
            if ja:
                return self.jtype(b) == ja or b == NULL
            return b == NULL
        if ka == "CT":
            if a[1] is None:
                return b == NULL
            if a[1] == "java.lang.Object":
                return kb not in ("Lambda",)
            if a[1] == "java.lang.Number":
                return self.jtype(b) in NUMBERS
            if a[1] == "java.lang.Comparable":
                return self.jtype(b) in NUMBERS | {"java.lang.String", "java.lang.Boolean"}
            return self.jtype(b) == a[1] or b == NULL
        if ka in ("Seq", "Set"):
            return kb == ka and self.assignable(a[1], b[1])
        if ka == "ELT":
            return kb == "ELT" and self.m.conforms(b[1], a[1])
        return False

    def lower(self, a: tuple, b: tuple) -> tuple | None:
        """ValidationServices.lower."""
        def eobject(t):
            return t[0] in ("EC", "ELT") and t[1] == "ecore::EObject"
        if self.assignable(a, b) or eobject(a):
            return ("EC", b[1]) if b[0] == "ELT" else b
        if self.assignable(b, a) or eobject(b):
            return ("EC", a[1]) if a[0] == "ELT" else a
        if a[0] == "ELT" and b[0] == "ELT":
            if self.m.conforms(b[1], a[1]):
                return ("EC", b[1])
            if self.m.conforms(a[1], b[1]):
                return ("EC", a[1])
        if a[0] in ("EC", "ELT") and b[0] in ("EC", "ELT") and a[0] != b[0]:
            if self.m.conforms(a[1], b[1]):
                return ("EC", a[1])
            if self.m.conforms(b[1], a[1]):
                return ("EC", b[1])
        return None

    def intersection(self, a: tuple, b: tuple) -> list[tuple]:
        lo = self.lower(a, b)
        if lo is not None:
            return [lo]
        if a[0] in ("EC", "ELT") and b[0] in ("EC", "ELT") and self.m.is_class(a[1]) and self.m.is_class(b[1]):
            return [("EC", q) for q in self.m.subtypes_top_intersection(a[1], b[1])]
        return []

    def is_boolean(self, t: tuple) -> bool:
        return t == ANY or self.jtype(t) == "java.lang.Boolean"

    # ------------------------------------------------------------ parameter matching
    def accepts(self, param: str, t: tuple) -> bool:
        """Does a value of type t fit the parameter of a standard AQL service (index names)."""
        if t == ANY:
            return True
        k = t[0]
        if k == "Nothing":
            return False
        j = self.jtype(t)
        if param in ("Object", "T"):
            return k != "Lambda"
        if param == "lambda":
            return k == "Lambda"
        if k == "Lambda":
            return False
        if param == "String":
            return j == "java.lang.String" or t == NULL
        if param == "Integer":
            return j == "java.lang.Integer" or t == NULL
        if param == "Real":
            return j == "java.lang.Double" or t == NULL
        if param == "Long":
            return j == "java.lang.Long" or t == NULL
        if param == "Float":
            return j == "java.lang.Float" or t == NULL
        if param == "Boolean":
            return j == "java.lang.Boolean" or t == NULL
        if param == "Number":
            return j in NUMBERS or t == NULL
        if param == "EObject":
            return j == "eobject" or t == NULL
        if param == "type":
            return k in ("ELT",) or t == NULL or (k == "EC" and self.m.is_class(t[1])
                                                  and self.m.conforms(t[1], "ecore::EClassifier"))
        if param == "types":
            return k == "ESLT" or (is_coll(t) and (t[1] == ANY or t[1][0] in ("ELT", "EC")))
        if param.startswith("Collection"):
            return is_coll(t)
        if param.startswith("Sequence"):
            return k == "Seq"
        if param.startswith("OrderedSet"):
            return k == "Set"
        return True  # URI, Resource, …: not modelled

    def accepts_java(self, jt: str, t: tuple) -> bool:
        """Parameter of a Capella Java service (simple Java type name)."""
        if t == ANY:
            return True
        if t[0] in ("Nothing", "Lambda"):
            return False
        j = self.jtype(t)
        jt = jt.replace("[]", "")
        if jt in ("Object", "T"):
            return True
        if jt == "String":
            return j == "java.lang.String" or t == NULL
        if jt in ("boolean", "Boolean"):
            return j == "java.lang.Boolean"
        if jt in ("int", "Integer", "long", "Long", "double", "Double", "float", "Float", "Number"):
            return j in NUMBERS
        if jt in ("Collection", "List", "Set", "EList", "Iterable", "ArrayList", "HashSet", "Sequence",
                  "OrderedSet", "LinkedHashSet"):
            return is_coll(t)
        if jt in ("Map", "Date", "Class", "Comparator", "Image", "RGBValues"):
            return True
        # an EObject subtype (EObject, Component, Part, DSemanticDecorator, …)
        return j == "eobject" or t == NULL

    def accepts_m2doc(self, p: str, t: tuple) -> bool:
        if t == ANY:
            return True
        if t[0] in ("Nothing", "Lambda"):
            return False
        j = self.jtype(t)
        p = p.strip()
        if p in ("Object", "T"):
            return True
        if p == "String":
            return j == "java.lang.String" or t == NULL
        if p in ("boolean", "Boolean"):
            return j == "java.lang.Boolean"
        if p in ("Integer", "int", "Real", "double", "Number"):
            return j in NUMBERS
        if p.startswith(("Sequence", "OrderedSet", "Collection", "List", "Set")):
            return is_coll(t)
        if "::" in p and self.m.opaque(p):
            # a Sirius type (DRepresentation…): not a Capella element
            return t == NULL or (t[0] in ("EC", "ELT") and (self.m.opaque(t[1]) or t[1] == "ecore::EObject"))
        if "::" in p and self.m.is_class(p):
            return t == NULL or (t[0] in ("EC", "ELT") and self.m.is_class(t[1])
                                 and (self.m.conforms(t[1], p) or self.m.conforms(p, t[1])))
        if p == "EObject" or "::" in p:
            return j == "eobject" or t == NULL
        return True  # MImage, MTable, Map, … not modelled

    # ------------------------------------------------------------------ java returns
    def from_java(self, jt: str | None) -> tuple:
        if not jt:
            return ANY
        jt = jt.replace("[]", "")
        base = {"String": STRING, "boolean": BOOLEAN, "Boolean": BOOLEAN, "int": INTEGER, "Integer": INTEGER,
                "long": LONG, "Long": LONG, "double": REAL, "Double": REAL}
        if jt in base:
            return base[jt]
        if jt in ("void",):
            return NULL
        if jt in ("Collection", "List", "EList", "ArrayList", "Iterable", "Sequence"):
            return ("Seq", ANY)
        if jt in ("Set", "HashSet", "LinkedHashSet", "OrderedSet"):
            return ("Set", ANY)
        return ANY

    def from_m2doc(self, r: str) -> tuple:
        r = r.strip()
        if r in ("String",):
            return STRING
        if r in ("boolean", "Boolean"):
            return BOOLEAN
        if r in ("Integer", "int"):
            return INTEGER
        m = re.match(r"^(Sequence|OrderedSet|Set)\s*[{(]\s*(.*?)\s*[})]$", r)
        if m:
            return ("Seq" if m.group(1) == "Sequence" else "Set", self.from_m2doc(m.group(2)))
        if r.startswith("Sequence"):
            return ("Seq", ANY)
        if r.startswith(("OrderedSet", "Set")):
            return ("Set", ANY)
        if "::" in r and (self.m.known(r) or self.m.opaque(r)):
            return ("EC", r)
        return ANY

    def from_feature(self, f: dict) -> tuple:
        q = f.get("type")
        if not q:
            base = ANY
        elif self.m.known(q):
            base = ("EC", q)
        elif self.m.opaque(q):
            base = ANY
        else:
            base = ANY
        return ("Seq", base) if f.get("many") else base

    # ------------------------------------------------------------------- validation
    def check(self, node: Node, env: dict[str, set]) -> set:
        """Possible types of node (AQL's AstValidator.doSwitch)."""
        method = getattr(self, "v_" + node.kind)
        return method(node, env)

    def v_paren(self, node: Node, env) -> set:
        t = self.check(node.args[0], env)
        node.inf = getattr(node.args[0], "inf", ({}, {}))
        node.types = t
        return t

    def v_lit(self, node: Node, env) -> set:
        t = {"Integer": INTEGER, "Real": REAL, "String": STRING, "Boolean": BOOLEAN, "null": NULL}[node.name]
        return self.finish(node, {t})

    def v_var(self, node: Node, env) -> set:
        if node.name in env:
            types = env[node.name]
            if not types:
                return self.finish(node, {nothing(f"The {node.name} variable has no types")})
            return self.finish(node, set(types))
        hint = None
        known = sorted(env)
        close = difflib.get_close_matches(node.name, known, 1)
        if close:
            hint = f"did you mean '{close[0]}'? Variables here: {', '.join(known)}"
        elif node.name in self.s.aql or self.m.resolve_simple(node.name):
            hint = (f"'{node.name}' is not a variable: a type is written package::Class, "
                    f"a service is called on a value (x.{node.name}()). Variables here: {', '.join(known)}")
        else:
            hint = f"variables here: {', '.join(known)}"
        return self.finish(node, {nothing(f"Couldn't find the '{node.name}' variable")}, hint)

    def type_spec(self, spec: tuple, node: Node) -> set | None:
        """Types of a type literal spec; None (and a syntax error) when invalid."""
        kind = spec[0]
        if kind == "prim":
            return {PRIM_LITERAL[spec[1]]}
        if kind in ("seq", "set"):
            inner = self.type_spec(spec[1], node)
            if inner is None:
                return None
            return {("Seq" if kind == "seq" else "Set", self.decl(t)) for t in inner}
        if kind == "union":
            qs = []
            for item in spec[1]:
                r = self.type_spec(item, node)
                if r is None:
                    return None
                qs += [t[1] for t in r]
            return {("ESLT", frozenset(qs))}
        _, pkg, cls, start, end = spec
        q = f"{pkg}::{cls}"
        if self.m.known(q) or (self.context in SIRIUS_CONTEXTS + ("m2doc",) and pkg in SIRIUS_PACKAGES):
            return {("ELT", q)}
        self.report("ERROR", f"invalid type literal {q}", Node("type", start, end),
                    self.type_hint(pkg, cls), source="syntax")
        return None

    def type_hint(self, pkg: str, cls: str) -> str | None:
        hits = self.m.resolve_simple(cls)
        hits = [h for h in hits if self.m.kind(h) in ("class", "enum")]
        if hits:
            return "it is " + " or ".join(hits)
        if pkg in SIRIUS_PACKAGES:
            return (f"{pkg} is a Sirius package: valid in Capella's Sirius contexts (--context interpreter), "
                    f"not in standard AQL")
        names = [c["name"] for c in self.m.c.values() if c["kind"] in ("class", "enum")]
        close = difflib.get_close_matches(cls, names, 3, 0.75)
        if close:
            return "did you mean " + ", ".join(sorted({q for n in close for q in self.m.resolve_simple(n)})) + "?"
        if pkg not in self.m.packages:
            return f"unknown package '{pkg}' (lookup.py search '{cls}')"
        return f"no class {cls} in package {pkg} (lookup.py search '{cls}')"

    def decl(self, t: tuple) -> tuple:
        """getDeclarationTypes: a type literal used as a declaration means its instances."""
        if t[0] == "ELT":
            return ("EC", t[1])
        return t

    def decl_types(self, types: set) -> set:
        out = set()
        for t in types:
            if t[0] == "ESLT":
                out |= {("EC", q) for q in t[1]}
            else:
                out.add(self.decl(t))
        return out

    def v_type(self, node: Node, env) -> set:
        t = self.type_spec(node.value, node)
        if t is None:
            node.types = set()
            return set()
        return self.finish(node, t)

    def v_enum(self, node: Node, env) -> set:
        pkg, enum, lit = node.value
        q = f"{pkg}::{enum}"
        c = self.m.c.get(q)
        if not c or c["kind"] != "enum" or lit not in c.get("literals", []):
            hint = None
            if c and c["kind"] == "enum":
                hint = f"literals of {q}: {', '.join(c['literals'])}"
            else:
                hits = [h for h in self.m.resolve_simple(enum) if self.m.kind(h) == "enum"]
                if hits:
                    hint = "the enumeration is " + " or ".join(hits)
                elif c:
                    hint = f"{q} is not an enumeration"
            self.report("ERROR", "invalid enum literal: no literal registered with this name", node, hint,
                        source="syntax")
            node.types = set()
            return set()
        return self.finish(node, {("EC", q)})

    def v_collection(self, node: Node, env) -> set:
        kind = "Seq" if node.name == "Sequence" else "Set"
        result = set()
        for item in node.args:
            for t in self.check(item, env):
                result.add((kind, t))
        if not node.args:
            result.add((kind, nothing(f"Empty {'Sequence' if kind == 'Seq' else 'OrderedSet'} defined in extension")))
        return self.finish(node, result)

    def v_if(self, node: Node, env) -> set:
        cond, a, b = node.args
        ctypes = self.check(cond, env)
        tinf, finf = getattr(cond, "inf", ({}, {}))
        at = self.check(a, dict(env, **tinf))
        bt = self.check(b, dict(env, **finf))
        result = set()
        if ctypes:
            bools = [self.is_boolean(t) for t in ctypes]
            if all(bools):
                result = at | bt
            elif not any(bools):
                result = {nothing(f"The predicate never evaluates to a boolean type ({self.tset(ctypes)}).")}
            else:
                result = {nothing(f"The predicate may evaluate to a value that is not a boolean type "
                                  f"({self.tset(ctypes)}).")} | at | bt
        else:
            result = {nothing("The predicate never evaluates to a boolean type ([]).")}
        return self.finish(node, result)

    def tset(self, types) -> str:
        return "[" + ", ".join(self.tstr(t) for t in types) + "]"

    def v_let(self, node: Node, env) -> set:
        new_env = dict(env)
        result = set()
        for name, decl, value, start in node.value:
            vt = set(self.check(value, env))
            if decl is not None:
                dt = self.type_spec(decl, node)
                if dt is not None:
                    dts = self.decl_types(dt)
                    for t in list(vt):
                        if not any(self.assignable(d, t) for d in dts):
                            vt.add(nothing(f"{self.tstr(t)} is incompatible with declaration "
                                           f"{self.tset(dts)}."))
            if name in new_env:
                result.add(nothing(f"Variable {name} overrides an existing value."))
            new_env[name] = vt
        result |= self.check(node.args[0], new_env)
        return self.finish(node, result)

    # ------------------------------------------------------------- operators
    def v_unary(self, node: Node, env) -> set:
        operand = node.args[0]
        types = self.check(operand, env)
        name = "not" if node.name == "not" else "unaryMin"
        if node.name == "not":
            t, f = getattr(operand, "inf", ({}, {}))
            node.inf = (f, t)
        return self.finish(node, self.call_service(node, name, [types]))

    def v_binary(self, node: Node, env) -> set:
        op = node.name
        left, right = node.args
        lt = self.check(left, env)
        if op in ("and", "or"):
            linf_t, linf_f = getattr(left, "inf", ({}, {}))
            renv = dict(env, **(linf_t if op == "and" else linf_f))
            rt = self.check(right, renv)
            rinf_t, rinf_f = getattr(right, "inf", ({}, {}))
            if op == "and":
                node.inf = (self.inf_intersection(linf_t, rinf_t), self.inf_union(linf_f, rinf_f))
            else:
                node.inf = (self.inf_union(linf_t, rinf_t), self.inf_intersection(linf_f, rinf_f))
        else:
            rt = self.check(right, env)
        return self.finish(node, self.call_service(node, aqlparse.OPERATOR_SERVICE[op], [lt, rt]))

    def inf_union(self, a: dict, b: dict) -> dict:
        out = {k: set(v) for k, v in a.items()}
        for k, v in b.items():
            out.setdefault(k, set()).update(v)
        return out

    def inf_intersection(self, a: dict, b: dict) -> dict:
        out = {}
        for k, v in a.items():
            if k in b:
                s = set()
                for x in v:
                    for y in b[k]:
                        s.update(self.intersection(x, y))
                out[k] = s
            else:
                out[k] = set(v)
        for k, v in b.items():
            out.setdefault(k, set(v))
        return out

    # --------------------------------------------------------------- navigation
    def v_feature(self, node: Node, env) -> set:
        recv = self.check(node.args[0], env)
        return self.finish(node, self.call_or_apply(node, "aqlFeatureAccess", [recv],
                                                    lambda ts: self.feature_access(ts[0], node.name)))

    def feature_access(self, t: tuple, name: str) -> set | None:
        """Types of aqlFeatureAccess(t, name); None when the service does not apply (not an EObject)."""
        if t == ANY:
            return {ANY}
        k = t[0]
        if k == "CT" and t[1] is None:
            return {nothing(f"Attempt to access feature ({name}) on a non ModelObject value (null).")}
        if k in ("EC", "ELT") and (self.m.is_class(t[1]) or self.m.opaque(t[1])):
            q = t[1]
            if self.m.opaque(q):
                return {ANY}
            f = self.m.feature(q, name)
            if f is None:
                return {nothing(f"Feature {name} not found in EClass {self.m.name(q)}")}
            return {self.from_feature(f)}
        if k == "CT" and t[1] == "java.lang.Object":
            return {ANY}
        return None

    def call_or_apply(self, node: Node, name: str, args: list[set], typer=None) -> set:
        """'.' call: on a collection, the service is applied to each element (flattened)."""
        return self._call_or_apply(node, name, args, typer).types()

    def _call_or_apply(self, node: Node, name: str, args: list[set], typer=None,
                       element: bool = False) -> "ServiceResult":
        recv, rest = args[0], args[1:]
        result = ServiceResult()
        for t in recv:
            if t[0] in ("Seq", "Set"):
                sub = self._call_or_apply(node, name, [{t[1]}] + rest, typer, element=True)
                sub.flatten(t[0])
                result.merge(sub)
            else:
                result.merge(self.call_type(node, name, [{t}] + rest, typer, element=element))
        return result

    def call_service(self, node: Node, name: str, args: list[set], typer=None) -> set:
        return self.call_type(node, name, args, typer).types()

    def collection_call(self, node: Node, name: str, args: list[set]) -> set:
        """'->' call: a single value is wrapped into a set."""
        recv = set()
        for t in args[0]:
            if t == NULL:
                recv.add(("Set", nothing("The Collection was empty due to a null value being wrapped as a "
                                         "Collection.")))
            elif not is_coll(t) and t[0] != "Nothing":
                recv.add(("Set", t))
            else:
                recv.add(t)
        return self.call_type(node, name, [recv] + args[1:]).types()

    def call_type(self, node: Node, name: str, args: list[set], typer=None,
                  element: bool = False) -> "ServiceResult":
        """ValidationServices.callType. element: the receiver is an element of a collection ('.' call
        on a collection), where AQL finds no service for a Nothing element."""
        result = ServiceResult()
        if any(not a for a in args):
            return result
        combos = list(itertools.islice(itertools.product(*[sorted(a, key=repr) for a in args]), 4000))
        found, missing = False, []
        for combo in combos:
            if element and combo[0][0] == "Nothing":
                missing.append(f"{name}(" + ",".join(self.tstr(t) for t in combo) + ")")
                continue
            types = typer(list(combo)) if typer else None
            if types is None:
                types = self.lookup(node, name, list(combo))
            if types is None:
                missing.append(f"{name}(" + ",".join(self.tstr(t) for t in combo) + ")")
            else:
                found = True
                result.add(name, types)
        if not found and missing:
            label = "aqlFeatureAccess" if name == "aqlFeatureAccess" else name
            msgs = []
            for sig in missing:
                if label == "aqlFeatureAccess":
                    sig = sig[:-1] + ",java.lang.String)"
                msgs.append(f"Couldn't find the '{sig}' service")
            result.not_found(nothing("\n".join(dict.fromkeys(msgs))))
        return result

    # ----------------------------------------------------------------- services
    def lookup(self, node: Node, name: str, combo: list[tuple]) -> set | None:
        """Result types of the service name for one combination of argument types, None if none fits."""
        recv = combo[0]
        if recv[0] == "Nothing":
            return {recv}
        nargs = len(combo) - 1
        # standard AQL services
        for s in self.s.aql.get(name, []):
            if len(s["params"]) != nargs:
                continue
            if not self.accepts(s["receiver"], recv):
                continue
            if not all(self.accepts(p["type"], t) for p, t in zip(s["params"], combo[1:])):
                continue
            return self.aql_type(name, s, combo, node)
        # EOperations of the receiver's class
        if recv[0] == "EC" and self.m.is_class(recv[1]):
            ops = [o for o in self.m.operations(recv[1], name) if len(o["parameters"]) == nargs]
            if ops:
                o = ops[0]
                t = ("EC", o["type"]) if o.get("type") and self.m.known(o["type"]) else ANY
                if o.get("type") is None:
                    t = NULL
                return {("Seq", t) if o.get("many") else t}
        if recv == ANY and any(len(o["parameters"]) == nargs for c in self.m.c.values()
                               for o in c.get("operations", []) if o["name"] == name):
            return {ANY}
        # context services
        if self.context in SIRIUS_CONTEXTS:
            for s in self.s.capella.get(name, []):
                if len(s["params"]) == nargs and self.accepts_java(s["receiver"], recv) and all(
                        self.accepts_java(p, t) for p, t in zip(s["params"], combo[1:])):
                    return {self.from_java(s.get("returns"))}
        if self.context == "m2doc":
            for s in self.s.m2doc.get(name, []):
                if len(s["params"]) == nargs and self.accepts_m2doc(s["receiver"], recv) and all(
                        self.accepts_m2doc(p, t) for p, t in zip(s["params"], combo[1:])):
                    return {self.from_m2doc(s["returns"])}
        return None

    def elem(self, t: tuple) -> tuple:
        return t[1] if is_coll(t) else t

    def aql_type(self, name: str, s: dict, combo: list[tuple], node: Node) -> set:
        recv = combo[0]
        r = s["returns"]
        custom = getattr(self, "t_" + name, None)
        if custom is not None:
            out = custom(combo, node, s)
            if out is not None:
                return out
        if r == "Integer":
            return {INTEGER}
        if r == "Boolean":
            return {BOOLEAN}
        if r == "String":
            return {STRING}
        if r == "Real":
            return {REAL}
        if r == "Long":
            return {LONG}
        if r == "Float":
            return {("CT", "java.lang.Float")}
        if r == "T":
            return {self.elem(recv)} if is_coll(recv) else {recv if recv[0] != "ELT" else ("EC", recv[1])}
        if r in ("Sequence(T)", "OrderedSet(T)"):
            kind = "Seq" if r.startswith("Sequence") else "Set"
            out = {(kind, self.elem(recv))}
            for a in combo[1:]:
                if is_coll(a):
                    out.add((kind, a[1]))
            return out
        if r == "Sequence(String)":
            return {("Seq", STRING)}
        if r.startswith("Sequence"):
            return {("Seq", ANY)}
        if r.startswith("OrderedSet"):
            return {("Set", ANY)}
        if r in ("EStructuralFeature", "EReference", "EObject"):
            return {("EC", "ecore::" + r)} if r != "EObject" else {ANY}
        return {ANY}

    # standard services with their own type rules (AQL's custom IService.getType)
    def t_select(self, combo, node, s, reject=False):
        recv, lam = combo
        kind = recv[0] if is_coll(recv) else "Set"
        what = "reject" if reject else "select"
        if not self.is_boolean(lam[3]):
            return {(kind, nothing(f"expression in a {what} must return a boolean"))}
        if not reject:
            inferred = getattr(node, "lambda_inf", {}).get(lam[1])
            if inferred:
                return {(kind, t) for t in inferred}
        return {(kind, self.elem(recv))}

    def t_reject(self, combo, node, s):
        return self.t_select(combo, node, s, reject=True)

    def t_collect(self, combo, node, s):
        recv, lam = combo
        kind = recv[0] if is_coll(recv) else "Set"
        body = lam[3]
        while is_coll(body):
            body = body[1]
        if body == NULL:
            return set()
        return {(kind, body)}

    def t_closure(self, combo, node, s):
        body = combo[1][3]
        return {("Set", body[1] if is_coll(body) else body)}

    def t_any(self, combo, node, s):
        recv, lam = combo
        if not self.is_boolean(lam[3]):
            return {nothing("expression in an any must return a boolean")}
        return {self.elem(recv)}

    def _bool_lambda(self, combo, name):
        if not self.is_boolean(combo[1][3]):
            return {nothing(f"expression in {name} must return a boolean")}
        return {BOOLEAN}

    def t_exists(self, combo, node, s):
        return self._bool_lambda(combo, "exists")

    def t_forAll(self, combo, node, s):
        return self._bool_lambda(combo, "forAll")

    def t_one(self, combo, node, s):
        return self._bool_lambda(combo, "one")

    def t_sortedBy(self, combo, node, s):
        recv = combo[0]
        return {(recv[0] if is_coll(recv) else "Set", self.elem(recv))}

    def t_isUnique(self, combo, node, s):
        return {BOOLEAN}

    def t_sum(self, combo, node, s):
        recv = combo[0]
        e = self.elem(recv)
        if e == ANY:
            return {ANY}
        j = self.jtype(e)
        if j in ("java.lang.Integer", "java.lang.Long"):
            return {LONG}
        if j in NUMBERS:
            return {REAL}
        return {nothing("Sum can only be used on a collection of numbers.")}

    def t_sep(self, combo, node, s):
        return {("Seq", ANY)}

    def t_filter(self, combo, node, s):
        """CollectionServices.SecondArgumentTypeInFirstArgumentCollectionType: the elements get the
        filter's type, whatever the receiver's element type (no compatibility check)."""
        recv, flt = combo
        kind = recv[0] if is_coll(recv) else "Set"
        e = self.elem(recv)
        if e[0] == "Nothing":
            return {(kind, nothing("Nothing will be left after calling filter:\n" + e[1]))}
        if flt == ANY:
            return {(kind, ANY)}
        filters = [("ELT", q) for q in flt[1]] if flt[0] == "ESLT" else [flt]
        return {(kind, self.decl(f)) for f in filters}

    def t_oclAsType(self, combo, node, s):
        recv, f = combo
        if recv == ANY or f == ANY:
            return {self.decl(f) if f != ANY else ANY}
        if f[0] == "CT":
            return {f}
        lo = self.lower(recv, f)
        if lo is not None:
            return {self.decl(f)}
        inter = self.intersection(recv, f)
        msg = (f"Nothing will be left after calling oclAsType:\n{self.tstr(recv)} is not compatible with type "
               f"{self.tstr(f)}")
        return set(inter) if inter else {nothing(msg)}

    def t_oclIsKindOf(self, combo, node, s):
        return {BOOLEAN}

    def t_eClass(self, combo, node, s):
        return {("EC", "ecore::EClass")}

    def t_eContainingFeature(self, combo, node, s):
        return {("EC", "ecore::EStructuralFeature")}

    def t_eContainmentFeature(self, combo, node, s):
        return {("EC", "ecore::EReference")}

    def recv_class(self, recv: tuple) -> str | None:
        if recv[0] in ("EC", "ELT") and self.m.is_class(recv[1]):
            return recv[1]
        return None

    def t_eContainer(self, combo, node, s):
        recv = combo[0]
        q = self.recv_class(recv)
        if q is None or q == "ecore::EObject":
            return {self.decl(combo[1])} if len(combo) == 2 and combo[1] != ANY else {ANY}
        if len(combo) == 1:
            out = {("EC", c) for c in self.m.containing_classes(q)}
            return out or {nothing(f"{self.tstr(recv)} can't be contained")}
        flt = combo[1]
        if flt == ANY:
            return {ANY}
        out = set()
        for c in self.m.all_containing_classes(q):
            lo = self.lower(("EC", c), flt)
            if lo is not None:
                out.add(lo)
        if not out:
            return {nothing(f"Nothing will be left after calling eContainer:\n{self.tstr(flt)} can't contain "
                            f"directly or indirectly {self.tstr(recv)}")}
        return out

    def t_ancestors(self, combo, node, s):
        """XPathServices.AncestorsService."""
        recv = combo[0]
        q = self.recv_class(recv)
        if q is None or q == "ecore::EObject":
            if len(combo) == 2 and combo[1] != ANY:
                return {("Seq", t) for t in self.decl_types({combo[1]})}
            return {("Seq", ANY)}
        if len(combo) == 1:
            out = {("Seq", ("EC", c)) for c in self.m.all_containing_classes(q)}
            return out or {("Seq", nothing(f"{self.tstr(recv)} can't be contained"))}
        flt = combo[1]
        if flt == ANY:
            return {("Seq", ANY)}
        filters = {("ELT", c) for c in flt[1]} if flt[0] == "ESLT" else {flt}
        out = set()
        for f in filters:
            for c in self.m.all_containing_classes(q):
                lo = self.lower(("EC", c), f)
                if lo is not None:
                    out.add(("Seq", lo))
        return out or {("Seq", nothing(f"{self.tstr(flt)} can't contain directly or indirectly "
                                       f"{self.tstr(recv)}"))}

    def t_eContainerOrSelf(self, combo, node, s):
        recv = combo[0]
        q = self.recv_class(recv)
        flt = combo[1]
        if q is None or q == "ecore::EObject" or flt == ANY:
            return {self.decl(flt) if flt != ANY else ANY}
        out = set()
        lo = self.lower(recv, flt)
        if lo is not None:
            out.add(lo)
        for c in self.m.all_containing_classes(q):
            lo = self.lower(("EC", c), flt)
            if lo is not None:
                out.add(lo)
        if not out:
            return {nothing(f"Nothing will be left after calling eContainerOrSelf:\n{self.tstr(flt)} can't "
                            f"contain directly or indirectly {self.tstr(recv)}")}
        return out

    def _contents(self, combo, name, classes_fn):
        recv = combo[0]
        q = self.recv_class(recv)
        flts = None
        if len(combo) == 2:
            f = combo[1]
            flts = [("ELT", x) for x in f[1]] if f[0] == "ESLT" else [f]
        if q is None or q == "ecore::EObject":
            if flts is None:
                return {("Seq", ANY)}
            return {("Seq", self.decl(f) if f != ANY else ANY) for f in flts}
        contained = classes_fn(q)
        if flts is None:
            out = {("Seq", ("EC", c)) for c in contained}
            return out or {("Seq", nothing(f"{self.tstr(recv)} doesn't contain any other EClass"))}
        out = set()
        for f in flts:
            if f == ANY:
                out.add(("Seq", ANY))
                continue
            for c in contained:
                lo = self.lower(("EC", c), f)
                if lo is not None:
                    out.add(("Seq", lo))
        if not out:
            what = "direclty or indirectly" if name == "eAllContents" else "direclty"
            msg = f"{self.tstr(recv)} can't contain {self.tstr(combo[1])} {what}"
            return {("Seq", nothing(f"Nothing will be left after calling {name}:\n{msg}"))}
        return out

    def t_eAllContents(self, combo, node, s):
        return self._contents(combo, "eAllContents", self.m.all_contained_classes)

    def t_eContents(self, combo, node, s):
        return self._contents(combo, "eContents", self.m.contained_classes)

    def t_eInverse(self, combo, node, s):
        recv = combo[0]
        q = self.recv_class(recv)
        if q is None or q == "ecore::EObject":
            if len(combo) == 2 and combo[1][0] == "ELT":
                return {("Set", ("EC", combo[1][1]))}
            return {("Set", ANY)}
        inv = self.m.inverse_classes(q)
        if len(combo) == 1 or combo[1][0] != "ELT":
            fname = None
            arg = node.args[1] if len(node.args) == 2 else None
            if arg is not None and arg.kind == "lit" and arg.name == "String":
                fname = arg.value
            out = {("Set", ("EC", c)) for c in inv
                   if fname is None or any(f["name"] == fname for f in self.m.c[c].get("features", []))}
            return out or {("Set", nothing(f"{self.tstr(recv)} don't have inverse"))}
        out = set()
        for c in inv:
            lo = self.lower(("EC", c), combo[1])
            if lo is not None:
                out.add(("Set", lo))
        return out or {("Set", nothing(f"{self.tstr(recv)} don't have inverse to {self.tstr(combo[1])}"))}

    def t_eGet(self, combo, node, s):
        recv = combo[0]
        arg = node.args[1] if len(node.args) == 2 else None
        q = self.recv_class(recv)
        if q is None or arg is None or arg.kind != "lit" or arg.name != "String":
            return {ANY}
        f = self.m.feature(q, arg.value)
        if f is None:
            return {nothing(f"EStructuralFeature {arg.value} not found for {self.tstr(recv)}")}
        t = self.from_feature(dict(f, many=False))
        return {("Set", t)} if f.get("many") else {t}

    def t_allInstances(self, combo, node, s):
        f = combo[-1]
        if f[0] == "ELT":
            return {("Seq", ("EC", f[1]))}
        if f[0] == "ESLT":
            return {("Seq", ("EC", q)) for q in f[1]}
        return {("Seq", ANY)}

    def _same_coll(self, combo, node, s):
        if not s["returns"].startswith(("Sequence", "OrderedSet")):
            return None  # e.g. String + Object: the plain return type applies
        recv = combo[0]
        kind = recv[0] if is_coll(recv) else "Seq"
        out = {(kind, self.elem(recv))}
        for a in combo[1:]:
            if is_coll(a):
                out.add((kind, a[1]))
            elif s["returns"] in ("Sequence(T)", "OrderedSet(T)") and name_adds_element(s["name"]):
                out.add((kind, a))
        known = {t for t in out if t[1][0] != "Nothing"}
        return known or out  # an empty receiver adds nothing to the result type

    t_including = t_append = t_prepend = t_insertAt = t_add = t_concat = t_union = _same_coll

    def t_asSequence(self, combo, node, s):
        return {("Seq", self.elem(combo[0]))}

    def t_asOrderedSet(self, combo, node, s):
        return {("Set", self.elem(combo[0]))}

    t_asSet = t_asOrderedSet

    # ----------------------------------------------------------------- calls
    def v_call(self, node: Node, env) -> set:
        name = node.name
        argtypes = [self.check(a, env) for a in node.args]
        if name in ("oclIsKindOf", "oclIsTypeOf") and len(node.args) == 2 and node.args[0].kind == "var":
            node.inf = self.infer_kind(node, node.args[0].name, env, argtypes[1], name == "oclIsTypeOf")
        if node.arrow:
            types = self.collection_call(node, name, argtypes)
        else:
            types = self.call_or_apply(node, name, argtypes)
        return self.finish(node, types)

    def v_iterate(self, node: Node, env) -> set:
        recv_node, body = node.args
        recv = self.check(recv_node, env)
        var_types: set = set()
        for t in recv:
            var_types.add(t[1] if is_coll(t) else t)
        if not var_types:  # the receiver failed: AQL types the variable with its Nothing
            var_types = set(getattr(recv_node, "nothing", set()))
        if node.var_type is not None:
            dt = self.type_spec(node.var_type, node)
            if dt is not None:
                dts = self.decl_types(dt)
                for t in list(var_types):
                    if not any(self.assignable(d, t) for d in dts):
                        var_types.add(nothing(f"{self.tstr(t)} is incompatible with declaration "
                                              f"{self.tset(dts)}."))
        lambda_types = set()
        if node.var in env:
            lambda_types.add(nothing(f"Variable {node.var} overrides an existing value."))
        new_env = dict(env)
        new_env[node.var] = var_types
        body_types = self.check(body, new_env)
        node.lambda_inf = getattr(body, "inf", ({}, {}))[0]
        for ev in var_types:  # AstValidator.caseLambda keeps Nothing variable types
            for ex in body_types:
                lambda_types.add(("Lambda", node.var, ev, ex))
        real_lambdas = {t for t in lambda_types if t[0] == "Lambda"}
        if not real_lambdas:
            node.types = set()
            return set()
        if node.arrow:
            types = self.collection_call(node, node.name, [recv, real_lambdas])
        else:
            types = self.call_or_apply(node, node.name, [recv, real_lambdas])
        return self.finish(node, types)

    def infer_kind(self, node: Node, var: str, env: dict, arg_types: set, type_of: bool) -> tuple[dict, dict]:
        """AstValidator.inferOclIsKindOfTypes / inferOclIsTypeOfTypes."""
        original = env.get(var)
        if not original:
            return {}, {}
        true_t, false_t = set(), set()
        when_true, when_false = ["Always false:"], ["Always true:"]
        for o in original:
            if o == ANY:
                continue
            for a in arg_types:
                la = self.lower(a, a)
                if la is None or o[0] == "Nothing":
                    continue
                if not type_of:
                    if self.assignable(la, o):
                        true_t.add(o)
                        when_false.append(f"Nothing inferred when {var} ({self.tstr(o)}) is not kind of {self.tstr(a)}")
                    elif self.assignable(o, la):
                        true_t.add(la)
                        false_t.add(o)
                    else:
                        inter = self.intersection(o, la)
                        if not inter:
                            when_true.append(f"Nothing inferred when {var} ({self.tstr(o)}) is kind of {self.tstr(a)}")
                            false_t.add(o)
                        else:
                            true_t.update(inter)
                            false_t.add(o)
                else:
                    lo = self.lower(o, la)
                    if la == o:
                        true_t.add(la)
                        ups = [s for s in self.m.subs(o[1]) if o[1] in self.m.c.get(s, {}).get("superTypes", [])] \
                            if o[0] == "EC" else []
                        if not ups:
                            when_false.append(f"Nothing inferred when {var} ({self.tstr(o)}) is not type of "
                                              f"{self.tstr(a)}")
                        false_t.update(("EC", u) for u in ups)
                    elif lo is not None and self.assignable(lo, la):
                        true_t.add(la)
                        false_t.add(o)
                    else:
                        when_true.append(f"Nothing inferred when {var} ({self.tstr(o)}) is type of {self.tstr(a)}")
                        false_t.add(o)
        if not arg_types or ANY in original:
            return ({var: true_t} if true_t else {}), ({var: false_t} if false_t else {})
        if true_t:
            t_map = {var: true_t}
        else:
            t_map = {}
            self.report("INFO", "\n".join(when_true), node)
        if false_t:
            f_map = {var: false_t}
        else:
            f_map = {}
            self.report("INFO", "\n".join(when_false), node)
        return t_map, f_map

    # ------------------------------------------------------------------- hints
    def hint_for(self, msg: str, node: Node) -> str | None:
        m = re.match(r"(?:Empty collection: )?Feature (\w+) not found in EClass (\w+)", msg)
        if m:
            return self.feature_hint(m.group(1), msg, node)
        m = re.match(r"Couldn't find the '(\w+)\((.*)\)' service", msg)
        if m:
            return self.service_hint(m.group(1), m.group(2), node)
        if msg.startswith("Attempt to access feature"):
            return "the value is null (or not a model element): check the previous step"
        return None

    def feature_hint(self, name: str, msg: str, node: Node) -> str | None:
        classes = re.findall(r"not found in EClass (\w+)", msg)
        parts = []
        q = None
        for cls in classes[:1]:
            hits = [h for h in self.m.resolve_simple(cls) if self.m.is_class(h)]
            if hits:
                q = hits[0]
        if q:
            names = self.m.feature_names(q)
            close = difflib.get_close_matches(name, names, 3, 0.6)
            if close:
                parts.append("did you mean " + ", ".join(close) + "?")
            subs = [s for s in self.m.subs(q) if self.m.feature(s, name) is not None]
            if subs:
                tops = [s for s in subs if not any(x in subs for x in self.m.c[s].get("superTypes", []))]
                parts.append(f"{name} exists on subtypes of {q} ({', '.join(tops[:5])}"
                             f"{', …' if len(tops) > 5 else ''}): narrow first with ->filter({tops[0]}) "
                             f"(valid at run time without it, but the validators of diagrams and M2Doc report it)")
        if name in self.s.aql or self.m.all_operation_names() & {name}:
            parts.append(f"{name} is a service: call it with parentheses, {name}()")
        if node.kind == "feature" and not parts:
            owners = self.m.classes_with_feature(name)
            if owners:
                parts.append(f"declared by {', '.join(owners[:4])}{', …' if len(owners) > 4 else ''}")
            else:
                parts.append("no class of the metamodel has this feature (lookup.py search)")
        if "ModelElement" in classes or "EAnnotation" in classes:
            parts.append("the step before has no precise type (eContainer(), eContents(), eInverse()…): "
                         "give it one, e.g. eContainer(pkg::Class)")
        return " ".join(parts) or None

    def service_hint(self, name: str, sig: str, node: Node) -> str | None:
        parts = []
        recv_s = sig.split(",")[0]
        in_aql = name in self.s.aql
        in_capella = name in self.s.capella
        in_m2doc = name in self.s.m2doc
        if name == "not":
            parts.append("'not' binds tighter than comparisons: write not (a = b)")
        if name in ("divOp", "add", "sub", "mult") and "Integer" in sig and "Double" in sig:
            parts.append("Integer and Real don't mix: write 2.0 instead of 2")
        if name in ("divOp", "add", "sub", "mult") and "Long" in sig and "Integer" in sig:
            parts.append("Long (e.g. ->sum()) and Integer don't mix: convert with .toLong()")
        if name == "aqlFeatureAccess":
            if "EClassifier=" in recv_s and self.m.kind(self.qual(recv_s)) == "enum":
                parts.append("an enumeration value has no features: compare it with pkg::Enum::LITERAL or use "
                             ".toString()")
            elif recv_s.startswith("java.lang."):
                parts.append("this value is not a model element (it is a " + recv_s.replace("java.lang.", "") + ")")
        elif not node.arrow and recv_s.startswith(("Sequence", "Set")) is False and in_aql and any(
                s["receiver"].startswith(("Collection", "Sequence", "OrderedSet")) for s in self.s.aql[name]) \
                and node.kind in ("call", "iterate") and not node.arrow and self._recv_is_coll(node):
            parts.append(f"'.' applies {name} to each element: use ->{name}(…) on a collection")
        elif node.kind in ("call",) and node.arrow and recv_s.startswith("Set(") and in_aql and not any(
                s["receiver"].startswith(("Collection", "Sequence", "OrderedSet", "Object", "T"))
                for s in self.s.aql[name]):
            parts.append(f"'->' wraps a single value into a collection: use .{name}(…)")
        if not in_aql and in_capella and self.context not in SIRIUS_CONTEXTS:
            parts.append(f"{name}() is a Capella Java service: it only exists in Capella's Sirius contexts "
                         f"(Interpreter, title blocks, diagram definitions), not in M2Doc or standard AQL")
        if not in_aql and in_m2doc and self.context != "m2doc":
            parts.append(f"{name}() is an M2Doc service: it only exists in M2Doc templates")
        if (not in_aql and not in_capella and not in_m2doc and name not in self.m.all_operation_names()
                and name not in aqlparse.OPERATOR_SERVICE.values()):
            pool = set(self.s.aql) | self.m.all_operation_names()
            if self.context in SIRIUS_CONTEXTS:
                pool |= set(self.s.capella)
            if self.context == "m2doc":
                pool |= set(self.s.m2doc)
            close = difflib.get_close_matches(name, sorted(pool), 3, 0.7)
            if close:
                parts.append("did you mean " + ", ".join(close) + "?")
            if name not in ("aqlFeatureAccess",):
                q = None
                if recv_s.startswith("EClassifier="):
                    q = self.qual(recv_s)
                if q and self.m.feature(q, name) is not None:
                    parts.append(f"{name} is a feature: remove the parentheses")
                elif any(self.m.c[c].get("features") and any(f["name"] == name for f in self.m.c[c]["features"])
                         for c in self.m.c):
                    parts.append(f"{name} is a feature name, not a service: remove the parentheses")
        elif in_aql and not parts:
            arities = sorted({len(s["params"]) for s in self.s.aql[name]})
            given = len(node.args) - 1 if node.kind == "call" else 1
            if given not in arities:
                parts.append(f"{name} takes {' or '.join(str(a) for a in arities)} argument(s) besides the "
                             f"receiver (aql-services-reference.md)")
            else:
                recvs = sorted({s["receiver"] for s in self.s.aql[name]})
                parts.append(f"{name} applies to: {', '.join(recvs)} (aql-services-reference.md)")
        if not parts:
            for label, sigs, ok in (("M2Doc", self.s.m2doc, self.context == "m2doc"),
                                    ("Capella", self.s.capella, self.context in SIRIUS_CONTEXTS)):
                if ok and name in sigs:
                    recvs = sorted({x["receiver"] for x in sigs[name]})
                    parts.append(f"the {label} service {name} applies to: {', '.join(recvs[:8])}")
                    break
        return " ".join(parts) or None

    def _recv_is_coll(self, node: Node) -> bool:
        r = node.args[0]
        return any(is_coll(t) for t in getattr(r, "types", set()))

    def qual(self, s: str) -> str | None:
        n = s.split("=")[-1].rstrip(")")
        hits = self.m.resolve_simple(n)
        return hits[0] if hits else None

    # ------------------------------------------------------------------- traps
    def traps(self, node: Node) -> None:
        for child in node.args:
            self.traps(child)
        if node.kind == "let":
            for _n, _d, value, _s in node.value:
                self.traps(value)
        k = node.kind
        if k == "binary" and node.name in ("=", "==", "<>", "!="):
            self.trap_equality(node)
        if k == "binary" and node.name in ("<", ">", "<=", ">=", "=", "==", "<>", "!="):
            self.trap_numbers(node)
        if k == "call" and node.name == "allInstances":
            self.report("WARNING", "allInstances() is empty in the Capella Interpreter view", node,
                        "use self.eContainerOrSelf(capellamodeller::SystemEngineering).eAllContents(pkg::Class)",
                        source="trap")
        if k == "iterate" and node.name == "select":
            body = node.args[1]
            if body.kind == "call" and body.name in ("oclIsKindOf", "oclIsTypeOf") and \
                    body.args[0].kind == "var" and body.args[0].name == node.var and body.args[1].kind == "type":
                self.report("INFO", "select(x | x.oclIsKindOf(T)) keeps the declared type in some validators",
                            node, "->filter(T) does the same and types the result", source="trap")

    def kinds(self, node: Node) -> set:
        return getattr(node, "types", set())

    def trap_equality(self, node: Node) -> None:
        left, right = node.args
        for a, b in ((left, right), (right, left)):
            at, bt = self.kinds(a), self.kinds(b)
            if not at or not bt or ANY in at or ANY in bt:
                continue
            if all(self.jtype(t) == "java.lang.String" for t in bt):
                if all(t[0] == "EC" and self.m.kind(t[1]) == "enum" for t in at):
                    enum = next(iter(at))[1]
                    lit = b.value if b.kind == "lit" else None
                    lits = self.m.c[enum].get("literals", [])
                    sugg = f"{enum}::{lit}" if lit in lits else f"{enum}::{lits[0] if lits else 'LITERAL'}"
                    self.report("WARNING", f"an enumeration value ({enum}) compared with a string is always "
                                           f"{'false' if node.name in ('=', '==') else 'true'}", node,
                                f"compare with the literal ({sugg}) or use .toString() = '…'", source="trap")
                    return
                if all(self.jtype(t) == "java.lang.Boolean" for t in at):
                    self.report("WARNING", "a Boolean compared with a string is always "
                                           f"{'false' if node.name in ('=', '==') else 'true'}", node,
                                "compare with true / false (no quotes), or just use the Boolean", source="trap")
                    return
                if all(self.jtype(t) == "eobject" for t in at):
                    self.report("WARNING", "a model element compared with a string is always "
                                           f"{'false' if node.name in ('=', '==') else 'true'}", node,
                                "compare its name: x.name = '…'", source="trap")
                    return

    def trap_numbers(self, node: Node) -> None:
        left, right = node.args
        lj = {self.jtype(t) for t in self.kinds(left)}
        rj = {self.jtype(t) for t in self.kinds(right)}
        if not lj or not rj or None in lj or None in rj:
            return
        pair = lj | rj
        if len(lj) == 1 and len(rj) == 1 and lj != rj and pair <= NUMBERS:
            a, b = (x.replace("java.lang.", "") for x in (next(iter(lj)), next(iter(rj))))
            if "Long" in (a, b) and "Integer" in (a, b):
                hint = "->sum() returns a Long: compare with 3.toLong(), or convert the sum"
            else:
                hint = "write both sides as Real (2.0) or both as Integer"
            if node.name in ("=", "==", "<>", "!="):
                msg = f"{a} compared with {b}: never equal (1 = 1.0 is false)"
            else:
                msg = f"{a} compared with {b}: fails when evaluated"
            self.report("WARNING", msg, node, hint, source="trap")


def name_adds_element(name: str) -> bool:
    return name in ("including", "append", "prepend", "insertAt")


class ServiceResult:
    """ServicesValidationResult: types per call, flattening, not-found messages."""

    def __init__(self):
        self.found: list[set] = []
        self.missing: list[tuple] = []

    def add(self, name: str, types: set) -> None:
        self.found.append(set(types))

    def not_found(self, t: tuple) -> None:
        self.missing.append(t)

    def merge(self, other: "ServiceResult") -> None:
        self.found += other.found
        self.missing += other.missing

    def flatten(self, kind: str) -> None:
        self.found = [{(kind, t[1]) if is_coll(t) else (kind, t) for t in ts} for ts in self.found]

    def types(self) -> set:
        aggregated = set()
        if self.found:
            for ts in self.found:
                aggregated |= ts
        else:
            aggregated |= set(self.missing)
        result = set()
        seq_n, set_n, plain_n = [], [], []
        for t in aggregated:
            if is_coll(t) and t[1][0] == "Nothing":
                (seq_n if t[0] == "Seq" else set_n).append(t[1][1])
            elif t[0] == "Nothing":
                plain_n.append(t[1])
            else:
                result.add(t)
        if seq_n:
            result.add(("Seq", nothing("\n".join(dict.fromkeys(seq_n)))))
        if set_n:
            result.add(("Set", nothing("\n".join(dict.fromkeys(set_n)))))
        if plain_n:
            result.add(nothing("\n".join(dict.fromkeys(plain_n))))
        return result


# ----------------------------------------------------------------------------- driver
def parse_type(text: str, checker: Checker) -> set:
    node, diags = aqlparse.parse(text)
    if node is None or node.kind != "type":
        raise SystemExit(f"invalid type: {text} (write pkg::Class, String, Sequence(pkg::Class)…)")
    t = checker.type_spec(node.value, node)
    if t is None:
        raise SystemExit(f"unknown type: {text}")
    return checker.decl_types(t)


def strip_prefix(expr: str) -> tuple[str, int, str | None]:
    """Remove 'aql:' or '{m:…}'; returns (expression, offset, note)."""
    s = expr.strip()
    lead = len(expr) - len(expr.lstrip())
    if s.startswith("aql:"):
        return s[4:], lead + 4, None
    m = re.match(r"^\{m:(.*)\}$", s, re.S)
    if m:
        return m.group(1), lead + 3, None
    m = re.match(r"^(feature|capella|var|service):", s)
    if m:
        return s, lead, m.group(1)
    return s, lead, None


def check_expression(expr: str, context: str = "interpreter", variables: dict[str, set] | None = None) -> dict:
    text, offset, prefix = strip_prefix(expr)
    out = {"expression": expr.strip(), "context": context, "diagnostics": [], "type": None}
    if prefix:
        diags = check_prefixed(text, prefix, context)
        out["diagnostics"] = [d.as_dict() for d in diags]
        out["ok"] = not any(d.severity == "ERROR" for d in diags)
        return out
    checker = Checker(context, variables)
    ast, diags = aqlparse.parse(text)
    checker.diags = list(diags)
    if ast is not None:
        env = dict(checker.base_vars)
        types = checker.check(ast, env)
        checker.traps(ast)
        names = sorted(checker.short(t) for t in types)
        out["type"] = (" | ".join(names) if len(names) <= 8
                       else " | ".join(names[:8]) + f" | … ({len(names)} types)") if names else None
        if context == "interpreter" and ast.kind == "call" and ast.name == "sep":
            checker.report("INFO", "the Interpreter view shows ->sep(…) as a list of items and separators",
                           ast, "add ->toString() to get one line of text", source="trap")
    merged: dict[tuple, Diagnostic] = {}
    counts: dict[tuple, int] = {}
    for d in checker.diags:
        key = (d.severity, d.source, d.message)
        if key not in merged:
            d.start += offset
            d.end += offset
            merged[key] = d
        counts[key] = counts.get(key, 0) + 1
    for key, d in merged.items():
        if counts[key] > 1 and d.source != "syntax":
            d.message += f" (x{counts[key]})"
    checker.diags = list(merged.values())
    out["diagnostics"] = [d.as_dict() for d in checker.diags]
    out["ok"] = not any(d.severity == "ERROR" or (d.severity == "INFO" and "not found" in d.message)
                        for d in checker.diags)
    return out


def check_prefixed(text: str, prefix: str, context: str) -> list[Diagnostic]:
    rest = text.split(":", 1)[1].strip()
    if prefix == "capella":
        q = json.loads((DATA / "semantic-browser-queries.json").read_text(encoding="utf-8"))
        names = {x.get("name") for x in q.get("queries", [])} | {x.get("id") for x in q.get("queries", [])}
        names.discard(None)
        if rest not in names:
            close = difflib.get_close_matches(rest, sorted(names), 3, 0.6)
            return [Diagnostic("ERROR", "validation", f"unknown capella: query '{rest}'", 0, len(text),
                               ("did you mean " + ", ".join(close) + "?") if close else
                               "see references/semantic-browser-queries.md")]
        return [Diagnostic("INFO", "trap", "capella: queries are not AQL: valid in title blocks and the "
                                           "Interpreter only", 0, len(text))]
    if prefix == "feature":
        m = model()
        if not any(any(f["name"] == rest for f in c.get("features", [])) for c in m.c.values()):
            return [Diagnostic("ERROR", "validation", f"no class has a feature '{rest}'", 0, len(text))]
        return [Diagnostic("INFO", "trap", "feature: reads one feature of the element (title blocks)", 0, len(text))]
    return [Diagnostic("INFO", "trap", f"'{prefix}:' is a Sirius interpreter prefix, not AQL", 0, len(text))]


MAX_LINES = 8


def shorten(msg: str) -> str:
    """AQL lists one line per failing type combination: keep the first ones."""
    lines = msg.split("\n")
    if len(lines) <= MAX_LINES:
        return msg
    return "\n".join(lines[:MAX_LINES] + [f"… ({len(lines) - MAX_LINES} more lines)"])


def format_text(r: dict) -> str:
    lines = [f"> {r['expression']}"]
    for d in r["diagnostics"]:
        msg = shorten(d["message"]).replace("\n", "\n           ")
        lines.append(f"  {d['severity']:<7} [{d['source']}] {msg}  (at {d['start']}-{d['end']})")
        if d.get("hint"):
            lines.append(f"           hint: {d['hint']}")
    if r.get("type"):
        lines.append(f"  type: {r['type']}")
    lines.append("  OK" if r["ok"] else "  FAIL")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("expressions", nargs="*")
    ap.add_argument("-f", "--file")
    ap.add_argument("--context", choices=CONTEXTS, default="interpreter")
    ap.add_argument("--self", dest="self_type")
    ap.add_argument("--var", action="append", default=[])
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args(argv)
    exprs = list(args.expressions)
    if args.file:
        for line in Path(args.file).read_text(encoding="utf-8").splitlines():
            if line.strip() and not line.lstrip().startswith("#"):
                exprs.append(line)
    if not exprs:
        ap.error("give an expression or -f FILE")
    probe = Checker(args.context)
    variables = {"self": parse_type(args.self_type, probe) if args.self_type else {ANY}}
    for v in args.var:
        if "=" not in v:
            ap.error(f"--var {v}: write NAME=TYPE")
        n, t = v.split("=", 1)
        variables[n.strip()] = parse_type(t.strip(), probe)
    failed = 0
    for e in exprs:
        r = check_expression(e, args.context, variables)
        failed += not r["ok"]
        if args.quiet and r["ok"] and not r["diagnostics"]:
            continue
        if args.json:
            r = dict(r, diagnostics=[dict(d, message=shorten(d["message"])) for d in r["diagnostics"]])
        print(json.dumps(r, ensure_ascii=False) if args.json else format_text(r))
    if not args.json and len(exprs) > 1:
        print(f"{len(exprs)} expression(s), {failed} failing")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
