#!/usr/bin/env python3
"""Build a JSON index of the Capella metamodel from its Ecore files.

The index is what the skill uses to check type and feature names before
writing an AQL query, instead of guessing them.

Usage:
    python build_metamodel_index.py <capella-source-checkout> [-o OUT.json]

The checkout is a clone of https://github.com/eclipse-capella/capella at a
release tag, e.g.:
    git clone --depth 1 --branch v7.0.1 https://github.com/eclipse-capella/capella

Only the generated (".gen") Ecore files are read: they are the ones Capella
actually registers at runtime.

Naming: in AQL a type is written <EPackage name>::<EClass name>, e.g.
la::LogicalComponent. Sub-packages (information/communication, ...) are
registered under their own short name, e.g. datatype::NumericType
(see references/capella-metamodel.md for the caveat).
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

XSI_TYPE = "{http://www.w3.org/2001/XMLSchema-instance}type"
ECORE_NS_URI = "http://www.eclipse.org/emf/2002/Ecore"

ECORE_GLOBS = [
    "common/plugins/org.polarsys.capella.common.data.core.gen/model/*.ecore",
    "common/plugins/org.polarsys.capella.common.data.behavior.gen/model/*.ecore",
    "common/plugins/org.polarsys.capella.common.data.activity.gen/model/*.ecore",
    "common/plugins/org.polarsys.capella.common.re.gen/model/*.ecore",
    "common/plugins/org.polarsys.capella.common.libraries.gen/model/*.ecore",
    "core/plugins/org.polarsys.capella.core.data.gen/model/*.ecore",
]

# Packages that Capella models reference but that are not in this repository.
EXTERNAL_FILES = {
    "eMDE.ecore": "emde",  # Kitalpha extension mechanism (ExtensibleElement...)
}

# Features of external classes that Capella models use (from Kitalpha eMDE).
EXTERNAL_FEATURES = {
    "emde::ExtensibleElement": [{
        "name": "ownedExtensions", "kind": "reference", "type": "emde::ElementExtension",
        "lower": 0, "many": True, "containment": True,
        "description": "Viewpoint extension objects attached to this element "
                       "(e.g. Requirements VP or Property Values VP data)."}],
}

DOC_SOURCE = "http://www.polarsys.org/kitalpha/ecore/documentation"
DERIVED_SOURCE = "http://www.polarsys.org/capella/derived"
GENMODEL_SOURCE = "http://www.eclipse.org/emf/2002/GenModel"
LABEL_SOURCE = "http://www.polarsys.org/capella/2007/BusinessInformation"


def clean_doc(text: str | None) -> str | None:
    if not text:
        return None
    text = text.replace("\r", " ").replace("\n", " ")
    text = re.sub(r"\[\s*source\s*:[^\]]*\]", "", text, flags=re.I)
    text = re.sub(r"\s+", " ", text).strip()
    if text.lower() in {"", "none", "n/a", "na", "tbd"}:
        return None
    return text


def annotation(el: ET.Element, source: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for ann in el.findall("eAnnotations"):
        if ann.get("source") == source:
            for d in ann.findall("details"):
                out[d.get("key", "")] = d.get("value", "")
    return out


def description(el: ET.Element) -> str | None:
    doc = annotation(el, DOC_SOURCE).get("description")
    if not clean_doc(doc):
        doc = annotation(el, GENMODEL_SOURCE).get("documentation")
    return clean_doc(doc)


class Builder:
    def __init__(self, root: Path):
        self.root = root
        self.files: dict[str, ET.Element] = {}   # basename -> root EPackage
        self.file_pkg: dict[str, str] = {}       # basename -> package name
        self.packages: dict[str, dict] = {}
        self.classifiers: dict[str, dict] = {}

    # ---------------------------------------------------------------- refs
    def resolve(self, ref: str | None, cur_file: str) -> str | None:
        """Turn an Ecore href into 'pkg::Name'."""
        if not ref:
            return None
        ref = ref.split()[-1]  # drop leading 'ecore:EClass ' etc.
        if "#//" not in ref:
            return ref
        where, path = ref.split("#//", 1)
        parts = path.split("/")
        name = parts[-1]
        if where.startswith(ECORE_NS_URI):
            return f"ecore::{name}"
        base = os.path.basename(where) if where else cur_file
        if base in EXTERNAL_FILES:
            return f"{EXTERNAL_FILES[base]}::{name}"
        pkg = self.file_pkg.get(base)
        if pkg is None:
            return f"?{base}::{name}"
        if len(parts) > 1:  # sub-package
            pkg = parts[-2]
        return f"{pkg}::{name}"

    def resolve_feature(self, ref: str | None, cur_file: str) -> str | None:
        """'#//AbstractFunction/allocationBlocks' -> 'fa::AbstractFunction.allocationBlocks'."""
        if not ref:
            return None
        ref = ref.split()[-1]
        where, path = ref.split("#//", 1)
        *cls_path, feat = path.split("/")
        cls = self.resolve(f"{where}#//{'/'.join(cls_path)}", cur_file)
        return f"{cls}.{feat}"

    # --------------------------------------------------------------- parse
    def load(self) -> None:
        for pattern in ECORE_GLOBS:
            for f in sorted(self.root.glob(pattern)):
                tree = ET.parse(f)
                pkg = tree.getroot()
                self.files[f.name] = pkg
                self.file_pkg[f.name] = pkg.get("name")
        if not self.files:
            sys.exit(f"No Ecore files found under {self.root}")
        for fname, pkg in self.files.items():
            self.parse_package(pkg, fname, parent=None)

    def parse_package(self, pkg: ET.Element, fname: str, parent: str | None) -> None:
        name = pkg.get("name")
        if name in self.packages:
            raise SystemExit(f"Duplicate package name {name!r}: AQL would be ambiguous")
        self.packages[name] = {
            "nsURI": pkg.get("nsURI"),
            "file": fname,
            "parent": parent,
            "description": description(pkg),
        }
        for c in pkg.findall("eClassifiers"):
            self.parse_classifier(c, name, fname)
        for sub in pkg.findall("eSubpackages"):
            self.parse_package(sub, fname, parent=name)

    def parse_classifier(self, c: ET.Element, pkg: str, fname: str) -> None:
        kind = c.get(XSI_TYPE, "").split(":")[-1]
        qname = f"{pkg}::{c.get('name')}"
        entry: dict = {"name": c.get("name"), "package": pkg}
        doc = description(c)
        if kind == "EClass":
            entry["kind"] = "class"
            entry["abstract"] = c.get("abstract") == "true"
            entry["interface"] = c.get("interface") == "true"
            supers = [s for s in (c.get("eSuperTypes") or "").split() if "#//" in s]
            entry["superTypes"] = [self.resolve(s, fname) for s in supers]
            label = annotation(c, LABEL_SOURCE).get("Label")
            if label and label != entry["name"]:
                entry["label"] = label
            entry["features"] = [self.parse_feature(f, fname)
                                 for f in c.findall("eStructuralFeatures")]
            ops = [self.parse_operation(o, fname) for o in c.findall("eOperations")]
            if ops:
                entry["operations"] = ops
        elif kind == "EEnum":
            entry["kind"] = "enum"
            entry["literals"] = [lit.get("name") for lit in c.findall("eLiterals")]
        else:
            entry["kind"] = "datatype"
            entry["instanceClassName"] = c.get("instanceClassName")
        if doc:
            entry["description"] = doc
        self.classifiers[qname] = entry

    def type_of(self, el: ET.Element, fname: str) -> str | None:
        t = el.get("eType")
        if not t:
            g = el.find("eGenericType")
            t = g.get("eClassifier") if g is not None else None
        return self.resolve(t, fname)

    def parse_feature(self, f: ET.Element, fname: str) -> dict:
        is_ref = f.get(XSI_TYPE, "").endswith("EReference")
        upper = int(f.get("upperBound", "1"))
        feat: dict = {
            "name": f.get("name"),
            "kind": "reference" if is_ref else "attribute",
            "type": self.type_of(f, fname),
            "lower": int(f.get("lowerBound", "0")),
            "many": upper == -1 or upper > 1,
        }
        if is_ref and f.get("containment") == "true":
            feat["containment"] = True
        if f.get("derived") == "true":
            feat["derived"] = True
            expr = annotation(f, DERIVED_SOURCE).get("viatra.expression")
            if expr:
                feat["derivation"] = re.sub(r"\s+", " ", expr).strip()
        if f.get("changeable") == "false":
            feat["readOnly"] = True
        if f.get("eOpposite"):
            feat["opposite"] = self.resolve_feature(f.get("eOpposite"), fname)
        if f.get("defaultValueLiteral") is not None:
            feat["default"] = f.get("defaultValueLiteral")
        doc = description(f)
        if doc:
            feat["description"] = doc
        return feat

    def parse_operation(self, o: ET.Element, fname: str) -> dict:
        upper = int(o.get("upperBound", "1"))
        op = {
            "name": o.get("name"),
            "type": self.type_of(o, fname),
            "many": upper == -1 or upper > 1,
            "parameters": [{"name": p.get("name"), "type": self.type_of(p, fname)}
                           for p in o.findall("eParameters")],
        }
        doc = description(o)
        if doc:
            op["description"] = doc
        return op

    # ------------------------------------------------------------- derived
    def add_external_stubs(self) -> None:
        """Classes referenced from outside the repo get a stub entry."""
        known = set(self.classifiers)
        missing: set[str] = set()
        for c in self.classifiers.values():
            for s in c.get("superTypes", []):
                if s not in known:
                    missing.add(s)
        for q in sorted(missing):
            pkg, name = q.split("::", 1)
            self.packages.setdefault(pkg, {"nsURI": None, "file": None, "parent": None,
                                           "description": "External package (not in the Capella repository)."})
            self.classifiers[q] = {"name": name, "package": pkg, "kind": "class",
                                   "abstract": True, "interface": False,
                                   "superTypes": [], "external": True,
                                   "features": EXTERNAL_FEATURES.get(q, [])}

    def add_subtypes(self) -> None:
        for c in self.classifiers.values():
            if c["kind"] == "class":
                c["subTypes"] = []
        for q, c in self.classifiers.items():
            for s in c.get("superTypes", []):
                self.classifiers[s]["subTypes"].append(q)


def git_tag(root: Path) -> str | None:
    try:
        return subprocess.run(["git", "-C", str(root), "describe", "--tags"],
                              capture_output=True, text=True, check=True).stdout.strip()
    except Exception:
        return None



# Derived features that Capella computes with a Java helper (org.polarsys.capella.core.data.helpers)
# differently from the VIATRA definition stored in the .ecore. The index shows Capella's behaviour,
# written in AQL, and keeps the stored definition in "storedDerivation". The offline runner runs
# the helpers themselves, so each override can be checked against it (equal on every element).
DERIVATION_OVERRIDES = {
    "cs::PhysicalLink.sourcePhysicalPort":
        "self.linkEnds->first()->collect(e | if e.oclIsKindOf(cs::PhysicalLinkEnd) then e.oclAsType(cs::PhysicalLinkEnd).port else e endif)->filter(cs::PhysicalPort)->first()",
    "cs::PhysicalLink.targetPhysicalPort":
        "self.linkEnds->at(2)->collect(e | if e.oclIsKindOf(cs::PhysicalLinkEnd) then e.oclAsType(cs::PhysicalLinkEnd).port else e endif)->filter(cs::PhysicalPort)->first()",
    "ctx::SystemComponent.capabilityInvolvements": "self.involvingInvolvements->filter(ctx::CapabilityInvolvement)",
    "cs::AbstractPhysicalArtifact.allocatorConfigurationItems":
        "self.incomingTraces->filter(epbs::PhysicalArtifactRealization).sourceElement->filter(epbs::ConfigurationItem)",
    "fa::ComponentPort.delegatedComponentPorts":
        "self.outgoingInformationFlows->filter(fa::ComponentExchange)->select(e | e.kind = fa::ComponentExchangeKind::DELEGATION).target->filter(fa::ComponentPort)",
    "fa::ComponentPort.delegatingComponentPorts":
        "self.incomingInformationFlows->filter(fa::ComponentExchange)->select(e | e.kind = fa::ComponentExchangeKind::DELEGATION).source->filter(fa::ComponentPort)",
    "la::LogicalComponent.realizingPhysicalComponents": "self.realizingComponents->filter(pa::PhysicalComponent)",
    "la::LogicalComponent.realizedSystemComponents": "self.realizedComponents->filter(ctx::SystemComponent)",
    "pa::PhysicalComponent.realizedLogicalComponents": "self.realizedComponents->filter(la::LogicalComponent)",
    "ctx::SystemComponent.realizedEntities": "self.realizedComponents->filter(oa::Entity)",
    "ctx::SystemComponent.realizingLogicalComponents": "self.realizingComponents->filter(la::LogicalComponent)",
    "oa::Entity.realizingSystemComponents": "self.realizingComponents->filter(ctx::SystemComponent)",
    # found by comparing the stored definitions with Capella's helpers on 314 test models
    "capellacore::Classifier.containedProperties":
        "self.ownedFeatures->select(f | f.oclIsTypeOf(information::Property))",
    "capellacore::Involvement.involver": "self.eContainer()->filter(capellacore::InvolverElement)->first()",
    "capellacore::InvolverElement.involvedInvolvements": "self.eContents()->filter(capellacore::Involvement)",
    "ctx::CapabilityInvolvement.capability": "self.eContainer()->filter(ctx::Capability)->first()",
    "ctx::MissionInvolvement.mission": "self.eContainer()->filter(ctx::Mission)->first()",
    "ctx::SystemComponent.involvingCapabilities":
        "self.involvingInvolvements->filter(ctx::CapabilityInvolvement).eContainer()->filter(ctx::Capability)",
    "ctx::SystemComponent.involvingMissions":
        "self.involvingInvolvements->filter(ctx::MissionInvolvement).eContainer()->filter(ctx::Mission)",
    "capellacommon::CapabilityRealizationInvolvedElement.involvingCapabilityRealizations":
        "self.involvingInvolvements->filter(capellacommon::CapabilityRealizationInvolvement).eContainer()->filter(la::CapabilityRealization)",
    "datavalue::NumericValue.numericType":  # expressions have their own helpers, which give null
        "if self.oclIsKindOf(datavalue::BinaryExpression) or self.oclIsKindOf(datavalue::UnaryExpression) then null else self.abstractType->filter(datatype::NumericType)->first() endif",
    "la::LogicalComponent.subLogicalComponents": "self.ownedFeatures->filter(cs::Part).type->filter(la::LogicalComponent)",
    "pa::PhysicalComponent.subPhysicalComponents":
        "self.ownedFeatures->filter(cs::Part).type->select(t | t.oclIsTypeOf(pa::PhysicalComponent))",
    "oa::Entity.subEntities": "self.ownedFeatures->filter(cs::Part).type->filter(oa::Entity)",
}


def apply_overrides(classifiers: dict) -> None:
    for key, expr in DERIVATION_OVERRIDES.items():
        cls, name = key.rsplit(".", 1)
        feat = next(f for f in classifiers[cls]["features"] if f["name"] == name)
        if feat.get("derivation"):
            feat["storedDerivation"] = feat["derivation"]
        feat["derivation"] = expr
        feat["derivationSource"] = "Capella Java helper"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("capella_src", type=Path)
    ap.add_argument("-o", "--output", type=Path,
                    default=Path(__file__).resolve().parent.parent / "data" / "metamodel.json")
    args = ap.parse_args()

    b = Builder(args.capella_src)
    b.load()
    b.add_external_stubs()
    b.add_subtypes()
    apply_overrides(b.classifiers)

    unresolved = sorted({f["type"] for c in b.classifiers.values()
                         for f in c.get("features", []) if (f["type"] or "?").startswith("?")})
    if unresolved:
        print("WARNING unresolved types:", unresolved, file=sys.stderr)

    out = {
        "capellaVersion": git_tag(args.capella_src),
        "source": "https://github.com/eclipse-capella/capella",
        "packages": b.packages,
        "classifiers": dict(sorted(b.classifiers.items())),
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    n_cls = sum(1 for c in b.classifiers.values() if c["kind"] == "class")
    n_feat = sum(len(c.get("features", [])) for c in b.classifiers.values())
    print(f"{args.output}: {len(b.packages)} packages, {n_cls} classes, "
          f"{len(b.classifiers) - n_cls} enums/datatypes, {n_feat} features")


if __name__ == "__main__":
    main()
