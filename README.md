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

The folder name must stay `capella-aql` (it matches the `name` in `SKILL.md`).
The lookup and doc scripts need Python 3.9+ and nothing else. The optional offline AQL runner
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
    aql_runner.py                  offline AQL runner (parse, validate, evaluate on a .capella file)
    mm.py                          shared index loader
    check_docs.py                  checks names quoted in the references
    check_examples.py              runs the aql examples of the references through the runner
    check_recipes.py               runs the recipes and compares with their expected IFE results
    check_derivation_overrides.py  checks the AQL equivalents of derived features against Capella
    build_metamodel_index.py       Ecore -> data/metamodel.json
    generate_metamodel_docs.py     metamodel.json -> references/metamodel/
    check_model_against_index.py   validates the index against a .capella model
    build_services_index.py        Acceleo sources -> data/aql-services.json + reference
    build_semantic_queries_index.py  Capella sources -> data/semantic-browser-queries.json + reference
    build_m2doc_services_index.py  M2Doc docs -> data/m2doc-services.json + reference
  tools/aql-runner/                Java sources of the offline runner (see its README)
  data/                            generated indexes (metamodel, services, queries)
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
python3 capella-aql/scripts/check_docs.py
python3 capella-aql/scripts/check_examples.py --model "/path/to/capella/samples/In-Flight Entertainment System/In-Flight Entertainment System.capella"
python3 capella-aql/scripts/check_recipes.py --model "/path/to/capella/samples/In-Flight Entertainment System/In-Flight Entertainment System.capella"
python3 capella-aql/scripts/check_derivation_overrides.py "/path/to/capella/samples/In-Flight Entertainment System/In-Flight Entertainment System.capella"
```

The semantic browser queries are identical in Capella 7.0.1 and 7.1.1.

## Offline runner

`scripts/aql_runner.py` runs AQL 7.0.0 (the version in Capella 7.0/7.1) on a `.capella` file
without Capella, so the agent can check its queries. It needs Java 11+ and downloads its
dependencies on first use. Details, coverage and differences from Capella:
[`capella-aql/tools/aql-runner/README.md`](capella-aql/tools/aql-runner/README.md).

## Roadmap

1. ✅ **Metamodel extraction**: index, lookup tool, generated reference, overview
2. ✅ **AQL syntax, services and contexts** (Interpreter, title blocks, diagram definitions,
   semantic browser, M2Doc), offline runner; 29 checks passed in Capella 7.1.1 with M2Doc
   (`capella-aql/verification/phase2-checks.md`)
3. ✅ **Recipes**: 55 queries for common questions, tested on the IFE sample
   (`capella-aql/references/capella-recipes.md`); 23 checks passed in Capella 7.1.1 with M2Doc (`capella-aql/verification/phase3-checks.md`).
   The runner now computes derived features with Capella's own Java helpers
4. Validation without Java: static check of a query (syntax + metamodel names) in Python
5. Evaluations: prompts with expected queries, with vs without the skill
6. Packaging and release
