---
name: capella-aql
description: Write, explain and fix AQL (Acceleo Query Language) queries for Eclipse Capella 7.0 and 7.1 models, as used in the Sirius Interpreter view, diagram filters and styles, semantic browser queries and M2Doc document templates. Use whenever the user asks for an AQL / aql: expression, wants to query, count, filter or list Capella model elements (components, functions, exchanges, capabilities, chains, ports, requirements…), or has an AQL query that fails in Capella.
---

# Capella AQL

AQL is the query language Capella uses everywhere a model expression is
needed. Queries fail mostly because of **wrong metamodel names** (invented
types or features) and **wrong context** (what `self` is). This skill
grounds every query in the real Capella 7.0 / 7.1 metamodel (identical in both).

> Status: phase 1 (metamodel grounding). Syntax, services, contexts, recipes
> and the query validator come in later phases (marked *planned* below).

## Workflow

1. **Pin down the context.** Where will the query run (Interpreter view,
   diagram filter or style, semantic browser, M2Doc template)? What is `self`
   (a model element selected in the explorer, a diagram element, a template
   variable)? If unknown, assume the Interpreter view with a model element
   selected, and say so. **Selection in a diagram:** `self` is the graphical
   element (`diagram::DNodeContainer`, …); use `self.target` for the model element.
2. **Resolve every type and feature with the lookup tool. Never guess.**
   Paths are relative to this skill's directory; the scripts work from any
   working directory (`python3 <skill-dir>/scripts/lookup.py …`):
   ```bash
   python3 scripts/lookup.py class LogicalComponent      # every feature, own and inherited
   python3 scripts/lookup.py search 'Exchange'           # find classes / features by regex
   python3 scripts/lookup.py feature allocatedFunctions  # who declares a feature
   python3 scripts/lookup.py path la::LogicalComponent fa::FunctionalExchange   # how to navigate
   python3 scripts/lookup.py enum PhysicalComponentNature
   ```
   Add `--json` for structured output. Prefer **derived features** (flagged
   `derived` with their formula) over walking the intermediate link objects.
   `path` only checks types: `[exact]` and `[maybe]` routes can both be wrong
   in meaning, so read the description of each step before using one.
3. **Write the query** using `package::Class` type names
   (see `references/capella-metamodel.md` §1).
4. **Check the traps** in `references/capella-metamodel.md` §3–4, notably:
   - actors are components with `actor = true`; there is no Actor class;
   - `FunctionalExchange.source` / `.target` are usually ports (function = `source.eContainer()`),
     but activities themselves in Operational Analysis;
   - `owned…` means stored in, not connected to;
   - never use `allInstances()` (returns 0 in the Capella Interpreter): use `eAllContents(type)` from a root;
   - a misspelled type returns an **empty result without error**, so check names before trusting an empty result.
5. **Answer** with the query in a code block, the context to paste it in, a
   one-line explanation of each navigation step, and any assumption you made.

## References

| File | Read when |
|---|---|
| `references/capella-metamodel.md` | always, before the first query: prefixes, model structure, key features, traps |
| `references/metamodel/index.md` | to browse all classes by package (large: search it, don't read it whole) |
| `references/metamodel/<package>.md` | details of one package (large: search for `` ## `pkg::Class` ``) |
| `references/aql-syntax.md` | *planned*: operators, lambdas, `let`, `if`, null handling |
| `references/aql-services.md` | *planned*: string, collection, EObject services |
| `references/contexts.md` | *planned*: Interpreter vs diagram vs semantic browser vs M2Doc |
| `references/capella-recipes.md` | *planned*: tested queries for common questions |

## Scripts (Python 3.9+, standard library only)

| Script | Purpose |
|---|---|
| `scripts/lookup.py` | query the metamodel index (`data/metamodel.json`) |
| `scripts/check_docs.py` | verify that names quoted in the references exist |
| `scripts/build_metamodel_index.py` | rebuild the index from a Capella source checkout (maintainers) |
| `scripts/generate_metamodel_docs.py` | regenerate `references/metamodel/` (maintainers) |
| `scripts/check_model_against_index.py` | check the index against a `.capella` file (maintainers) |
| `scripts/validate_aql.py` | *planned*: static check of a query against the metamodel |
