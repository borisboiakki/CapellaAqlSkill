# Phase 4 checks to run in Capella 7.0 / 7.1 with M2Doc

<!-- check_docs: ignore .nam -->

`scripts/aql_check.py` checks a query without Java. For standard AQL it was compared with AQL's
own validator (the offline runner) on 856 queries, with the same verdict and messages everywhere
(`scripts/check_aql_check.py`). The part the runner cannot confirm is M2Doc: the M2Doc services
and their receiver types come from M2Doc's reference documentation. These checks compare the
checker's M2Doc verdicts (`--context m2doc`) with the M2Doc validator in Capella.

Setup as in phase 2 (P2-26): the sample project *IFE With M2Doc*, its `.genconf`
(*Template SA Complete.genconf*) selected, the *M2Doc Interpreter* view open. Paste each
expression without `{m:` `}`. The *Expected* column is what `aql_check.py --context m2doc --self
capellamodeller::SystemEngineering` says, and the value the offline runner computes on the IFE
model.

Write ✅, or ❌ with the value or message you got, in the **Result** column. For *observe* rows,
write what you see.

In the markdown source, a `|` inside a query is written `\|`: if you copy from the raw file,
remove the backslash.

| # | Expression | Expected | Result |
|---|---|---|---|
| P4-1 | `self.eAllContents(la::LogicalComponent)->first().asImage()` | an error: `Couldn't find the 'asImage(EClassifier=LogicalComponent)' service` (`asImage` applies to a diagram or a file name, not a model element) | ✅ |
| P4-2 | `self.representationByDescriptionName('Logical Architecture Blank')->first().asImage()` | no error: an image of the first LAB diagram | ✅ no error; shows `null` (the Interpreter cannot display images) |
| P4-3 | `self.eAllContents(cs::Part)->first().type.allocatedFunctions.name` | an error: `Feature allocatedFunctions not found in EClass Type` (the value may still show: the 6 functions of P4-4) | ✅ |
| P4-4 | `self.eAllContents(cs::Part)->first().type->filter(cs::Component).allocatedFunctions.name` | no error: Broadcast Audio, Adapt Entertainment Service, Broadcast Movies, Broadcast Live Moving-Map Channel, Provide Aircraft Localization, Provide Connectivity | ✅ |
| P4-5 | `self.eAllContents(la::LogicalComponent).nam` | *observe*: an info or warning `Empty collection: Feature nam not found in EClass LogicalComponent`, empty result | ✅ |
| P4-6 | `self.eAllContents(la::LogicalComponent)->select(c \| c.actor)->first().nam` | an error: `Feature nam not found in EClass LogicalComponent` | ✅ |
| P4-7 | `self.eAllContents(pa::PhysicalComponent)->select(c \| c.nature = 'NODE')->size()` | no error, `0`: AQL accepts the comparison of an enumeration with a string; only `aql_check.py` warns (always false) | ✅ |

**Results (Capella 7.1.1 with M2Doc, 2026-12-14): all 7 checks passed.** P4-2 gave no validation
error and showed `null`: the M2Doc Interpreter cannot display an image (`MImage`). The point of the
check is the absence of an error; the diagrams themselves were confirmed by P3-23 (recipe R55).

Please also note the Capella and M2Doc versions (*Help → About*).
