---
name: capella-aql
description: Write, explain and fix AQL (Acceleo Query Language) queries for Eclipse Capella 7.0 and 7.1 models, as used in the Sirius Interpreter view, diagram title blocks, diagram definitions (filters, styles, labels), the semantic browser (capella queries) and M2Doc document templates. Use whenever the user asks for an AQL expression (aql prefix) or an M2Doc {m:...} expression, wants to query, count, filter or list Capella model elements (components, functions, exchanges, capabilities, chains, ports, requirements…), or has an AQL query that fails in Capella.
---

# Capella AQL

AQL is the query language Capella uses everywhere a model expression is
needed. Queries fail mostly because of **wrong metamodel names** (invented
types or features), **wrong context** (what `self` is) and **AQL traps**
(`.` vs `->`, enumerations, `not` precedence). This skill grounds every query
in the real Capella 7.0 / 7.1 metamodel (identical in both) and AQL 7.0.0, the
version both releases ship.

> Status: phase 4 (metamodel, syntax, contexts, offline runner, 55 tested recipes, static checker).

## Workflow

1. **Pin down the context** (`references/contexts.md`). Where will the query run, and what is
   `self` there?
   - Interpreter view, element selected in the Project Explorer: `self` = the model element (`aql:` prefix).
   - Interpreter view, element selected **in a diagram**: `self` = the diagram element; use `self.target`
     (a component box in an architecture diagram targets a `cs::Part`: the component is `self.target.type`).
   - Diagram title block: `self` = the diagram descriptor; `self.target` = the diagram's element.
   - Diagram definitions (`.odesign`): `self` = the model element, plus variables (`view`, `container`, `diagram`, …).
   - M2Doc template: `{m:expression}`, no `aql:` prefix, only the template's declared variables.
   - Semantic browser: Java, not AQL; `capella:<query>` expressions only.

   If unknown, assume the Interpreter with a model element selected, and say so.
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
3. **Start from a recipe** when one is close (`references/capella-recipes.md`: 55 queries for
   common questions, tested on the IFE sample, grouped by layer). Adapt it rather than writing from scratch.
   **Write the query** following `references/aql-syntax.md` (checklist in §14):
   `package::Class` types, `->` for collection services, named lambda variables,
   single quotes, `and`/`or`/`not (…)`, enumeration literals, `if … then … else … endif`.
4. **Check the traps** in `references/capella-metamodel.md` §3–4, notably:
   - actors are components with `actor = true`; there is no Actor class;
   - `FunctionalExchange.source` / `.target` are usually ports (function = `source.eContainer()`),
     but activities themselves in Operational Analysis;
   - `owned…` means stored in, not connected to;
   - never use `allInstances()` (empty in the Capella Interpreter): use `eAllContents(type)` from a root;
   - a misspelled type or feature returns an **empty result without error** in the Interpreter.
5. **Check the query statically**, always (Python only, no Java, no model): it parses the query and
   follows AQL's own validator on the real metamodel, then adds the Capella traps AQL accepts silently.
   ```bash
   python3 scripts/aql_check.py --context interpreter --self la::LogicalComponent "aql:self.allocatedFunctions.name"
   python3 scripts/aql_check.py --context m2doc --self capellamodeller::SystemEngineering "{m:self.ownedArchitectures.name}"
   ```
   `--context` is `interpreter` (default), `title-block`, `diagram`, `m2doc` or `aql` (standard
   services only). `--self` is the type of `self`, `--var NAME=TYPE` declares another variable,
   `-f FILE` checks one expression per line. Fix every ERROR and every "not found", read the hints
   (they name the right feature, type or service), and weigh each WARNING / `[trap]`. Exit code 1 when
   something must be fixed. It agrees with AQL's validator on every tested query, but it does not
   evaluate: a query that passes can still return a wrong or empty result.
6. **Run the query** when Java 11+ is available and you have a `.capella` file (the user's, or
   Capella's IFE sample): `python3 scripts/aql_runner.py run --model FILE.capella --pretty "EXPR"`.
   It parses, validates and evaluates with AQL 7.0.0 on the real metamodel, with `self` = the
   model root (`--self-id ID` for another element). Fix every syntax error, validation ERROR and
   any message containing "not found" (a misspelled feature on a collection is only an INFO
   "Empty collection: Feature … not found"), with two exceptions:
   - "Couldn't find the '…' service" for a Capella Java service (`contexts.md` §5), which only
     exists inside Capella;
   - "Feature f not found in EClass T" where `T` is an abstract declared type and the result is
     right: valid at run time, and the Interpreter view shows no warning. Still, give the
     narrowed form (`->filter(SubType)`) as *the* answer, not as a variant: it runs the same in
     the Interpreter and also passes the VSM and M2Doc validators (`aql-syntax.md` §7), so the
     user can reuse it anywhere.

   Then check that the result is plausible. The first run downloads and
   compiles the runner (about 15 MB, 20 s); see `tools/aql-runner/README.md`.
7. **Answer** with the query in a code block (with the `aql:` prefix where the context needs it),
   where to paste it, a one-line explanation of each navigation step, any assumption you made,
   and how you checked it (static check; run on which model, with which result).

## References

| File | Read when |
|---|---|
| `references/capella-metamodel.md` | always, before the first query: prefixes, model structure, key features, traps |
| `references/aql-syntax.md` | always, before writing a query: operators, `.` vs `->`, lambdas, null, collections, strings, navigation, checklist |
| `references/contexts.md` | to know `self` and the variables: Interpreter, diagram, title blocks, VSM, semantic browser, M2Doc |
| `references/aql-services-reference.md` | exact signature of a standard AQL service (generated from AQL 7.0.0; search it) |
| `references/semantic-browser-queries.md` | `capella:` queries by element type (generated; search it) |
| `references/m2doc-services.md` | M2Doc-only services: diagrams as images, Capella helpers (generated; search it) |
| `references/metamodel/index.md` | to browse all classes by package (large: search it, don't read it whole) |
| `references/metamodel/<package>.md` | details of one package (large: search for `` ## `pkg::Class` ``) |
| `references/capella-recipes.md` | before writing a query: tested queries for common questions (search the titles) |

## Scripts

Python 3.9+, standard library only. `aql_runner.py` also needs Java 11+, `git` and network
access on its first run.

| Script | Purpose |
|---|---|
| `scripts/lookup.py` | query the metamodel index (`data/metamodel.json`) |
| `scripts/aql_check.py` | static check of a query (syntax, types, features, services, traps), no Java |
| `scripts/aql_runner.py` | parse, validate and evaluate AQL on a `.capella` file (offline, AQL 7.0.0) |
| `scripts/check_docs.py` | verify that names quoted in the references exist |
| `scripts/check_examples.py` | run the `aql` examples of the references through the runner (maintainers) |
| `scripts/check_recipes.py` | run every recipe and compare with its expected IFE result (maintainers) |
| `scripts/check_aql_check.py` | compare `aql_check.py` with AQL's validator on examples, recipes and mutations (maintainers) |
| `scripts/check_derivation_overrides.py` | check the index's AQL equivalents of derived features against Capella's helpers (maintainers) |
| `scripts/build_metamodel_index.py` | rebuild the index from a Capella source checkout (maintainers) |
| `scripts/generate_metamodel_docs.py` | regenerate `references/metamodel/` (maintainers) |
| `scripts/check_model_against_index.py` | check the index against a `.capella` file (maintainers) |
| `scripts/build_services_index.py` | regenerate the AQL services reference from the Acceleo sources (maintainers) |
| `scripts/build_semantic_queries_index.py` | regenerate the `capella:` query list from the Capella sources (maintainers) |
| `scripts/build_m2doc_services_index.py` | regenerate the M2Doc services reference (maintainers) |
| `scripts/build_capella_services_index.py` | regenerate `data/capella-services.json`, Capella's Java services (maintainers) |
| `scripts/build_ecore_index.py` | regenerate `data/ecore.json`, the Ecore classes (maintainers) |
