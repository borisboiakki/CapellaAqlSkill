#!/usr/bin/env python3
"""Unit tests of the static checker (scripts/aqlparse.py, scripts/aql_check.py). Pure Python, no Java.

The cases of tests/aql-check-cases.aql are checked against tests/aql-check-expected.json, the outcomes
and messages of AQL's own validator (written by scripts/check_aql_check.py --write-expected with the
offline runner). Run: python3 -m unittest discover -s tests   (from the skill folder)
"""

import json
import os
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "scripts"))

import aql_check  # noqa: E402
import aqlparse  # noqa: E402
import check_aql_check  # noqa: E402

SE = {"self": {("EC", "capellamodeller::SystemEngineering")}}


def check(expr, context="aql", self_type="capellamodeller::SystemEngineering", **variables):
    env = {"self": {("EC", self_type)} if self_type else {aql_check.ANY}}
    for n, t in variables.items():
        env[n] = {("EC", t)}
    return aql_check.check_expression(expr, context, env)


def messages(r, severity=None, source=None):
    return [d["message"] for d in r["diagnostics"]
            if (severity is None or d["severity"] == severity) and (source is None or d["source"] == source)]


def hints(r):
    return " ".join(d.get("hint") or "" for d in r["diagnostics"])


class AgreementWithAql(unittest.TestCase):
    """The checker against the recorded outcomes of AQL's validator."""

    def test_recorded_cases(self):
        with open(os.path.join(HERE, "aql-check-expected.json"), encoding="utf-8") as fh:
            data = json.load(fh)
        self.assertGreater(len(data["cases"]), 50)
        for case in data["cases"]:
            with self.subTest(expr=case["expression"]):
                r = aql_check.check_expression(case["expression"], "aql", SE)
                self.assertEqual(check_aql_check.checker_outcome(r), case["outcome"])
                expected = set(case["messages"])
                got = check_aql_check.checker_messages(r)
                syntax = any(d["source"] == "syntax" for d in r["diagnostics"])
                if syntax:
                    self.assertTrue(expected & got, f"{sorted(expected)} vs {sorted(got)}")
                else:
                    self.assertLessEqual(expected, got)

    def test_cases_file_matches_expected(self):
        path = os.path.join(HERE, "aql-check-cases.aql")
        with open(path, encoding="utf-8") as fh:
            exprs = [x.strip() for x in fh if x.strip() and not x.lstrip().startswith("#")]
        with open(os.path.join(HERE, "aql-check-expected.json"), encoding="utf-8") as fh:
            recorded = [c["expression"] for c in json.load(fh)["cases"]]
        self.assertEqual(exprs, recorded, "rerun check_aql_check.py --write-expected")


class Parser(unittest.TestCase):
    def parse(self, text):
        ast, diags = aqlparse.parse(text)
        return ast, [d.message for d in diags]

    def test_precedence(self):
        ast, errs = self.parse("1 + 2 * 3 = 7 and not false")
        self.assertEqual(errs, [])
        self.assertEqual((ast.kind, ast.name), ("binary", "and"))
        eq = ast.args[0]
        self.assertEqual(eq.name, "=")
        self.assertEqual(eq.args[0].name, "+")
        self.assertEqual(eq.args[0].args[1].name, "*")

    def test_not_binds_tighter_than_comparison(self):
        ast, _ = self.parse("not 1 = 2")
        self.assertEqual((ast.name, ast.args[0].kind), ("=", "unary"))

    def test_navigation(self):
        ast, errs = self.parse("self.a->select(x | x.b).c")
        self.assertEqual(errs, [])
        self.assertEqual((ast.kind, ast.name), ("feature", "c"))
        it = ast.args[0]
        self.assertEqual((it.kind, it.name, it.var, it.arrow), ("iterate", "select", "x", True))

    def test_let_if_literals(self):
        ast, errs = self.parse("let a = 1, b = 'x' in if a > 0 then b else null endif")
        self.assertEqual(errs, [])
        self.assertEqual(ast.kind, "let")
        self.assertEqual([v[0] for v in ast.value], ["a", "b"])
        _, errs = self.parse("Sequence{1, 2}->including(3) + OrderedSet{}")
        self.assertEqual(errs, [])
        _, errs = self.parse("pa::PhysicalComponentNature::NODE")
        self.assertEqual(errs, [])
        _, errs = self.parse(r"'it\'s'")
        self.assertEqual(errs, [])

    def test_typed_lambda_and_union_type(self):
        ast, errs = self.parse("self.eAllContents({la::LogicalComponent | pa::PhysicalComponent})"
                               "->select(c : cs::Component | true)")
        self.assertEqual(errs, [])
        self.assertIsNotNone(ast.var_type)

    def test_errors(self):
        cases = {
            '"abc"': "token recognition error at: '\"'",
            "true && true": "token recognition error at: '&'",
            "self.name.toUpper(": "missing ')'",
            "self.a->select(c | )": "missing expression",
            "self.a->size": "missing '(' after '->size'",
            "self.a->selectx(c | c)": "missing collection service call",
            "self.a->select(c c)": "missing '|' in select(c | expression)",
        }
        for text, msg in cases.items():
            with self.subTest(text=text):
                _, errs = self.parse(text)
                self.assertIn(msg, errs)

    def test_lexer_hints(self):
        _, diags = aqlparse.parse('"abc"')
        self.assertIn("single quotes", diags[0].hint)
        _, diags = aqlparse.parse("a && b")
        self.assertIn("'and'", diags[0].hint)


class Checker(unittest.TestCase):
    def test_valid_queries(self):
        for expr in (
            "self.eAllContents(la::LogicalComponent)->select(c | c.actor)->collect(c | c.name)",
            "self.eAllContents(cs::Component)->select(c | c.oclIsKindOf(la::LogicalComponent))"
            "->collect(c | c.oclAsType(la::LogicalComponent).allocatedLogicalFunctions)",
            "self.eAllContents(cs::Part)->first().type->filter(cs::Component).allocatedFunctions.name",
            "self.eAllContents(pa::PhysicalComponent)->select(c | c.nature = pa::PhysicalComponentNature::NODE)",
            "self.eAllContents(la::LogicalComponent)->first().eContainer(la::LogicalArchitecture).name",
            "let n = self.eAllContents(la::LogicalFunction)->size() in n * 2 + 1",
            "self.eAllContents(la::LogicalComponent).name->sep(', ')->toString()",
            "Sequence{1, 2}->sum() = 3.toLong()",
            "Sequence{1, 2}->sum() > 5.toLong()",
            "5.0 / 2.0 > 1.5",
        ):
            with self.subTest(expr=expr):
                r = check(expr)
                self.assertTrue(r["ok"], r["diagnostics"])
                self.assertEqual(messages(r, "ERROR") + messages(r, "WARNING", "validation"), [])

    def test_types(self):
        self.assertEqual(check("self.eAllContents(la::LogicalComponent)->first().name")["type"], "String")
        self.assertEqual(check("self.eAllContents(la::LogicalComponent)")["type"],
                         "Sequence(la::LogicalComponent)")
        self.assertEqual(check("'a' + 1")["type"], "String")
        self.assertEqual(check("Sequence{1, 2}->sum()")["type"], "Long")

    def test_misspelled_feature_on_element_and_collection(self):
        r = check("self.eAllContents(la::LogicalComponent)->first().nam")
        self.assertEqual(messages(r, "ERROR"), ["Feature nam not found in EClass LogicalComponent"])
        self.assertIn("did you mean name?", hints(r))
        r = check("self.eAllContents(la::LogicalComponent).nam")
        self.assertEqual(messages(r, "INFO"), ["Empty collection: Feature nam not found in EClass LogicalComponent"])
        self.assertFalse(r["ok"])

    def test_feature_of_a_subtype(self):
        r = check("self.eAllContents(cs::Part)->first().type.allocatedFunctions")
        self.assertEqual(messages(r, "ERROR"), ["Feature allocatedFunctions not found in EClass Type"])
        self.assertIn("filter(fa::AbstractFunctionalBlock)", hints(r))

    def test_narrowing(self):
        r = check("self.eAllContents(cs::Component)->first()->collect(c | if c.oclIsKindOf(la::LogicalComponent) "
                  "then c.allocatedLogicalFunctions else null endif)")
        self.assertEqual(messages(r, "ERROR"), [])

    def test_unknown_type_and_literal(self):
        r = check("self.eAllContents(la::LogicalComponant)")
        self.assertEqual(messages(r, "ERROR"), ["invalid type literal la::LogicalComponant"])
        self.assertIn("la::LogicalComponent", hints(r))
        r = check("pa::PhysicalComponentNature::NOD")
        self.assertIn("NODE", hints(r))

    def test_services(self):
        r = check("self.name.substring(1, 2, 3)")
        self.assertTrue(messages(r, "ERROR")[0].startswith("Couldn't find the 'substring("))
        self.assertIn("takes 1 or 2 argument(s)", hints(r))
        r = check("self.ownedArchitectures.size()")
        self.assertFalse(r["ok"])
        r = check("1 + 2.0")
        self.assertIn("Integer and Real don't mix", hints(r))
        r = check("Sequence{1}->sum() + 1")
        self.assertIn(".toLong()", hints(r))

    def test_variables(self):
        r = check("x.name")
        self.assertEqual(messages(r, "ERROR"), ["Couldn't find the 'x' variable"])
        r = check("view.name", "diagram", None, view="la::LogicalComponent")
        self.assertTrue(r["ok"])


class Traps(unittest.TestCase):
    def trap(self, expr, context="interpreter", self_type="capellamodeller::SystemEngineering"):
        return messages(check(expr, context, self_type), source="trap")

    def test_enum_compared_with_string(self):
        t = self.trap("self.eAllContents(pa::PhysicalComponent)->select(c | c.nature = 'NODE')")
        self.assertTrue(any("enumeration" in m for m in t), t)

    def test_boolean_compared_with_string(self):
        t = self.trap("self.eAllContents(la::LogicalComponent)->select(c | c.actor = 'true')")
        self.assertTrue(any("Boolean" in m for m in t), t)

    def test_long_compared_with_integer(self):
        t = self.trap("Sequence{1, 2}->sum() = 3")
        self.assertTrue(any("Long" in m for m in t), t)

    def test_all_instances(self):
        t = self.trap("la::LogicalComponent.allInstances()")
        self.assertTrue(any("allInstances" in m for m in t), t)

    def test_sep_in_interpreter(self):
        self.assertTrue(self.trap("self.eAllContents(la::LogicalComponent).name->sep(', ')"))
        self.assertFalse(self.trap("self.eAllContents(la::LogicalComponent).name->sep(', ')->toString()"))

    def test_no_trap_on_correct_queries(self):
        self.assertEqual(self.trap("self.eAllContents(pa::PhysicalComponent)->select(c | "
                                   "c.nature = pa::PhysicalComponentNature::NODE)"), [])


class Contexts(unittest.TestCase):
    def test_capella_services(self):
        q = "self.eAllContents(la::LogicalComponent)->first().isActor()"
        self.assertTrue(check(q, "interpreter")["ok"])
        self.assertTrue(check(q, "diagram")["ok"])
        for ctx in ("m2doc", "aql"):
            r = check(q, ctx)
            self.assertFalse(r["ok"])
            self.assertIn("Capella Java service", hints(r))

    def test_m2doc_services(self):
        self.assertTrue(check("self.name.asImage()", "m2doc", "la::LogicalComponent")["ok"])
        r = check("self.asImage()", "m2doc", "la::LogicalComponent")
        self.assertFalse(r["ok"])
        self.assertIn("DRepresentation", hints(r))
        r = check("self.name.asImage()", "interpreter", "la::LogicalComponent")
        self.assertIn("M2Doc service", hints(r))

    def test_sirius_types(self):
        self.assertTrue(check("self.eAllContents(diagram::DDiagram)", "interpreter")["ok"])
        r = check("self.eAllContents(diagram::DDiagram)", "aql")
        self.assertFalse(r["ok"])
        self.assertIn("Sirius package", hints(r))

    def test_prefixes(self):
        r = check("aql:self.name")
        self.assertTrue(r["ok"])
        self.assertEqual(r["type"], "String")
        r = check("{m:self.nam}", "m2doc")
        self.assertEqual(r["diagnostics"][0]["start"], 3)
        self.assertFalse(check("capella:Allocated Functions", "title-block")["ok"])
        self.assertTrue(check("feature:name", "title-block")["ok"])


class Metamodel(unittest.TestCase):
    def test_every_feature_reads_on_its_class(self):
        m = aql_check.model()
        n = 0
        for q, c in m.c.items():
            if c.get("kind") != "class":
                continue
            for f in c.get("features", []):
                n += 1
                r = aql_check.check_expression("self." + f["name"], "aql", {"self": {("EC", q)}})
                self.assertEqual(r["diagnostics"], [], f"{q}.{f['name']}")
        self.assertGreater(n, 900)

    def test_capella_helper_derivations(self):
        data = json.load(open(os.path.join(ROOT, "data", "metamodel.json"), encoding="utf-8"))
        n = 0
        for q, c in data["classifiers"].items():
            for f in c.get("features", []):
                if f.get("derivationSource") == "Capella Java helper":
                    n += 1
                    r = aql_check.check_expression(f["derivation"], "aql", {"self": {("EC", q)}})
                    self.assertTrue(r["ok"], f"{q}.{f['name']}: {r['diagnostics']}")
        self.assertGreater(n, 20)


class Cli(unittest.TestCase):
    def run_cli(self, *args):
        return subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "aql_check.py"), *args],
                              capture_output=True, text=True)

    def test_exit_codes_and_json(self):
        ok = self.run_cli("--self", "la::LogicalComponent", "--", "aql:self.name")
        self.assertEqual(ok.returncode, 0, ok.stderr)
        bad = self.run_cli("--json", "--self", "la::LogicalComponent", "--", "aql:self.nam")
        self.assertEqual(bad.returncode, 1)
        r = json.loads(bad.stdout.splitlines()[0])
        self.assertEqual(r["diagnostics"][0]["message"], "Feature nam not found in EClass LogicalComponent")


if __name__ == "__main__":
    unittest.main()
