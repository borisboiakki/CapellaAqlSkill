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
The scripts need Python 3.9+ and nothing else.

## Layout

```
capella-aql/
  SKILL.md                       entry point read by the agent
  references/
    capella-metamodel.md         hand-written overview: prefixes, structure, key features, traps
    metamodel/                   generated: one file per package + class index
  scripts/
    lookup.py                    metamodel lookup CLI used by the agent
    mm.py                        shared index loader
    check_docs.py                checks names quoted in the references
    build_metamodel_index.py     Ecore -> data/metamodel.json
    generate_metamodel_docs.py   metamodel.json -> references/metamodel/
    check_model_against_index.py validates the index against a .capella model
  data/metamodel.json            the index (Capella 7.0.1)
  verification/phase1-checks.md  queries to run in Capella to confirm assumptions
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

## Roadmap

1. ✅ **Metamodel extraction**: index, lookup tool, generated reference, overview
2. AQL syntax and services reference; contexts (Interpreter / diagram / semantic browser / M2Doc)
3. Recipes: 40–60 queries for common questions, tested on the IFE sample
4. `validate_aql.py`: static check of a query (syntax + metamodel names)
5. Evaluations: prompts with expected queries, with vs without the skill
6. Packaging and release
