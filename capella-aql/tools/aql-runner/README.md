# Offline AQL runner

Runs AQL expressions on a `.capella` model **without Capella**, with the AQL version Capella 7.0/7.1
ships (AQL 7.0.0 from Acceleo 3.7.15) and **Capella's own model code**: the generated metamodel
classes and the Java helpers that compute derived features, compiled from the Capella 7.1.1 sources.
Each expression goes through the same three steps as in Capella:

1. **parse**: syntax errors;
2. **validate** against the metamodel, with `self` typed: unknown types, features or services
   (`Feature nam not found in EClass LogicalComponent`), wrong operand types;
3. **evaluate**: the result, its size and type.

The agent uses it through `scripts/aql_runner.py`. It needs **Java 11+** and `git`; the first
call downloads about 15 MB (sparse clones of Capella v7.1.1, Kitalpha v7.0.1 and Acceleo 3.7.15
from GitHub, and the EMF and ANTLR jars from Maven Central) and compiles everything (about 1,500
Java files), which takes about 20 seconds; the cache then takes about 55 MB. Each later call takes about 1.5 seconds.
The cache is `~/.cache/capella-aql` (override with `CAPELLA_AQL_CACHE`).

```bash
python3 scripts/aql_runner.py setup                      # optional: done by the first run
python3 scripts/aql_runner.py run --model "IFE.capella" --pretty \
    "self.eAllContents(la::LogicalComponent)->select(c | c.actor).name"
python3 scripts/aql_runner.py run --model M.capella --self-id <element id> "self.name"
python3 scripts/aql_runner.py run --model M.capella -f queries.aql     # one expression per line, # comments
python3 scripts/aql_runner.py info --model M.capella                    # loading statistics
```

Without `--pretty` it prints one JSON object per expression: `expression`, `syntaxErrors`,
`validation`, `result`, `size`, `type`, `evaluationDiagnostics`, `error`,
`unsupportedDerivedFeatures`. `self` is the model's `SystemEngineering` element unless
`--self-id` names another element (its `id` attribute in the `.capella` file).

## How it differs from Capella

| Topic | Offline runner | Capella |
|---|---|---|
| Model | one `.capella` file, loaded with Capella's generated model code | the session (model, libraries, `.aird`) |
| Derived features (`allocatedFunctions`, `subLogicalComponents`, …) | computed by Capella's Java helpers (`org.polarsys.capella.core.data.helpers`, `…common.data.helpers`), compiled from source: same values and order as in Capella. Exception: `re::CatalogElement.referencedElements` / `replicatedElements` (REC/RPL) return empty and are listed in `unsupportedDerivedFeatures` | Java helpers |
| Models saved by an older Capella (namespace `…/capella/core/modeller/6.0.0` and earlier) | refused, with a message: open the model in Capella 7 to migrate it first | migrated when opened |
| EOperations (`getLabel()`, `getFullLabel()`, …) | Capella's generated implementation | the same |
| Capella Java services (`isActor()`, `getComponentType()`, …) | **not available**: validation error "Couldn't find the '…' service" | available in Sirius contexts (`references/contexts.md` §5) |
| `allInstances()` | empty, like the Capella Interpreter | empty in the Interpreter |
| `eInverse()` | EMF `ECrossReferenceAdapter` on the `.capella` file: the container plus references that have an opposite (derived ones included) | Capella's cross-referencer, built on the same adapter; it also returns diagram elements (`DNode`, `DNodeContainer`, `DEdge`, `DAnnotation`; checked on IFE) |
| Diagram elements (`self.target`, `view`, …) | not loaded | available |
| `capella:` queries, M2Doc services | not available | in their contexts |
| Problem reporting | validation `ERROR` / `WARNING` / `INFO` and evaluation messages, separately | the Interpreter header shows syntax errors as errors and evaluation problems as warnings ("1 warning detected"), with a result still printed; it does **not** show validation errors: an abstract-declared-type ERROR of the runner (e.g. `part.type.allocatedFunctions`) is silent there. Diagram definitions and M2Doc templates are validated |

So a validation error about a Capella service is expected offline, but any other error is a real
error in Capella too.

### Derived features

Capella computes derived features with Java helpers, registered per metamodel package through an
Eclipse extension point. The runner compiles those helpers with the generated model code and
replaces the Eclipse platform with small stubs (`capella-stubs/`): an adapter manager that returns
the helper of each element's root package, and `EObjectExt.getReferencers` (inverse references)
on an EMF `ECrossReferenceAdapter`, the class Capella's semantic cross-referencer extends.

The metamodel also stores a VIATRA definition for each derived feature (shown by `lookup.py`).
Those definitions are documentation only: Capella does not run them, and several disagree with the
helpers (`references/capella-metamodel.md` §4). An earlier version of this runner interpreted them
and was wrong on 11 features of the IFE sample (for example `subLogicalComponents` and
`ctx::SystemComponent.involvingCapabilities` were empty).

Self-tests on the IFE sample:
- every derived reference of every element (52,590 values) equals the value Capella's helpers give
  in an independent loader;
- `--check-opposites` (Java runner option): every pair of opposite derived features gives symmetric
  values: 90 pairs, 6,055 values, 0 mismatches.

## Layout

```
tools/aql-runner/
  src/capella/aql/AqlRunner.java     command line, evaluation, JSON output
  src/capella/aql/CapellaModel.java  loads the model with Capella's code; helper lookup
  capella-stubs/                     replacements for the Eclipse platform classes the model code uses
```

`scripts/aql_runner.py` lists the Capella and Kitalpha source folders it compiles
(`CAPELLA_CODE`, `CAPELLA_FILES`, `KITALPHA_CODE`) and the files it leaves out (`CAPELLA_EXCLUDE`).

Running the Java class directly (after a setup):

```bash
cp=~/.cache/capella-aql
java -cp "$cp/runner-classes:$cp/aql-classes:$cp/capella-classes:$cp/lib/*" capella.aql.AqlRunner \
     --capella-classes $cp/capella-classes --model M.capella [--self-id ID] [--stats] \
     [--check-opposites] [--dump-derived FILE.tsv] EXPR... | -f FILE
```
