# Phase 1 checks to run in Capella 7.0 / 7.1 on the IFE sample

> **Run on 2026-12-11 in Capella 7.1.1** (Result column filled in). Summary:
> all assumptions confirmed except `allInstances()`, which returns 0 and must
> not be used; a wrong (nested) type prefix returns an empty result silently.

These checks confirm the assumptions behind the metamodel reference. The
expected results were computed from the IFE model shipped with Capella 7.0.1
and 7.1.1 (`samples/In-Flight Entertainment System`; the two files differ only
in their version comment). If your copy of IFE has been
edited, the counts may differ slightly; what matters is that the query runs
and returns a plausible result.

## How to run a query

1. Open the IFE project in Capella 7.0 or 7.1.
2. Open the interpreter: *Window → Show View → Other…*, type `Interpreter` in
   the filter box, select **Interpreter** and click *Open*.
3. In the Capella Project Explorer (not in a diagram), select the model's top
   element **In-Flight Entertainment System**, the one that contains
   Operational Analysis, System Analysis, etc. It becomes `self`. (The expected
   counts are the same whether that element is the project or the
   system-engineering root.)
4. Paste the query, including the `aql:` prefix, then press Enter.

For each check, write the result in the **Result** column: ✅ as expected,
or ❌ and the error message or value you got.

| # | What it checks | Query | Expected | Result |
|---|---|---|---|---|
| 1 | Type syntax `pkg::Class` and `eAllContents` | `aql:self.eAllContents(la::LogicalComponent)->size()` | `23` | ✅ 23 |
| 2 | Actors are components with `actor = true` | `aql:self.eAllContents(la::LogicalComponent)->select(c \| c.actor).name` | Aircraft, Cabin Crew, Ground Operator, Passenger (any order) | ✅ |
| 3a | Sub-package prefix (short name) | `aql:self.eAllContents(datavalue::LiteralNumericValue)->size()` | `224` | ✅ 224 |
| 3b | Only if 3a fails: nested prefix | `aql:self.eAllContents(information::datavalue::LiteralNumericValue)->size()` | `224` | empty result, no error: the nested form is not valid and fails **silently** |
| 4 | Derived feature on one element | `aql:self.eAllContents(la::LogicalComponent)->select(c \| c.name = 'Media Server').allocatedLogicalFunctions.name` | Load Digital Media, Store Digital Media (the first name ends with a space in IFE) | ✅ |
| 5 | Derived feature on a collection (implicit collect) | `aql:self.eAllContents(la::LogicalComponent).allocatedFunctions->size()` | `48` | ✅ |
| 6 | Exchange `source` is a port, except in OA | `aql:self.eAllContents(fa::FunctionalExchange)->collect(e \| e.source.eClass().name)->asSet()` | `FunctionOutputPort`, `OperationalActivity` | ✅ |
| 7 | Enum literal syntax | `aql:self.eAllContents(pa::PhysicalComponent)->select(c \| c.nature = pa::PhysicalComponentNature::NODE)->size()` | `25` | ✅ |
| 8 | `allInstances()` available in the interpreter | `aql:la::LogicalComponent.allInstances()->size()` | `23`, or an error (tell me which) | ❌ `0`: `allInstances()` does not work in the Interpreter |
| 9 | Operation call | `aql:self.eAllContents(la::LogicalFunction)->first().getFullLabel()` | a label string | ✅ `/In-Flight Entertainment System/In-Flight Entertainment System/Logical Architecture/Logical Functions/Root Logical Function` |
| 10 | Context in a diagram | Open the *[LAB] IFE System - All Components, CEs* diagram, select a component box, then run `aql:self` and `aql:self.target.name` | tells us what `self` is when the selection is in a diagram | `aql:self` → `diagram::DNodeContainer` (graphical element, with its style); `aql:self.target.name` → `Seat TV Core Interactions Manager` |

The lambdas in checks 2, 4, 6 and 7 contain a `|`, which the markdown source
writes as `\|` so the table does not break. If you copy from the raw file,
remove the backslash: the query must read `select(c | c.actor)`.

Please also note:
- the exact Capella version (*Help → About Capella*);
- whether any viewpoints are installed (Requirements VP, Property Values VP, …).

The results decide how phase 2 (`contexts.md`, `aql-syntax.md`) describes
type prefixes, `allInstances()` and the diagram context.
