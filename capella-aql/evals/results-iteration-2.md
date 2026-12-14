# Evaluation results, iteration 2

Six new, harder prompts plus a rerun of the diagram prompt from iteration 1, one run per configuration,
graded like iteration 1 (`scripts/grade_evals.py`; new graders: aql_check.py for M2Doc templates, several selves for a VSM precondition).

## Summary

| Metric | With Skill | Without Skill | Delta |
|--------|------------|---------------|-------|
| Pass Rate | 100% ± 0% | 54% ± 29% | +0.46 |
| Time | 26.7s ± 2.9s | 17.0s ± 6.5s | +9.7s |
| Tokens | 69689 ± 3038 | 64482 ± 5036 | +5207 |

## Per case

| Case | With skill | Without skill |
|---|---|---|
| diagram-selected-component-functions | 3/3 | not run |
| diagram-selected-exchange-ends | 3/3 | 1/3 |
| interpreter-one-line-actors | 3/3 | 2/3 |
| m2doc-diagram-images | 4/4 | 1/4 |
| sum-of-exchanges-threshold | 3/3 | 2/3 |
| title-block-element-and-layer | 3/3 | 3/3 |
| vsm-precondition | 3/3 | 1/3 |

## Observations

- Iteration 2 used 6 new, harder cases (diagram edge, VSM precondition, title block, M2Doc diagram images, Long sum comparison, ->sep in the Interpreter) plus one rerun of the diagram case from iteration 1. One run per configuration: a first attempt with 56 runs at once hit the usage limit and produced nothing, so repeats were dropped. With one run, differences of one assertion are not conclusive.
- With the skill: 100% (7 runs). The iteration 1 miss is fixed: the diagram case now answers with self.target.type->filter(cs::Component).allocatedFunctions and passes 3/3.
- Without the skill: 54%. Failures: Long compared with an Integer (empty result, no error); ->sep without ->toString() (a list of items and separators); the diagram-edge case answered as if the exchange itself were selected (self.source / self.target are then the ports), ignoring that in a diagram self is the edge and self.target the exchange; isActor() used in a VSM expression (not a feature: ERROR); and an invented M2Doc service getRepresentations() with no mention of the SiriusSession option. The baselines also said they had not run their query.
- title-block-element-and-layer does not discriminate: both configurations pass (the model knows self.target in title blocks).
- Tooling found by the runs: the static checker flagged a correct query (->sum() > 5.toLong()) because the services index says toLong returns Integer; fixed (still 861/861 identical to AQL's validator).
