# Phase 2 checks to run in Capella 7.0 / 7.1 on the IFE sample

These checks confirm what `aql-syntax.md` and `contexts.md` say about Capella itself: the
selection context, diagrams, title blocks, `capella:` queries, Capella Java services and how errors
are shown. The expected values come from the offline runner (`scripts/aql_runner.py`, AQL 7.0.0)
on the IFE model shipped with Capella (`samples/In-Flight Entertainment System`), the same model
as in phase 1. Values that only Capella can give are marked *observe*.

Write ✅, or ❌ with the value or error message you got, in the **Result** column. For
*observe* rows, write what you see (copy the result or the error text).

In the markdown source, a `|` inside a query is written `\|`: if you copy from the raw file,
remove the backslash (`select(c | c.actor)`).

P2-12 misspells `name` as `nam` on purpose: it shows how an unknown feature is reported.

<!-- check_docs: ignore .nam oWorld -->

**Results (Capella 7.1.1, 2026-12-11): all 29 checks passed.** P2-9 found a runner bug (6
realization features computed from the stored definitions instead of Capella's helpers), fixed
before the results were recorded.

## A. Interpreter, model root selected

Same setup as phase 1: in the Project Explorer select the top element **In-Flight Entertainment
System**, open the Interpreter (*Window → Show View → Other… → Interpreter*) and paste the query,
`aql:` prefix included.

| # | What it checks | Query | Expected | Result |
|---|---|---|---|---|
| P2-1 | `not` binds tighter than `=` | `aql:not 1 = 2` then `aql:not (1 = 2)` | first: an error ("Couldn't find the 'not(java.lang.Integer)' service") or a wrong value; second: `true`. *Observe* how the error is shown | ✅ first: `false` with "1 warning detected" in the header; second: `true`, no warning |
| P2-2 | Integers and reals don't mix | `aql:5 / 2.0` then `aql:5.0 / 2.0` | first: error ("Couldn't find the 'divOp(…)' service") or empty; second: `2.5` | ✅ first: empty result (type null) with "1 warning detected"; second: `2.5`, no warning |
| P2-3 | Syntax errors | `aql:"abc"` then `aql:true && true` | errors ("token recognition error"). *Observe*: is a result still shown? | ✅ no result. `"abc"`: 3 errors (2 × token recognition error at '"', "Couldn't find the 'abc' variable"); `&&`: 2 × token recognition error at '&'. Messages appear when hovering the count in the header |
| P2-4 | Enumeration compared with a string | `aql:self.eAllContents(pa::PhysicalComponent)->select(c \| c.nature = 'NODE')->size()` | `0` without error (the silent trap) |✅ |
| P2-5 | Enumeration as text | `aql:self.eAllContents(pa::PhysicalComponent)->select(c \| c.nature.toString() = 'NODE')->size()` | `25` |✅ |
| P2-6 | Strings are 1-based | `aql:'HelloWorld'.substring(5)` | `oWorld` |✅ |
| P2-7 | `sep` display | `aql:self.eAllContents(la::LogicalComponent)->select(c \| c.actor).name->sep(', ')` | the 4 actor names with `, ` between them. *Observe*: one line of text, or a list of 7 items? | ✅ list of 7 items (names and `, `). Use `->sep(', ')->toString()` for one line |
| P2-8 | `closure` | `aql:self.eAllContents(la::LogicalFunction)->select(f \| f.name = 'Root Logical Function')->first()->closure(f \| f.ownedFunctions)->size()` | `64` (the root function itself and its 63 sub-functions) | ✅ |
| P2-9 | `eInverse` and the session cross-referencer | `aql:self.eAllContents(la::LogicalComponent)->select(c \| c.name = 'Media Server')->first().eInverse()->collect(e \| e.eClass().name)->asSet()` | the model gives `PhysicalComponent` (realizing component; added after the first run), `LogicalComponent` (the container, Aircraft Front Servers), `CapabilityRealizationInvolvement`, `Part`, `ComponentFunctionalAllocation`, `ComponentRealization`, `LogicalFunction` (through the derived opposite `allocationBlocks`). *Observe*: any diagram classes (`DNodeContainer`, `DRepresentationDescriptor`, …) on top? |✅ model classes as expected plus `PhysicalComponent` (runner fixed); diagram classes too: `DAnnotation`, `DNode`, `DEdge`, `DNodeContainer` |
| P2-10 | `eInverse` through a derived feature | `aql:self.eAllContents(la::LogicalComponent)->select(c \| c.name = 'Media Server')->first().eInverse('type')->size()` then the same with `eInverse('abstractType')` | `0` then `1` |✅ |
| P2-11 | Capella Java service in the Interpreter | `aql:self.eAllContents(la::LogicalComponent)->select(c \| c.isActor()).name` | the 4 actors (Passenger, Cabin Crew, Aircraft, Ground Operator) if Capella services are available; otherwise an error. *Observe* which |✅ the 4 actors: Capella services work in the Interpreter |
| P2-12 | Misspelled feature on a collection | `aql:self.eAllContents(la::LogicalComponent).nam` | empty. *Observe*: is an error shown? |✅ empty, 23 warnings (one per component): "Feature nam not found in EClass LogicalComponent" |
| P2-13 | Abstract declared type | `aql:self.eAllContents(cs::Part)->select(p \| p.name = 'Seat TV Core Interactions Manager').type.allocatedFunctions.name` | Retrieve VOD Movie Data, Start/Resume Service, Process VOD Movie Controls, Handle VOD Service Activation and Interruption. *Observe*: is an error shown? (it is valid at run time, but the validator reports "Feature allocatedFunctions not found in EClass Type") |✅ the 4 functions shown, no warning or error: the Interpreter does not report validation errors |
| P2-28 | `->sum()` is a Long | `aql:Sequence{1,2}->sum() = 3` then `aql:Sequence{1,2}->sum() = 3.toLong()` | `false` (silent trap), then `true` |✅ |
| P2-29 | `sep` as one string | `aql:self.eAllContents(la::LogicalComponent)->select(c \| c.actor).name->sep(', ')->toString()` | one line: `Passenger, Cabin Crew, Aircraft, Ground Operator` |✅ one line |

## B. Interpreter, deeper element selected

In the Project Explorer select the logical component **Media Server**
(*Logical Architecture → Structure → IFE System → Aircraft Front Servers → Media Server*).

| # | What it checks | Query | Expected | Result |
|---|---|---|---|---|
| P2-14 | Climbing to the root from any element | `aql:self.eContainerOrSelf(capellamodeller::SystemEngineering).eAllContents(la::LogicalComponent)->size()` | `23` |✅ |
| P2-15 | `eContainer(type)` | `aql:self.eContainer(cs::BlockArchitecture).name` | `Logical Architecture` |✅ |
| P2-16 | Semantic browser query through `capella:` | `capella:allocatedLogicalFunctions` (no `aql:`) | Load Digital Media, Store Digital Media |✅ |
| P2-17 | Specialised interpreters | `feature:name` | `Media Server` |✅ |

## C. Interpreter, selection in a diagram

Open **[LAB] IFE System - All Components, CEs** (as in phase 1 check 10).

| # | Select | Query | Expected | Result |
|---|---|---|---|---|
| P2-18 | the box **Seat TV Core Interactions Manager** | `aql:self.target.eClass().name` | `Part` (boxes in a LAB represent parts) |✅ |
| P2-19 | same | `aql:self.target.type.name` then `aql:self.target.type.allocatedFunctions.name` | `Seat TV Core Interactions Manager`, then the 4 functions of P2-13 |✅ |
| P2-20 | same | `aql:self.target.getComponentType().name` | `Seat TV Core Interactions Manager` (Capella service; an error would mean services are unavailable, compare with P2-11) |✅ |
| P2-21 | the diagram background (click an empty area) | `aql:self.eClass().name`, then `aql:self.target.name`, then `aql:self.description.name` | `DSemanticDiagram`, `IFE System`, `Logical Architecture Blank` |✅ |
| P2-22 | the edge **Audio-Video Streams** (from Aircraft Interface) | `aql:self.eClass().name`, then `aql:self.target.eClass().name`, then `aql:self.sourceNode.target.eContainer().name` | `DEdge`, `ComponentExchange`, `Aircraft Interface` |✅ |

## D. Diagram title block (optional, modifies the diagram)

In the same diagram, use the palette's *Title Block* tool and click an empty area to add a diagram
title block. Select a content cell and set its *Content* (Properties view) to each expression below.
Afterwards, undo (Ctrl+Z) or close the diagram without saving.

| # | Content | Expected | Result |
|---|---|---|---|
| P2-23 | `aql:self.eClass().name` | `DRepresentationDescriptor` |✅ |
| P2-24 | `aql:self.target.name` | `IFE System` |✅ |
| P2-25 | `aql:self.getLastModificationDate()` | a date (Capella service) |✅ |

## E. M2Doc (only if M2Doc is installed)

If the M2Doc add-on is installed, open the *M2Doc Interpreter* view, select a `.genconf` whose
template declares `self` as `capellamodeller::SystemEngineering`, and run (no `aql:` prefix):

| # | Expression | Expected | Result |
|---|---|---|---|
| P2-26 | `self.eAllContents(la::LogicalComponent)->size()` | `23` |✅ (sample project IFE With M2Doc, Template SA Complete.genconf) |
| P2-27 | `self.eAllContents(la::LogicalComponent)->select(c \| c.isActor())->size()` | an error: Capella's Java services don't exist in M2Doc |✅ ERROR: Couldn't find the 'isActor(EClassifier=LogicalComponent)' service |

Please also note the Capella version and, for E, the M2Doc version (*Help → About*).
