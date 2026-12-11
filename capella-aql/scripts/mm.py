"""Shared access to the Capella metamodel index (data/metamodel.json)."""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

DEFAULT_INDEX = Path(__file__).resolve().parent.parent / "data" / "metamodel.json"


class Metamodel:
    def __init__(self, path: Path = DEFAULT_INDEX):
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        self.version: str | None = data.get("capellaVersion")
        self.packages: dict[str, dict] = data["packages"]
        self.classifiers: dict[str, dict] = data["classifiers"]
        self.by_simple_name: dict[str, list[str]] = {}
        for q, c in self.classifiers.items():
            self.by_simple_name.setdefault(c["name"].lower(), []).append(q)
        self._all_super: dict[str, list[str]] = {}
        self._all_sub: dict[str, list[str]] = {}

    # ------------------------------------------------------------- lookup
    def resolve(self, name: str) -> list[str]:
        """Accept 'la::LogicalComponent', 'la.LogicalComponent' or 'LogicalComponent'."""
        name = name.strip().replace(".", "::")
        if name in self.classifiers:
            return [name]
        if "::" in name:
            pkg, simple = name.split("::", 1)
            hits = [q for q in self.by_simple_name.get(simple.lower(), [])
                    if self.classifiers[q]["package"].lower() == pkg.lower()]
            return hits
        return list(self.by_simple_name.get(name.lower(), []))

    def get(self, qname: str) -> dict:
        return self.classifiers[qname]

    def is_class(self, qname: str) -> bool:
        return self.classifiers.get(qname, {}).get("kind") == "class"

    # ---------------------------------------------------------- hierarchy
    def all_supertypes(self, qname: str) -> list[str]:
        """Linearised supertypes, nearest first, without duplicates."""
        if qname not in self._all_super:
            seen: list[str] = []
            queue = list(self.classifiers.get(qname, {}).get("superTypes", []))
            while queue:
                s = queue.pop(0)
                if s in seen:
                    continue
                seen.append(s)
                queue.extend(self.classifiers.get(s, {}).get("superTypes", []))
            self._all_super[qname] = seen
        return self._all_super[qname]

    def all_subtypes(self, qname: str) -> list[str]:
        if qname not in self._all_sub:
            seen: list[str] = []
            stack = list(self.classifiers.get(qname, {}).get("subTypes", []))
            while stack:
                s = stack.pop()
                if s in seen:
                    continue
                seen.append(s)
                stack.extend(self.classifiers.get(s, {}).get("subTypes", []))
            self._all_sub[qname] = sorted(seen)
        return self._all_sub[qname]

    def concrete_subtypes(self, qname: str, include_self: bool = True) -> list[str]:
        cands = ([qname] if include_self else []) + self.all_subtypes(qname)
        return [c for c in cands if self.is_class(c) and not self.classifiers[c]["abstract"]]

    def conforms(self, sub: str, sup: str) -> bool:
        """True when an instance of `sub` is also an instance of `sup` (oclIsKindOf)."""
        if sup in ("ecore::EObject",):
            return True
        return sub == sup or sup in self.all_supertypes(sub)

    # ----------------------------------------------------------- features
    def all_features(self, qname: str) -> list[tuple[str, dict]]:
        """(owner, feature) for own then inherited features. First definition wins."""
        out: list[tuple[str, dict]] = []
        seen: set[str] = set()
        for owner in [qname] + self.all_supertypes(qname):
            for f in self.classifiers.get(owner, {}).get("features", []):
                if f["name"] not in seen:
                    seen.add(f["name"])
                    out.append((owner, f))
        return out

    def feature(self, qname: str, name: str) -> tuple[str, dict] | None:
        for owner, f in self.all_features(qname):
            if f["name"] == name:
                return owner, f
        return None

    def all_operations(self, qname: str) -> list[tuple[str, dict]]:
        out = []
        for owner in [qname] + self.all_supertypes(qname):
            for o in self.classifiers.get(owner, {}).get("operations", []):
                out.append((owner, o))
        return out

    def declaring_classes(self, feature_name: str) -> list[tuple[str, dict]]:
        return [(q, f) for q, c in self.classifiers.items()
                for f in c.get("features", []) if f["name"] == feature_name]


@lru_cache(maxsize=None)
def load(path: str | None = None) -> Metamodel:
    return Metamodel(Path(path) if path else DEFAULT_INDEX)


def fmt_feature(f: dict, owner: str | None = None, long: bool = True) -> str:
    mult = "[*]" if f["many"] else ("[1]" if f.get("lower", 0) >= 1 else "[0..1]")
    flags = []
    if f.get("containment"):
        flags.append("containment")
    if f.get("derived"):
        flags.append("derived" + (f" = {f['derivation']}" if f.get("derivation") else ""))
    if f.get("opposite"):
        flags.append(f"opposite {f['opposite'].split('::')[-1]}")
    if f.get("default") is not None:
        flags.append(f"default {f['default']}")
    s = f"{f['name']} : {f['type']}{mult}"
    if flags:
        s += "  (" + "; ".join(flags) + ")"
    if owner:
        s += f"  <- {owner}"
    if long and f.get("description"):
        s += f"\n      {f['description']}"
    return s
