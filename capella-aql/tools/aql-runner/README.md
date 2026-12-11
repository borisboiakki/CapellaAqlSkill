# Offline AQL runner

Runs AQL expressions on a `.capella` model **without Capella**, with the AQL version Capella 7.0/7.1
ships (AQL 7.0.0 from Acceleo 3.7.15) and the Capella 7.1.1 metamodel. Each expression goes through
the same three steps as in Capella:

1. **parse**: syntax errors;
2. **validate** against the metamodel, with `self` typed: unknown types, features or services
   (`Feature nam not found in EClass LogicalComponent`), wrong operand types;
3. **evaluate**: the result, its size and type.

The agent uses it through `scripts/aql_runner.py`. It needs **Java 11+** and `git`; the first
call downloads about 18 MB (sparse clones of Capella v7.1.1 and Acceleo 3.7.15 from GitHub, and
the EMF and ANTLR jars from Maven Central) and compiles everything, which takes about 10 seconds.
The cache is `~/.cache/capella-aql` (override with `CAPELLA_AQL_CACHE`).

```bash
python3 scripts/aql_runner.py setup                      # optional: done by the first run
python3 scripts/aql_runner.py run --model "IFE.capella" --pretty \
    "self.eAllContents(la::LogicalComponent)->select(c | c.actor).name"
python3 scripts/aql_runner.py run --model M.capella --self-id <element id> "self.name"
python3 scripts/aql_runner.py run --model M.capella -f queries.aql     # one expression per line, # comments
python3 scripts/aql_runner.py info --model M.capella                    # derived-feature coverage
```

Without `--pretty` it prints one JSON object per expression: `expression`, `syntaxErrors`,
`validation`, `result`, `size`, `type`, `evaluationDiagnostics`, `error`,
`unsupportedDerivedFeatures`. `self` is the model's `SystemEngineering` element unless
`--self-id` names another element (its `id` attribute in the `.capella` file).

## How it differs from Capella

| Topic | Offline runner | Capella |
|---|---|---|
| Model | one `.capella` file, loaded with dynamic EMF from the Capella `.ecore` files | the session (model, libraries, `.aird`) |
| Derived features (`allocatedFunctions`, `subFunctions`, …) | computed from the VIATRA definitions stored in the metamodel annotations, with a few Java helpers ported (`src/capella/aql/DerivedFeatures.java`) | computed by Java helpers (`org.polarsys.capella.core.data.helpers`) |
| `getLabel()`, `getFullLabel()`, `hasUnnamedLabel()` | implemented (`Operations.java`) | EOperations |
| Other EOperations | fail with "not available outside Capella" | available |
| Capella Java services (`isActor()`, `getComponentType()`, …) | **not available**: validation error "Couldn't find the '…' service" | available in Sirius contexts (`references/contexts.md` §5) |
| `allInstances()` | empty, like the Capella Interpreter | empty in the Interpreter |
| `eInverse()` | EMF `ECrossReferenceAdapter` on the `.capella` file: the container plus references that have an opposite (derived ones included) | Capella's cross-referencer, built on the same adapter; it also returns diagram elements (`DNode`, `DNodeContainer`, `DEdge`, `DAnnotation`; checked on IFE) |
| Diagram elements (`self.target`, `view`, …) | not loaded | available |
| `capella:` queries, M2Doc services | not available | in their contexts |
| Problem reporting | validation `ERROR` / `WARNING` / `INFO` and evaluation messages, separately | the Interpreter header shows syntax errors as errors and evaluation problems as warnings ("1 warning detected"), with a result still printed; it does **not** show validation errors: an abstract-declared-type ERROR of the runner (e.g. `part.type.allocatedFunctions`) is silent there. Diagram definitions and M2Doc templates are validated |

So a validation error about a Capella service is expected offline, but any other error is a real
error in Capella too.

### Derived features

Of the 415 derived features of the metamodel, 412 are computed. The 3 others return an empty
result, and the runner lists them in `unsupportedDerivedFeatures`:
`capellamodeller::SystemEngineering.containedSharedPkgs`, `oa::OperationalActivity.ownedSwimlanes`,
`datavalue::AbstractExpressionValue.expression`.

Where the VIATRA definition and Capella's Java helper disagree, the runner follows the helper,
because that is what Capella runs:
- `cs::PhysicalLink.sourcePhysicalPort` / `targetPhysicalPort`: the port at each end of `linkEnds`;
- `ctx::SystemComponent.capabilityInvolvements`: the involvements of the component;
- `cs::AbstractPhysicalArtifact.allocatorConfigurationItems`: sources of incoming realization links;
- `fa::ComponentPort.delegatedComponentPorts` / `delegatingComponentPorts`: only ends that are
  ports (an exchange end on a part is not resolved);
- `la::LogicalComponent.realizingPhysicalComponents` / `realizedSystemComponents`,
  `pa::PhysicalComponent.realizedLogicalComponents`, `ctx::SystemComponent.realizedEntities` /
  `realizingLogicalComponents`, `oa::Entity.realizingSystemComponents`: `realizedComponents` /
  `realizingComponents` filtered by type (found by check P2-9: the stored definitions gave an
  empty `realizingPhysicalComponents` on IFE).

Self-test: `--check-opposites` (Java runner option) checks that every pair of opposite derived
features gives symmetric values. On the IFE sample: 88 pairs, 5992 values, 0 mismatches. On
all Capella 7.1.1 test and sample models (330 files): 0 mismatches. 2 files hold no element.

## Layout

```
tools/aql-runner/
  src/capella/aql/AqlRunner.java       command line, model loading, evaluation, JSON output
  src/capella/aql/DerivedFeatures.java derived features: VIATRA pattern interpreter, helpers, model index
  src/capella/aql/Operations.java      getLabel / getFullLabel / hasUnnamedLabel
  emde/eMDE.ecore                      stub of the Kitalpha eMDE metamodel (2 classes Capella extends)
```

Running the Java class directly (after a setup):

```bash
cp=~/.cache/capella-aql
java -cp "$cp/runner-classes:$cp/aql-classes:$cp/lib/*" capella.aql.AqlRunner \
     --ecores $cp/ecores --model M.capella [--self-id ID] [--stats] [--check-opposites] EXPR... | -f FILE
```
