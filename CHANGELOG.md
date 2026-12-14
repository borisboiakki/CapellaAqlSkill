# Changelog

## 1.0.0

First release of the `capella-aql` skill, for Capella 7.0 and 7.1 (AQL 7.0.0, M2Doc 4.0.2).

- Metamodel reference extracted from the Capella sources (22 packages, 398 classes, 1057 features) and a
  `lookup.py` tool.
- AQL syntax, standard and Capella services, and the five contexts (Interpreter, title blocks, diagram
  definitions, semantic browser, M2Doc), with the traps that make queries fail.
- 55 tested recipes for common questions.
- `aql_check.py`: static check of a query in pure Python, in agreement with AQL's own validator on 856 queries.
- `aql_runner.py`: optional offline runner on a `.capella` file (needs a JDK and a Capella install).
- Evaluations, with and without the skill: 97% vs 87% on 10 prompts, 100% vs 54% on 7 harder ones.
- Fixes found while packaging: the `description` of `SKILL.md` was invalid YAML for strict parsers
  (`aql: ` and `capella: ` in the text); the narrowed form `->filter(cs::Component)` is now the main answer
  for diagram queries; `toLong` is typed as Long in the static checker.
