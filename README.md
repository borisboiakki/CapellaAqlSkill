# Capella AQL skill

An [Agent Skill](https://docs.claude.com/en/docs/agents-and-tools/agent-skills/overview)
that helps LLM coding agents (Claude Code, opencode, …) write correct
**AQL (Acceleo Query Language)** queries for **Eclipse Capella 7.0 and 7.1** models:
Sirius Interpreter, diagram filters and styles, semantic browser and M2Doc templates.

The skill grounds the model in the real Capella metamodel, extracted from the
Capella source, so it stops inventing type and feature names.

## Install

Copy or link the `capella-aql/` folder into a skills directory:

| Tool | Project-level | User-level |
|---|---|---|
| Claude Code | `.claude/skills/capella-aql/` | `~/.claude/skills/capella-aql/` |
| opencode | `.opencode/skills/capella-aql/` (also reads `.claude/skills/`) | `~/.config/opencode/skills/capella-aql/` |

You can also download `capella-aql.skill` from the release (a zip of the skill folder) and unzip it
into one of these directories. For Claude.ai or Claude Desktop, upload that file in Settings, Skills.

The folder name must stay `capella-aql` (it matches the `name` in `SKILL.md`).
The lookup, static check and doc scripts need Python 3.9+ and nothing else. The optional offline AQL runner
(`scripts/aql_runner.py`) also needs a JDK 17+ and a local Capella 7.0/7.1 installation, whose jars it uses
(see `capella-aql/tools/aql-runner/README.md`).

## Layout

```
capella-aql/
  SKILL.md                         entry point read by the agent
  references/
    capella-metamodel.md           hand-written: prefixes, structure, key features, traps
    aql-syntax.md                  hand-written: AQL 7.0.0 syntax, services, traps (examples tested)
    contexts.md                    hand-written: Interpreter, title blocks, diagrams, semantic browser, M2Doc
    capella-recipes.md             hand-written: 55 recipes for common questions (tested on IFE)
    aql-services-reference.md      generated: every standard AQL service (AQL 7.0.0)
    semantic-browser-queries.md    generated: capella: queries by element type
    m2doc-services.md              generated: M2Doc 4.0.2 services (Sirius, Capella)
    metamodel/                     generated: one file per package + class index
  scripts/
    lookup.py                      metamodel lookup CLI used by the agent
    aql_check.py                   static check of a query in pure Python (syntax, types, names, traps)
    aqlparse.py                    AQL 7.0.0 lexer and parser used by aql_check.py
    aql_runner.py                  offline AQL runner (parse, validate, evaluate on a .capella file)
    mm.py                          shared index loader
    check_docs.py                  checks names quoted in the references
    check_examples.py              runs the aql examples of the references through the runner
    check_recipes.py               runs the recipes and compares with their expected IFE results
    check_aql_check.py             compares aql_check.py with AQL's validator (needs the runner)
    grade_evals.py                 grades eval runs by running their queries on the IFE sample
    check_derivation_overrides.py  checks the AQL equivalents of derived features against Capella
    build_metamodel_index.py       Ecore -> data/metamodel.json
    generate_metamodel_docs.py     metamodel.json -> references/metamodel/
    check_model_against_index.py   validates the index against a .capella model
    build_services_index.py        Acceleo sources -> data/aql-services.json + reference
    build_semantic_queries_index.py  Capella sources -> data/semantic-browser-queries.json + reference
    build_m2doc_services_index.py  M2Doc docs -> data/m2doc-services.json + reference
    build_capella_services_index.py  Capella sources -> data/capella-services.json (Java services)
    build_ecore_index.py           EMF jar -> data/ecore.json (Ecore classes)
  tools/aql-runner/                Java sources of the offline runner (see its README)
  data/                            generated indexes (metamodel, Ecore, services, queries)
  tests/                           unit tests of the static checker + AQL's recorded verdicts
  evals/                           eval prompts, expected results (expected.json), results per iteration
  verification/                    queries to run in Capella to confirm the documented behaviour
```

## Rebuilding the metamodel data

```bash
git clone --depth 1 --branch v7.0.1 https://github.com/eclipse-capella/capella /path/to/capella
cd capella-aql/scripts
python3 build_metamodel_index.py /path/to/capella
python3 generate_metamodel_docs.py
python3 check_model_against_index.py "/path/to/capella/samples/In-Flight Entertainment System/In-Flight Entertainment System.capella"
python3 check_docs.py
```

Current index: Capella v7.0.1, 22 packages (+ 2 external Kitalpha classes),
398 classes, 1057 features. The Capella 7.1.1 metamodel is identical (same
packages, namespace URIs, classes and features), so the index covers 7.0.x
and 7.1.x. All 313 Capella 7.0/7.1 models in the tests and samples of both
releases pass `check_model_against_index.py`.

## Rebuilding the other generated references

```bash
git clone --depth 1 --branch 3.7.15 https://github.com/eclipse-acceleo/acceleo /path/to/acceleo
python3 capella-aql/scripts/build_services_index.py /path/to/acceleo
python3 capella-aql/scripts/build_semantic_queries_index.py /path/to/capella --version 7.0.1
# M2Doc: the reference docs are on the gh-pages branch of https://github.com/ObeoNetwork/M2Doc
python3 capella-aql/scripts/build_m2doc_services_index.py /path/to/M2Doc-gh-pages/ref-doc/4.0.2
# Capella's Java services (Sirius contexts): the classes named in Capella's .odesign files, plus
# Sirius' StandardServices.java (org.eclipse.sirius v7.4.x)
python3 capella-aql/scripts/build_capella_services_index.py /path/to/capella --sirius-standard-services /path/to/StandardServices.java
# Ecore classes (from the EMF jar the runner downloads, or any org.eclipse.emf.ecore jar)
python3 capella-aql/scripts/build_ecore_index.py /path/to/org.eclipse.emf.ecore-2.x.jar
python3 capella-aql/scripts/check_docs.py
python3 capella-aql/scripts/check_examples.py --model "/path/to/capella/samples/In-Flight Entertainment System/In-Flight Entertainment System.capella"
python3 capella-aql/scripts/check_recipes.py --model "/path/to/capella/samples/In-Flight Entertainment System/In-Flight Entertainment System.capella"
python3 capella-aql/scripts/check_derivation_overrides.py "/path/to/capella/samples/In-Flight Entertainment System/In-Flight Entertainment System.capella"
python3 capella-aql/scripts/check_aql_check.py --model "/path/to/capella/samples/In-Flight Entertainment System/In-Flight Entertainment System.capella" --write-expected
(cd capella-aql && python3 -m unittest discover -s tests)
```

The semantic browser queries are identical in Capella 7.0.1 and 7.1.1.

## Offline runner

`scripts/aql_runner.py` runs AQL 7.0.0 (the version in Capella 7.0/7.1) on a `.capella` file
without Capella, so the agent can check its queries. It needs Java 11+ and downloads its
dependencies on first use. Details, coverage and differences from Capella:
[`capella-aql/tools/aql-runner/README.md`](capella-aql/tools/aql-runner/README.md).

## Static checker

`scripts/aql_check.py` checks a query without Java and without a model: AQL 7.0.0 syntax, then
the types of every sub-expression, following AQL's own validator (`AstValidator`,
`ValidationServices`) on the Capella metamodel, Ecore and the services of the chosen context
(standard AQL, Capella's Java services in Sirius contexts, M2Doc). It reports the same messages as
AQL (`Feature nam not found in EClass LogicalComponent`, `Couldn't find the 'x' variable`, …) with
hints (the closest names, the subtype that declares a feature, the service's arity), plus Capella
traps that AQL accepts silently (an enumeration or a Boolean compared with a string, a Long sum
compared with an Integer, `allInstances()`, `->sep` in the Interpreter).

`check_aql_check.py` compares it with the runner's validation on 856 queries (the reference
examples, the 55 recipes, 94 hand-written mistakes and probes, and mutations of the examples and
recipes: misspelled features, classes, services and literals, `.` / `->` swaps, Integer / Real
mix-ups, swapped classes): the outcome (error, warning or none) is the same for every query, and so
are the messages. The verdicts of the hand-written cases are recorded in `tests/`, so the unit tests
run without Java.

## Roadmap

1. ✅ **Metamodel extraction**: index, lookup tool, generated reference, overview
2. ✅ **AQL syntax, services and contexts** (Interpreter, title blocks, diagram definitions,
   semantic browser, M2Doc), offline runner; 29 checks passed in Capella 7.1.1 with M2Doc
   (`capella-aql/verification/phase2-checks.md`)
3. ✅ **Recipes**: 55 queries for common questions, tested on the IFE sample
   (`capella-aql/references/capella-recipes.md`); 23 checks passed in Capella 7.1.1 with M2Doc (`capella-aql/verification/phase3-checks.md`).
   The runner now computes derived features with Capella's own Java helpers
4. ✅ **Validation without Java**: `scripts/aql_check.py`, a static check of a query (syntax, types,
   metamodel names, services by context, Capella traps) in pure Python, which agrees with AQL's
   validator on 856 tested and mutated queries; 7 M2Doc checks passed in Capella 7.1.1
   (`capella-aql/verification/phase4-checks.md`)
5. ✅ **Evaluations**: 10 prompts with expected results on the IFE sample (`capella-aql/evals/`),
   graded by running each answer's query (`scripts/grade_evals.py`). Iteration 1: 97% with the
   skill, 87% without (`capella-aql/evals/results-iteration-1.md`). Iteration 2, harder cases:
   100% with the skill, 54% without (`capella-aql/evals/results-iteration-2.md`)
6. ✅ **Packaging and release**: `capella-aql.skill` (see [CHANGELOG.md](CHANGELOG.md))

## Coverage and known limits

- Capella 7.0.x and 7.1.x (same metamodel), AQL 7.0.0, M2Doc 4.0.2. Not checked on Capella 6.x or 7.2+:
  the metamodel and AQL version may differ there; rebuild the data with the steps above.
- The semantic browser runs Java queries, not AQL: the skill only lists them.
- Queries that depend on a diagram (title blocks, VSM expressions, diagram definitions) cannot be run
  offline; the static checker and the documented contexts cover them, and a few were confirmed by hand in
  Capella 7.1.1 (`capella-aql/verification/`). M2Doc diagram insertion needs the `SiriusSession` option.
- The offline runner needs a JDK and a local Capella install; without them the agent still has the lookup
  tool and the static checker.
- Evaluation results are from a small set (16 prompts, one run each): they show a clear trend, not a
  precise percentage.

## Tests and checks

```bash
(cd capella-aql && python3 -m unittest discover -s tests)   # no Java needed
python3 capella-aql/scripts/check_docs.py
```
The scripts that need the runner and a model are listed under "Rebuilding the other generated references".

## Build the .skill file

```bash
python -m scripts.package_skill capella-aql dist   # run from the skill-creator folder
```
The package leaves out `evals/` and the Python caches.

Releases are automatic: pushing a tag such as `v1.0.1` runs `.github/workflows/release.yml`, which runs the
unit tests, builds `capella-aql.skill` with `tools/package_skill.py` (needs PyYAML) and attaches it to a
GitHub release, using the matching `## 1.0.1` section of `CHANGELOG.md` as the notes.
