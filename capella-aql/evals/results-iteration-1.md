# Evaluation results, iteration 1

Ten prompts (`evals/<case>/`), each run once by a fresh agent with the skill and once without it,
on the In-Flight Entertainment System sample of Capella 7.1.1. `scripts/grade_evals.py` grades a run by
running its query with the offline AQL 7.0.0 runner and comparing the result with `evals/expected.json`;
two assertions about the wording of the answer were checked by hand.

## Summary

| Metric | With Skill | Without Skill | Delta |
|--------|------------|---------------|-------|
| Pass Rate | 97% ± 10% | 87% ± 32% | +0.10 |
| Time | 69.6s ± 9.3s | 33.6s ± 7.2s | +35.9s |
| Tokens | 70967 ± 1680 | 64079 ± 3354 | +6888 |

## Per case

| Case | With skill | Time | Without skill | Time |
|---|---|---|---|---|
| capabilities-without-scenarios | 3/3 | 64 s | 3/3 | 29 s |
| component-exchanges-other-end | 3/3 | 79 s | 2/3 | 48 s |
| component-with-most-functions | 3/3 | 79 s | 3/3 | 26 s |
| count-node-physical-components | 4/4 | 78 s | 4/4 | 32 s |
| diagram-selected-component-functions | 2/3 | 62 s | 0/3 | 32 s |
| fix-node-query | 3/3 | 69 s | 3/3 | 34 s |
| logical-actors-names | 3/3 | 58 s | 3/3 | 25 s |
| m2doc-actor-list | 4/4 | 56 s | 4/4 | 32 s |
| receiving-functions | 3/3 | 71 s | 3/3 | 44 s |
| unallocated-physical-functions | 3/3 | 80 s | 3/3 | 36 s |

## Observations

- 8 of 10 cases do not discriminate: the baseline passes every assertion. The model already knows the common Capella metamodel paths (actor flag, nature enum, allocatedFunctions, ownedScenarios), and the baselines checked their answers by reading the .capella XML with Python.
- The skill's clearest win is diagram-selected-component-functions: the baseline wrote self.allocatedFunctions (self taken as the component), which fails on a diagram element (0/3). The skill run used self.target.type (2/3).
- The skill run's one failure: its main query self.target.type.allocatedFunctions has a validation ERROR on the abstract type Type. SKILL.md step 6 allows this in the Interpreter but says to narrow with ->filter(cs::Component). The agent gave the narrowed form only as a variant. Possible change: make the narrowed form the main answer.
- component-exchanges-other-end baseline: right result, but validation gives WARNINGs (Feature name not found on ModelElement/EAnnotation/InformationsExchanger) because it uses .eContainer() without a type filter.
- Every skill run ran its query with the offline AQL 7.0.0 runner and the static checker, and said so. No baseline could run its query: they report results read from the XML or traced by hand. This difference in evidence is not captured by the assertions.
- Cost: the skill runs take about 2x the time (+36 s) and +11% tokens (+6.9k) per run, spent reading SKILL.md and references and running the checker and runner. Token variance is low in both configurations (±1.7k / ±3.4k).
- Next iteration: add harder cases, where the baseline is likely to fail: VSM expressions (self = semantic element, view variable), M2Doc diagram/image services, capella: semantic-browser queries, title-block variables, Long/Integer arithmetic, eInverse. Also run each case more than once to measure variance.

## Reproduce

```
python3 capella-aql/scripts/grade_evals.py capella-aql-workspace/iteration-1 \
    --model "<IFE sample>.capella" --manual capella-aql-workspace/iteration-1/manual.json
```
The runs themselves are made with skill-creator (one subagent per case and configuration); the
workspace is not committed.
