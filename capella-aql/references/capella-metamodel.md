# Capella 7.0 metamodel for AQL: overview

How Capella model elements are organised and named, for writing AQL queries.
Valid for Capella 7.0.x and 7.1.x: the 7.1.1 metamodel is identical to 7.0.1.
Everything here was checked against the Capella 7.0.1 Ecore files and the
In-Flight Entertainment System (IFE) sample model. For any class or feature
not listed here, **run `scripts/lookup.py`; never guess a name.**

## 1. Writing type names

- A type is `package::Class`, e.g. `la::LogicalComponent`, `fa::FunctionalExchange`.
- The package is the short EPackage name (the second column below), **not**
  the long XML prefix you see in a `.capella` file
  (`org.polarsys.capella.core.data.la:LogicalComponent` → `la::LogicalComponent`).
- Enum literals: `package::Enum::LITERAL`, e.g. `pa::PhysicalComponentNature::NODE`.

| Prefix | Content | Typical classes |
|---|---|---|
| `oa` | Operational Analysis | `OperationalAnalysis`, `Entity`, `OperationalActivity`, `OperationalCapability`, `CommunicationMean`, `OperationalProcess`, `Role` |
| `ctx` | System Analysis | `SystemAnalysis`, `SystemComponent`, `SystemFunction`, `Capability`, `Mission` |
| `la` | Logical Architecture | `LogicalArchitecture`, `LogicalComponent`, `LogicalFunction`, `CapabilityRealization` |
| `pa` | Physical Architecture | `PhysicalArchitecture`, `PhysicalComponent`, `PhysicalFunction` |
| `deployment` | PA deployment (sub-package of `pa`) | `PartDeploymentLink` |
| `epbs` | EPBS | `EPBSArchitecture`, `ConfigurationItem` |
| `fa` | Functional analysis, shared by all layers | `AbstractFunction`, `FunctionalExchange`, `ComponentExchange`, `FunctionalChain`, `ComponentPort`, `FunctionInputPort`, `FunctionOutputPort`, `ExchangeCategory`, `ComponentFunctionalAllocation` |
| `cs` | Composite structure, shared by all layers | `Component` *abstract*, `Part`, `Interface`, `PhysicalLink`, `PhysicalPort`, `PhysicalPath`, `BlockArchitecture` *abstract* |
| `information` | Data model | `Class`, `ExchangeItem`, `DataPkg`, `Property`, `Port` *abstract* |
| `communication` | sub-package of `information` | `CommunicationLink` |
| `datatype` | sub-package of `information` | `Enumeration`, `NumericType`, `StringType`, `BooleanType` |
| `datavalue` | sub-package of `information` | `LiteralNumericValue`, `EnumerationLiteral`, … |
| `interaction` | Scenarios and capabilities | `Scenario`, `SequenceMessage`, `InstanceRole`, `AbstractCapability` *abstract* |
| `capellacommon` | States and modes, generic traces | `StateMachine`, `State`, `Mode`, `StateTransition`, `CapabilityRealizationInvolvement` |
| `capellacore` | Base classes, property values, constraints | `CapellaElement` *abstract*, `NamedElement` *abstract*, `Constraint`, `StringPropertyValue`, `PropertyValueGroup`, `EnumerationPropertyLiteral` |
| `capellamodeller` | Model root | `Project`, `SystemEngineering` |
| `modellingcore` | Lowest-level base classes | `ModelElement`, `AbstractNamedElement`, `TraceableElement` |
| `activity`, `behavior` | Low-level behaviour base classes | `ActivityEdge`, `ActivityNode`, `AbstractEvent` |
| `re`, `libraries`, `sharedmodel` | Replicable elements, libraries | rarely queried |

> **Verified in Capella 7.1.1:** sub-packages (`deployment`, `communication`,
> `datatype`, `datavalue`) are written with their own short name:
> `datavalue::LiteralNumericValue` works. The nested form
> `information::datavalue::LiteralNumericValue` returns an **empty result
> without any error**. A wrong type name fails silently in the same way, so
> an unexpected empty result usually means a misspelled type.

## 2. Model structure (containment)

```
capellamodeller::Project
 └ ownedModelRoots → capellamodeller::SystemEngineering
     └ ownedArchitectures →
         oa::OperationalAnalysis   (shortcut on SystemEngineering: containedOperationalAnalysis)
         ctx::SystemAnalysis       (containedSystemAnalysis)
         la::LogicalArchitecture   (containedLogicalArchitectures)
         pa::PhysicalArchitecture  (containedPhysicalArchitectures)
         epbs::EPBSArchitecture    (containedEPBSArchitectures)
```

Inside an architecture (`la` shown; `ctx` and `pa` follow the same pattern):

| From `la::LogicalArchitecture` | Leads to |
|---|---|
| `ownedLogicalComponentPkg` | `la::LogicalComponentPkg` → `ownedLogicalComponents`: the system component (IFE: "IFE System") and the actors; sub-components sit under the system component |
| `containedLogicalFunctionPkg`* (stored in `ownedFunctionPkg`) | `la::LogicalFunctionPkg` → `ownedLogicalFunctions` (the root function) |
| `containedCapabilityRealizationPkg` | capability realizations |
| `ownedDataPkg`, `ownedInterfacePkg` | data model, interfaces |
| `system` | the root component (derived) |

**Practical rule:** do not walk the containment tree by hand. Use
`self.eAllContents(la::LogicalComponent)` from a suitable root (the model root,
an architecture, a package or a component).
**Do not use `allInstances()`**: in the Capella 7.1.1 Interpreter
`la::LogicalComponent.allInstances()->size()` returns `0` on IFE (23 expected).
To start from any element, climb to the root first, e.g.
`self.eContainerOrSelf(capellamodeller::SystemEngineering).eAllContents(la::LogicalComponent)`
(checked offline with AQL 7.0.0; Capella check P2-14 in `verification/phase2-checks.md`).

## 3. Key navigation features (verified in Capella 7.0.1)

Derived features (marked *) are computed by Capella and are usually the
easiest way to navigate. `lookup.py class X` shows their formula.

### Components (`cs::Component` and subclasses `oa::Entity`, `ctx::SystemComponent`, `la::LogicalComponent`, `pa::PhysicalComponent`, `epbs::ConfigurationItem`)
| Feature | Meaning |
|---|---|
| `name`, `description`, `summary` | text attributes (`description` is HTML) |
| `actor` : Boolean | **actors are components with `actor = true`**. There is no separate Actor class in 7.0 |
| `human` : Boolean | human actor |
| `allocatedFunctions`* | functions allocated to the component (all layers) |
| `allocatedLogicalFunctions`*, `allocatedSystemFunctions`* (ctx), `allocatedPhysicalFunctions`* (pa), `allocatedOperationalActivities`* (oa::Entity) | the same, typed for the layer (check with `lookup.py`) |
| `ownedLogicalComponents` / `ownedPhysicalComponents` / `ownedSystemComponents` | direct sub-components (containment) |
| `subLogicalComponents`* | sub-components via parts |
| `containedComponentPorts`*, `containedPhysicalPorts`* | ports |
| `ownedComponentExchanges` | component exchanges owned (not necessarily connected!) |
| `realizedSystemComponents`*, `realizingPhysicalComponents`* (la) | cross-layer traceability |
| `representingParts`* | the `cs::Part`s typed by this component |

`pa::PhysicalComponent` adds `nature` (`pa::PhysicalComponentNature`: `UNSET`, `BEHAVIOR`, `NODE`),
`kind` (`HARDWARE`, `SOFTWARE`, …), `deployedPhysicalComponents`*, `deployingPhysicalComponents`*.

### Functions (`fa::AbstractFunction` and subclasses `oa::OperationalActivity`, `ctx::SystemFunction`, `la::LogicalFunction`, `pa::PhysicalFunction`)
| Feature | Meaning |
|---|---|
| `kind` : `fa::FunctionKind` | `FUNCTION`, `DUPLICATE`, `GATHER`, `SELECT`, `SPLIT`, `ROUTE` |
| `ownedFunctions` | direct sub-functions (containment) |
| `subFunctions`* | sub-functions |
| `allocationBlocks`* | components the function is allocated to (any layer) |
| `allocatingLogicalComponents`* (la), `allocatingSystemComponents`* (ctx), `allocatingPhysicalComponents`* (pa), `allocatorEntities`* (oa) | the same, typed |
| `inputs`, `outputs` | function ports (`fa::FunctionInputPort` / `fa::FunctionOutputPort`) |
| `incoming`*, `outgoing`* | exchanges entering / leaving the function, including via its ports |
| `ownedFunctionalExchanges` | exchanges **stored** under the function (not the ones connected to it) |
| `realizedSystemFunctions`*, `realizingPhysicalFunctions`* (la) | cross-layer traceability |
| `involvingFunctionalChains`*, `involvingCapabilities`* | where the function is used |

### Exchanges
| Feature | Meaning |
|---|---|
| `fa::FunctionalExchange.source` / `.target` | ⚠ usually a **port** (`FunctionOutputPort` / `FunctionInputPort`); the function is then `source.eContainer()`. In OA, exchanges connect `OperationalActivity` elements directly (IFE: 249 port sources, 23 activity sources). Layer-independent form: `if e.source.oclIsKindOf(fa::FunctionPort) then e.source.eContainer() else e.source endif` |
| `fa::FunctionalExchange.sourceFunctionOutputPort`* / `targetFunctionInputPort`* | the ports, typed |
| `fa::FunctionalExchange.exchangedItems` | `information::ExchangeItem`s |
| `fa::FunctionalExchange.allocatingComponentExchanges`* | component exchanges carrying it |
| `fa::FunctionalExchange.categories`* | `fa::ExchangeCategory` |
| `fa::ComponentExchange.source` / `.target` | a port or a part (`modellingcore::InformationsExchanger`) |
| `fa::ComponentExchange.sourcePort`*, `targetPort`*, `sourcePart`*, `targetPart`* | typed ends; the component is `sourcePart.type` or `sourcePort.eContainer()` |
| `fa::ComponentExchange.allocatedFunctionalExchanges`* | functional exchanges it carries |
| `fa::ComponentExchange.kind` | `fa::ComponentExchangeKind` |
| `cs::PhysicalLink.sourcePhysicalPort`*, `targetPhysicalPort`*, `linkEnds` | ends of a physical link |

### Functional chains, capabilities, scenarios
| Feature | Meaning |
|---|---|
| `fa::FunctionalChain.involvedFunctions`*, `involvedFunctionalExchanges`*, `involvedElements`* | content of the chain |
| `interaction::AbstractCapability.involvedAbstractFunctions`*, `involvedFunctionalChains`*, `ownedScenarios` | capability content (all capability types) |
| `ctx::Capability.involvedSystemComponents`* | components involved in a system capability |
| `la::CapabilityRealization.involvedComponents`* | components involved in a capability realization |

### Parts (`cs::Part`)
Components are placed in diagrams through parts. `part.type` (or `part.abstractType`) is the component; `component.representingParts`* goes back.

### Common to every Capella element (`capellacore::CapellaElement`)
| Feature | Meaning |
|---|---|
| `id` | unique id (string) |
| `name` | on named elements |
| `description`, `summary`, `review` | text (description is HTML) |
| `status` | `capellacore::EnumerationPropertyLiteral` (progress status); compare with `status.name` |
| `ownedPropertyValues`, `appliedPropertyValues` | property values (`StringPropertyValue`, `IntegerPropertyValue`, …, each with `name` and `value`) |
| `ownedPropertyValueGroups`, `appliedPropertyValueGroups` | property value groups |
| `incomingTraces`*, `outgoingTraces`* | generic traces (`modellingcore::AbstractTrace`, with `sourceElement` / `targetElement`) |
| `ownedExtensions` | viewpoint data (e.g. Requirements VP). **Not described by this index** |
| `getLabel()`, `getFullLabel()` | operations available on every element; `getFullLabel()` returns the path, e.g. `/In-Flight Entertainment System/In-Flight Entertainment System/Logical Architecture/Logical Functions/Root Logical Function` (verified) |

## 4. Naming patterns worth knowing

- `owned…` = containment (where the element is stored); `contained…`* = derived shortcut through a package.
- `allocated…` / `allocating…`, `realized…` / `realizing…`: the pair always goes in both directions.
  `X.allocatedFunctions` ↔ `F.allocationBlocks`, `LF.realizedSystemFunctions` ↔ `SF.realizingLogicalFunctions`.
- `incoming…` / `outgoing…` on a *trace* (`incomingTraces`) are traceability links, not exchanges.
- Exchanges *connected to* a function are `incoming` / `outgoing` (filter them with
  `->filter(fa::FunctionalExchange)`); `ownedFunctionalExchanges` only tells where exchanges are stored.
  `lookup.py path` lists both kinds of route: it checks types, not meaning.
- A derived feature's formula shown by `lookup.py` is a description, not what Capella runs: Capella
  computes derived features with Java helpers. The metamodel stores a VIATRA definition for each, and
  some disagree with the helpers. Where they do, the index shows an AQL equivalent of the helper instead
  (source "Capella Java helper", checked on every element of the 315 Capella 7 test and sample models). For example,
  `subLogicalComponents` = the types of the component's parts, and a system actor's `involvingCapabilities`
  = the capabilities that involve it. Trust the value the runner gives over a reading of the formula.
- Relations between elements are often model objects of their own (`fa::ComponentFunctionalAllocation`,
  `fa::FunctionRealization`, `capellacommon::TransfoLink`…). Prefer the derived feature that jumps over them.

## 5. What this index does not cover

- **Diagram elements** (Sirius `DDiagram`, `DNode`, `DNodeContainer`, `DEdge`…). **Verified:** when the
  selection is in a diagram, `self` is the graphical element (e.g. `diagram::DNodeContainer`) and the
  model element is `self.target` (`aql:self.target.name` → the component's name). For a component box in an
  architecture diagram, `self.target` is the `cs::Part`; the component is `self.target.type`. See `contexts.md`.
- **Viewpoint extensions** (Requirements VP, Property Values VP, mass/performance VPs…), stored under `ownedExtensions`.
- **Services** beyond the metamodel: standard AQL services (`aql-syntax.md`, `aql-services-reference.md`),
  Capella Java services and `capella:` queries (`contexts.md` §4–5), M2Doc services (`m2doc-services.md`).
