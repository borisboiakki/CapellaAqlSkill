# Capella AQL recipes

Ready-made queries for frequent questions, for Capella 7.0 / 7.1. Every recipe was run with the
offline runner on the **In-Flight Entertainment System (IFE)** sample shipped with Capella, and its
IFE result is given, so you can check a copy in Capella. `scripts/check_recipes.py` runs them all
again (maintainers).

How to use a recipe:
- **Self** says what to select before running it. In the Interpreter view, select that element in
  the Project Explorer and type the query with the `aql:` prefix. In a diagram, use
  `self.target` (`contexts.md` §1); in M2Doc, put the query in `{m:…}` with a template variable
  instead of `self` (`contexts.md` §6).
- **Whole-model recipes** start with `self.eContainerOrSelf(capellamodeller::SystemEngineering)`:
  the model root, reached from any selected element of the model (not the project itself: select
  the root element or anything below it). If `self` is already the root, write
  `self.eAllContents(…)` directly.
- Replace the names in quotes (`'Media Server'`) and the types (`la::` = Logical Architecture,
  `ctx::` = System Analysis, `pa::` = Physical Architecture, `oa::` = Operational Analysis) to
  adapt a recipe; the same feature usually exists in every layer (`lookup.py class …`).
- Recipes return elements; add `.name` (or `->collect(e | e.name)`) to see names, and
  `->size()` to count.

Contents: [General](#general) · [Operational Analysis](#operational-analysis) ·
[System Analysis](#system-analysis) · [Logical Architecture](#logical-architecture) ·
[Physical Architecture](#physical-architecture) · [Functional chains and scenarios](#functional-chains-and-scenarios) ·
[States and modes](#states-and-modes) · [Data and interfaces](#data-and-interfaces) ·
[EPBS](#epbs) · [Diagrams and M2Doc](#diagrams-and-m2doc)

## General

### R1. All elements of a type in the model

**Self:** any element of the model.

```aql
self.eContainerOrSelf(capellamodeller::SystemEngineering).eAllContents(la::LogicalComponent)
```

- `eContainerOrSelf(T)`: climbs to the first container of type `T` (here the model root).
- `eAllContents(T)`: every element of type `T` (subtypes included) contained below, at any depth.
  Never use `T.allInstances()`: it is empty in Capella.

IFE: 23 logical components (the system, its sub-components and the 4 actors).

<!-- test: {"size": 23, "contains": ["IFE System <la::LogicalComponent>", "Passenger <la::LogicalComponent>"]} -->

### R2. Find elements by name

**Self:** any element of the model.

```aql
self.eContainerOrSelf(capellamodeller::SystemEngineering).eAllContents(capellacore::NamedElement)->select(e | e.name = 'Media Server')
```

- `capellacore::NamedElement`: almost every named Capella element; use a precise type
  (`la::LogicalComponent`) when you know it.
- `select(e | …)`: keeps the elements for which the condition is true.

IFE: 4 elements: the logical component, the physical component with the same name, and a part
for each (the part is what an architecture diagram shows).

<!-- test: {"size": 4, "contains": ["Media Server <la::LogicalComponent>", "Media Server <pa::PhysicalComponent>", "Media Server <cs::Part>"]} -->

### R3. Elements whose name contains a text (case-insensitive)

**Self:** any element of the model.

```aql
self.eContainerOrSelf(capellamodeller::SystemEngineering).eAllContents(la::LogicalFunction)->select(f | f.name.toLower().contains('video'))
```

- `toLower()` on both sides makes the test case-insensitive; `contains` is a plain substring
  test (`startsWith`, `endsWith` and `matches` with a regular expression also exist).
- An element without a name gives `null.toLower()` = `null` and is not kept.

<!-- test: {"size": 16, "contains": ["Command Airline-Imposed Video Broadcast <la::LogicalFunction>", "Provide Exterior-View Videos <la::LogicalFunction>"]} -->

### R4. Type, layer and full path of the selected element

**Self:** any model element (here the logical component `Media Server`).

```aql
self.eClass().name + ' in ' + self.eContainerOrSelf(cs::BlockArchitecture).name + ': ' + self.getFullLabel()
```

- `eClass().name`: the metaclass name (`LogicalComponent`).
- `eContainerOrSelf(cs::BlockArchitecture)`: the layer (Operational Analysis, System Analysis,
  Logical Architecture, Physical Architecture or EPBS Architecture).
- `getFullLabel()`: the path from the project.

<!-- test: {"self": "self.eAllContents(la::LogicalComponent)->select(c | c.name = 'Media Server')", "result": "LogicalComponent in Logical Architecture: /In-Flight Entertainment System/In-Flight Entertainment System/Logical Architecture/Structure/IFE System/Aircraft Front Servers/Media Server"} -->

### R5. Number of components and functions per layer

**Self:** any element of the model.

```aql
self.eContainerOrSelf(capellamodeller::SystemEngineering).ownedArchitectures->collect(a | a.name + ': ' + a.eAllContents(cs::Component)->size().toString() + ' components, ' + a.eAllContents(fa::AbstractFunction)->size().toString() + ' functions')
```

- `ownedArchitectures`: the layers of the model.
- `cs::Component` and `fa::AbstractFunction` are the abstract supertypes of the components and
  functions of every layer (entities and activities in Operational Analysis).
- `toString()` is needed to concatenate a number to a string.

<!-- test: {"size": 5, "contains": ["Operational Analysis: 8 components, 24 functions", "System Analysis: 5 components, 44 functions"]} -->

### R6. Elements without a description

**Self:** any element of the model.

```aql
self.eContainerOrSelf(capellamodeller::SystemEngineering).eAllContents(la::LogicalComponent)->select(c | c.description = null or c.description.trim() = '')
```

- `description` is HTML text and is `null` when never edited; test both cases.
- A description emptied in the editor can remain as markup (`<p></p>`): add
  `or c.description.matches('(<[^>]*>|\\s|&nbsp;)*')` to catch it.
- `summary` is the one-line summary field.

IFE: all 23 logical components: 9 descriptions are `null`, 14 are empty strings.

<!-- test: {"size": 23, "contains": ["IFE System <la::LogicalComponent>", "Aircraft Front Servers <la::LogicalComponent>"]} -->

### R7. Elements with the same name

**Self:** any element of the model.

```aql
let fs = self.eContainerOrSelf(capellamodeller::SystemEngineering).eAllContents(la::LogicalFunction) in fs->select(f | fs->select(g | g.name = f.name)->size() > 1)->collect(f | f.name)->asOrderedSet()
```

- `let x = … in …`: computes the list once and names it.
- The inner `select` counts the functions with the same name; `asOrderedSet()` removes the
  repeated names.
- Slow on very large models (it compares every pair).

<!-- test: {"size": 0} -->

### R8. Names sorted alphabetically, as one comma-separated text

**Self:** any element of the model.

```aql
self.eContainerOrSelf(capellamodeller::SystemEngineering).eAllContents(ctx::SystemComponent)->select(c | c.actor)->sortedBy(c | c.name)->collect(c | c.name)->sep(', ')->toString()
```

- `sortedBy(c | c.name)`: ascending order of the lambda's value.
- `sep(', ')` inserts the separator between the names; `->toString()` joins the result into one
  string (without it the Interpreter shows a list of names and separators).

<!-- test: {"result": "Aircraft, Cabin Crew, Ground Operator, Passenger"} -->

### R9. Property values of an element

**Self:** a model element.

```aql
let pvs = (self.ownedPropertyValues + self.appliedPropertyValues)->asOrderedSet() in pvs->filter(capellacore::StringPropertyValue)->collect(p | p.name + ' = ' + p.value) + pvs->filter(capellacore::IntegerPropertyValue)->collect(p | p.name + ' = ' + p.value.toString()) + pvs->filter(capellacore::FloatPropertyValue)->collect(p | p.name + ' = ' + p.value.toString()) + pvs->filter(capellacore::BooleanPropertyValue)->collect(p | p.name + ' = ' + p.value.toString()) + pvs->filter(capellacore::EnumerationPropertyValue)->collect(p | p.name + ' = ' + p.value.name)
```

- `ownedPropertyValues`: values created on the element itself; `appliedPropertyValues`: values
  defined elsewhere (in a property value package) and applied to the element. `+` concatenates;
  `asOrderedSet()` removes a value that is both owned and applied.
- Each property value type (`StringPropertyValue`, `IntegerPropertyValue`, `FloatPropertyValue`,
  `BooleanPropertyValue`, `EnumerationPropertyValue`) has its own `value` feature, so `p.value` on
  the abstract `capellacore::AbstractPropertyValue` is reported as unknown by the validators: filter
  each type. An enumeration value is a literal: `.name`.
- Values of applied property value groups (PVMT viewpoint) are in
  `self.appliedPropertyValueGroups.ownedPropertyValues` (group name: `p.eContainer(capellacore::PropertyValueGroup).name`).
- Just the names: `pvs->collect(p | p.name)`.

IFE has no property values: empty result. On the Capella test model `Context_SF01`, system
function `SF111` gives `IPV1113 = 0`, `BPV1111 = false`, `BPV1112 = false` (owned), then
`BPV11 = false`, `BPV111 = false`, `BPV11_1 = false` (applied).

<!-- test: {"self": "self.eAllContents(la::LogicalComponent)->select(c | c.name = 'Media Server')", "size": 0} -->

### R10. Elements that have a given property value

**Self:** any element of the model.

```aql
self.eContainerOrSelf(capellamodeller::SystemEngineering).eAllContents(capellacore::CapellaElement)->select(e | (e.ownedPropertyValues + e.appliedPropertyValues + e.appliedPropertyValueGroups.ownedPropertyValues)->exists(p | p.name = 'Mass'))
```

- Owned, applied, and in applied groups: the three places a property value can come from (R9).
- `exists(p | …)`: true if at least one element satisfies the condition.
- To test the value too, filter the value type first (R9):
  `(e.ownedPropertyValues + e.appliedPropertyValues)->filter(capellacore::FloatPropertyValue)->exists(p | p.name = 'Mass' and p.value > 10.0)`
  (integers and reals do not mix, `aql-syntax.md` §3).

IFE has no property values: empty result.

<!-- test: {"size": 0} -->

### R11. Elements that have a given progress status

**Self:** any element of the model.

```aql
self.eContainerOrSelf(capellamodeller::SystemEngineering).eAllContents(capellacore::CapellaElement)->select(e | e.status <> null and e.status.name = 'TO_BE_REVIEWED')
```

- `status`: the progress status, an `EnumerationPropertyLiteral` (not a Java enumeration):
  compare its `name` to the literal as defined in the project (Capella's default literals are
  `DRAFT`, `TO_BE_REVIEWED`, `TO_BE_DISCUSSED`, `REWORK_NECESSARY`, `UNDER_REWORK`,
  `REVIEWED_OK`).
- The `status <> null` test only avoids comparing `null`; `null.name` would also give `null`.

<!-- test: {"size": 0} -->

## Operational Analysis

### R12. Operational entities and actors

**Self:** any element of the model.

```aql
self.eContainerOrSelf(capellamodeller::SystemEngineering).eAllContents(oa::Entity)->collect(e | e.name + (if e.actor then ' (actor)' else '' endif))
```

- An operational actor is an `oa::Entity` with `actor = true`; there is no separate class.
- `if … then … else … endif` is an expression; parentheses are needed around it in a `+`.

<!-- test: {"size": 8, "contains": ["Ground Operator (actor)", "Crew"]} -->

### R13. Activities allocated to an entity

**Self:** an operational entity or actor (here `Passenger`).

```aql
self.allocatedOperationalActivities
```

- The generic `allocatedFunctions` gives the same list, typed `fa::AbstractFunction`.
- The opposite direction, from an activity: `self.allocatorEntities`.

<!-- test: {"self": "self.eAllContents(oa::Entity)->select(e | e.name = 'Passenger')", "size": 5, "contains": ["Watch Moving Map <oa::OperationalActivity>", "Play Games <oa::OperationalActivity>"]} -->

### R14. Operational capabilities of an entity

**Self:** an operational entity or actor (here `Passenger`).

```aql
self.involvingOperationalCapabilities
```

- From a capability: `self.involvedEntities`.

<!-- test: {"self": "self.eAllContents(oa::Entity)->select(e | e.name = 'Passenger')", "size": 1, "contains": ["Entertain During Flight <oa::OperationalCapability>"]} -->

### R15. Interactions between two operational activities

**Self:** an operational activity.

```aql
self.outgoing->filter(fa::FunctionalExchange)->collect(x | x.name + ' -> ' + x.target.oclAsType(oa::OperationalActivity).name)
```

- In Operational Analysis, interactions (`fa::FunctionalExchange`) connect the activities
  directly: `source` and `target` are activities. In the other layers they connect function
  ports (R30).
- `outgoing` / `incoming` of an activity or function give the exchanges connected to it, in every
  layer (Capella computes them through the ports).
- `outgoing` / `incoming` are typed `activity::ActivityEdge`; `filter` keeps the interactions.

<!-- test: {"self": "self.eAllContents(oa::OperationalActivity)->select(a | a.outgoing->notEmpty())->first()", "size": 3, "contains": ["Aircraft Position -> Broadcast Live Moving-Map Channel", "Aircraft Direction -> Broadcast Live Moving-Map Channel"]} -->

## System Analysis

### R16. System actors

**Self:** any element of the model.

```aql
self.eContainerOrSelf(capellamodeller::SystemEngineering).eAllContents(ctx::SystemComponent)->select(c | c.actor)
```

- The system itself is the `ctx::SystemComponent` with `actor = false`.

IFE: Passenger, Cabin Crew, Aircraft, Ground Operator.

<!-- test: {"size": 4, "contains": ["Passenger <ctx::SystemComponent>", "Ground Operator <ctx::SystemComponent>"]} -->

### R17. Capabilities involving an actor

**Self:** a system actor (here `Passenger`).

```aql
self.involvingCapabilities
```

- Also `self.involvingMissions` for missions.
- In Logical and Physical Architecture, the equivalent is `involvingCapabilityRealizations` (R38).

<!-- test: {"self": "self.eAllContents(ctx::SystemComponent)->select(c | c.name = 'Passenger')", "size": 9, "contains": ["Provide Audio and Video Intercommunication Means <ctx::Capability>", "Provide Video Entertainment Services <ctx::Capability>"]} -->

### R18. Actors involved in a capability

**Self:** a capability (here `Provide Video Entertainment Services`).

```aql
self.involvedSystemComponents->select(c | c.actor)
```

- `involvedSystemComponents`: the actors and the system involved in the capability.

<!-- test: {"self": "self.eAllContents(ctx::Capability)->select(c | c.name = 'Provide Video Entertainment Services')", "size": 1, "contains": ["Passenger <ctx::SystemComponent>"]} -->

### R19. Missions and the capabilities they exploit

**Self:** any element of the model.

```aql
self.eContainerOrSelf(capellamodeller::SystemEngineering).eAllContents(ctx::Mission)->collect(m | m.name + ': ' + m.exploitedCapabilities->collect(c | c.name)->sep(', ')->toString())
```

- From a capability: `self.purposeMissions`.

<!-- test: {"size": 5, "contains": ["Provide Entertainement Solutions: Provide Moving-Map Services, Provide Audio Entertainment Services, Provide Video Entertainment Services, Provide Video Gaming Services", "Provide Cabin Management Solutions: Provide Audio and Video Intercommunication Means"]} -->

### R20. Functions and functional chains of a capability

**Self:** a capability or a capability realization (here the capability `Provide Video Entertainment Services`).

```aql
self.involvedAbstractFunctions
```

- `involvedFunctionalChains`: the chains involved in the capability.
- From a function: `self.involvingCapabilities` (System Analysis),
  `self.involvingCapabilityRealizations` (Logical and Physical Architecture).

<!-- test: {"self": "self.eAllContents(ctx::Capability)->select(c | c.name = 'Provide Video Entertainment Services')", "size": 10, "contains": ["Select Passenger Service <ctx::SystemFunction>", "Manage Passenger Service Interruptions <ctx::SystemFunction>"]} -->

### R21. Leaf functions of a layer

**Self:** any element of the model.

```aql
self.eContainerOrSelf(capellamodeller::SystemEngineering).eAllContents(ctx::SystemFunction)->select(f | f.ownedFunctions->isEmpty())
```

- `ownedFunctions`: the sub-functions; a leaf function has none. The root function of the layer
  is not a leaf when it has sub-functions.
- `la::LogicalFunction`, `pa::PhysicalFunction` or `oa::OperationalActivity` for the other layers.

<!-- test: {"size": 32, "contains": ["Play Airline-Imposed Videos <ctx::SystemFunction>", "Launch Pre-Flight Tests <ctx::SystemFunction>"]} -->

### R22. Leaf functions allocated to no component

**Self:** any element of the model.

```aql
self.eContainerOrSelf(capellamodeller::SystemEngineering).eAllContents(la::LogicalFunction)->select(f | f.ownedFunctions->isEmpty() and f.allocationBlocks->isEmpty())
```

- `allocationBlocks`: the components the function is allocated to (`allocatingLogicalComponents`
  in Logical Architecture is the same, typed).

<!-- test: {"size": 0} -->

### R23. Functions that realize no function of the previous layer

**Self:** any element of the model.

```aql
self.eContainerOrSelf(capellamodeller::SystemEngineering).eAllContents(la::LogicalFunction)->select(f | f.ownedFunctions->isEmpty() and f.realizedSystemFunctions->isEmpty())
```

- Realization (traceability) features by layer: `ctx::SystemFunction.realizedOperationalActivities`,
  `la::LogicalFunction.realizedSystemFunctions`, `pa::PhysicalFunction.realizedLogicalFunctions`;
  the opposite direction is `realizing…` (R37).

<!-- test: {"size": 0} -->

## Logical Architecture

### R24. Functions allocated to a component

**Self:** a component of any layer, selected in the Project Explorer (here the logical component `Seat TV Core Interactions Manager`).

```aql
self.allocatedFunctions
```

- `allocatedFunctions` exists on every component (`la::LogicalComponent`, `ctx::SystemComponent`,
  `pa::PhysicalComponent`, `oa::Entity`); `allocatedLogicalFunctions` is the typed variant.
- Only the functions allocated directly to this component, not to its sub-components (R27).

<!-- test: {"self": "self.eAllContents(la::LogicalComponent)->select(c | c.name = 'Seat TV Core Interactions Manager')", "size": 4, "contains": ["Retrieve VOD Movie Data <la::LogicalFunction>", "Start/Resume Service <la::LogicalFunction>"]} -->

### R25. Functions allocated to a component selected in a diagram

**Self:** a component box selected in an architecture diagram (LAB, SAB, PAB).

```aql
self.target.type->filter(cs::Component).allocatedFunctions
```

- In an architecture diagram a component box represents a `cs::Part`; `type` is the component.
  In a breakdown diagram the box targets the component itself: use `self.target.allocatedFunctions`.
- `type` is declared as the abstract `Type`: without `->filter(cs::Component)` the Interpreter
  view still gives the result, but diagram definitions and M2Doc validate types and report
  "Feature allocatedFunctions not found in EClass Type". Keep the filter so the query works everywhere.

Runs only in Capella (needs a diagram selection).

<!-- test: {"skip": "needs a diagram selection"} -->

### R26. Direct sub-components

**Self:** a logical component (here `Seat TV`).

```aql
self.subLogicalComponents
```

- Physical Architecture: `subPhysicalComponents`; Operational Analysis: `subEntities`. Generic,
  for any component: `self.containedParts.type`.
- `ownedLogicalComponents` is where sub-components are stored; it is usually the same list.

IFE: Seat TV Interactions Manager, Seat TV Audio Video Player, Seat TV Services Manager.

<!-- test: {"self": "self.eAllContents(la::LogicalComponent)->select(c | c.name = 'Seat TV')", "result": ["Seat TV Interactions Manager <la::LogicalComponent>", "Seat TV Audio Video Player <la::LogicalComponent>", "Seat TV Services Manager <la::LogicalComponent>"]} -->

### R27. All sub-components at any depth, and their functions

**Self:** a logical component (here `Seat TV`).

```aql
self->closure(c | c.subLogicalComponents)->excluding(self)
```

- `closure` applies the lambda repeatedly and collects everything reached; the result **includes
  the starting element**, hence `excluding(self)`.
- Functions of the component and all its sub-components:
  `self->closure(c | c.subLogicalComponents).allocatedFunctions`.

<!-- test: {"self": "self.eAllContents(la::LogicalComponent)->select(c | c.name = 'Seat TV')", "size": 5, "contains": ["Seat TV Interactions Manager <la::LogicalComponent>", "Seat TV Audio Video Player <la::LogicalComponent>"]} -->

### R28. Parent component

**Self:** a logical component (here `Media Server`).

```aql
self.eContainer(la::LogicalComponent)
```

- Sub-components are stored in their parent component, so the parent is the first container of
  the same type. `null` for the top component and the actors (stored in a package).
- If the component is only *used* as a part elsewhere (a part typed by a component stored in
  another place), the parent is the owner of the part: `self.representingParts.eContainer(cs::Component)`.

IFE: Aircraft Front Servers.

<!-- test: {"self": "self.eAllContents(la::LogicalComponent)->select(c | c.name = 'Media Server')", "result": "Aircraft Front Servers <la::LogicalComponent>"} -->

### R29. Functional exchanges between two components

**Self:** a logical component (here `Seat TV Core Interactions Manager`, to `Media Server`).

```aql
let b = self.eContainer(la::LogicalArchitecture).eAllContents(la::LogicalComponent)->select(c | c.name = 'Media Server')->first() in self.allocatedFunctions.outgoing->filter(fa::FunctionalExchange)->select(x | b.allocatedFunctions->includes(x.target.eContainer()))
```

- `outgoing` of a function: the exchanges that leave it (Capella collects them from its output
  ports); `filter(fa::FunctionalExchange)` types them.
- `x.target` is the input port of the receiving function; `eContainer()` is that function.
- This gives the exchanges from the component to `b`; swap the two components for the other way.
- `let b = … in`: finds the other component once, by name, in the same layer.

IFE: Media Content Request.

<!-- test: {"self": "self.eAllContents(la::LogicalComponent)->select(c | c.name = 'Seat TV Core Interactions Manager')", "result": ["Media Content Request <fa::FunctionalExchange>"]} -->

### R30. Incoming and outgoing exchanges of a function, with the function at the other end

**Self:** a function of System, Logical or Physical Architecture (here the first logical function that has incoming exchanges).

```aql
self.incoming->filter(fa::FunctionalExchange)->collect(x | x.name + ' from ' + x.source.eContainer(fa::AbstractFunction).name)
```

- `x.source` is the output port of the sending function: `eContainer(fa::AbstractFunction)`
  climbs to the function. `eContainer(T)` rather than `eContainer()`, whose type is unknown, so
  that `.name` is accepted by the validators.
- Outgoing: `self.outgoing->filter(fa::FunctionalExchange)` and `x.target.eContainer(fa::AbstractFunction)`.
- In Operational Analysis, `x.source` is the activity itself (R15).
- Through the ports explicitly: `self.inputs->filter(fa::FunctionInputPort).incomingFunctionalExchanges`
  (same exchanges).

<!-- test: {"self": "self.eAllContents(la::LogicalFunction)->select(f | f.incoming->notEmpty())->first()", "size": 3, "contains": ["Displayed Imposed Video Description from Display Imposed Video Data", "Displayed Imposed Videos List from Display Imposed Video Data"]} -->

### R31. Exchange items of an exchange, and the exchanges that carry an exchange item

**Self:** a functional exchange (here the first one that carries exchange items).

```aql
self.exchangedItems
```

- From an exchange item, the functional exchanges that carry it (there is no derived feature in
  this direction): `self.eInverse('exchangedItems')->filter(fa::FunctionalExchange)`.
  `eInverse` also returns diagram elements in Capella, hence the `filter`.
- Component exchanges: `self.convoyedInformations` on a `fa::ComponentExchange`.

<!-- test: {"self": "self.eAllContents(fa::FunctionalExchange)->select(x | x.exchangedItems->notEmpty())->first()", "size": 1, "contains": ["VOD Control Command <information::ExchangeItem>"]} -->

### R32. Component exchanges of a component

**Self:** a logical component (here `Streaming Server`).

```aql
self.containedComponentPorts.componentExchanges->asOrderedSet()
```

- `containedComponentPorts`: the component ports; `componentExchanges`: the exchanges connected
  to a port. `asOrderedSet()` removes duplicates (an exchange between two ports of the component).
- The component at the other end of an exchange `x`: `x.source` and `x.target` are ports or parts;
  `x.source.eContainer(cs::Component)` works for a port.

<!-- test: {"self": "self.eAllContents(la::LogicalComponent)->select(c | c.name = 'Streaming Server')", "size": 4, "contains": ["Streaming Protocol <fa::ComponentExchange>", "Streaming Protocol <fa::ComponentExchange>"]} -->

### R33. Functional exchanges allocated to a component exchange

**Self:** a component exchange (here the first logical one named `Media Data`).

```aql
self.allocatedFunctionalExchanges
```

- From a functional exchange: `self.allocatingComponentExchanges`.

<!-- test: {"self": "self.eAllContents(fa::ComponentExchange)->select(x | x.name = 'Media Data')->first()", "size": 3, "contains": ["Media Content Request <fa::FunctionalExchange>", "VOD Movies List <fa::FunctionalExchange>"]} -->

### R34. Component exchanges that carry no functional exchange

**Self:** any element of the model.

```aql
self.eContainerOrSelf(capellamodeller::SystemEngineering).eAllContents(fa::ComponentExchange)->select(x | x.allocatedFunctionalExchanges->isEmpty())
```

- Restrict to one layer with a typed start: `….eAllContents(la::LogicalArchitecture).eAllContents(fa::ComponentExchange)`.

<!-- test: {"size": 12, "contains": ["Crew-Aircraft Digital Network <oa::CommunicationMean>", "Maintenance-Aircraft\r\n Digital Network <oa::CommunicationMean>"]} -->

### R35. Component ports connected to no exchange

**Self:** any element of the model.

```aql
self.eContainerOrSelf(capellamodeller::SystemEngineering).eAllContents(fa::ComponentPort)->select(p | p.componentExchanges->isEmpty())
```

- Function ports: `fa::FunctionInputPort` with `incomingFunctionalExchanges->isEmpty()`,
  `fa::FunctionOutputPort` with `outgoingFunctionalExchanges->isEmpty()`.

<!-- test: {"size": 6, "contains": ["FIP 1 <fa::ComponentPort>", "FOP 1 <fa::ComponentPort>"]} -->

### R36. Interfaces provided and required by a component

**Self:** a component (here the first one that provides or requires an interface).

```aql
self.providedInterfaces->collect(i | 'provides ' + i.name) + self.requiredInterfaces->collect(i | 'requires ' + i.name)
```

- Computed from the component ports (`fa::ComponentPort.providedInterfaces` /
  `requiredInterfaces`). Interfaces implemented or used directly by the component:
  `implementedInterfaces`, `usedInterfaces`.

<!-- test: {"self": "self.eAllContents(cs::Component)->select(c | c.providedInterfaces->notEmpty() or c.requiredInterfaces->notEmpty())->first()", "size": 2, "contains": ["provides Media Request", "requires Media Files"]} -->

### R37. Functions realizing a function of the previous layer

**Self:** a system function (here `Play Airline-Imposed Videos`).

```aql
self.realizingLogicalFunctions
```

- The chain of realization features: `oa::OperationalActivity.realizingSystemFunctions`,
  `ctx::SystemFunction.realizingLogicalFunctions`, `la::LogicalFunction.realizingPhysicalFunctions`
  (and `realized…` in the other direction, R23).
- Components: `realizedComponents` / `realizingComponents` on any component, or the typed
  `la::LogicalComponent.realizedSystemComponents`, `realizingPhysicalComponents`,
  `pa::PhysicalComponent.realizedLogicalComponents`.

<!-- test: {"self": "self.eAllContents(ctx::SystemFunction)->select(f | f.name = 'Play Airline-Imposed Videos')", "size": 1, "contains": ["Command Airline-Imposed Video Broadcast <la::LogicalFunction>"]} -->

### R38. Capability realizations involving a component

**Self:** a logical or physical component (here `Passenger`).

```aql
self.involvingCapabilityRealizations
```

- From a capability realization: `self.involvedComponents` (involved components and actors),
  `self.involvedAbstractFunctions` (R20), `self.realizedCapabilities` (the System Analysis
  capabilities it realizes).

<!-- test: {"self": "self.eAllContents(la::LogicalComponent)->select(c | c.name = 'Passenger')", "size": 3, "contains": ["Provide Audio and Video Intercommunication Means <la::CapabilityRealization>", "Provide Video Entertainment Services <la::CapabilityRealization>"]} -->

## Physical Architecture

### R39. Node and behaviour components

**Self:** any element of the model.

```aql
self.eContainerOrSelf(capellamodeller::SystemEngineering).eAllContents(pa::PhysicalComponent)->select(c | c.nature = pa::PhysicalComponentNature::NODE and not c.actor)
```

- `nature` is an enumeration: compare it with a literal `pa::PhysicalComponentNature::NODE`
  (or `BEHAVIOR`, `UNSET`); comparing it with a string is always false.
- `not` applies to the term after it: `not c.actor` here, and `not (a = b)` with parentheses.

<!-- test: {"size": 21, "contains": ["IMPLEMENTATION PCs <pa::PhysicalComponent>", "Video Server Unit <pa::PhysicalComponent>"]} -->

### R40. Behaviour components deployed on a node

**Self:** a node physical component (here `ASU Processor`).

```aql
self.deployedPhysicalComponents
```

- The other direction, from a behaviour component: `self.deployingPhysicalComponents` (its node).

<!-- test: {"self": "self.eAllContents(pa::PhysicalComponent)->select(c | c.name = 'ASU Processor')", "size": 5, "contains": ["Applications Server <pa::PhysicalComponent>", "Aircraft-Specific Network Manager <pa::PhysicalComponent>"]} -->

### R41. Physical links and the components they connect

**Self:** any element of the model.

```aql
self.eContainerOrSelf(capellamodeller::SystemEngineering).eAllContents(cs::PhysicalLink)->collect(l | l.name + ': ' + l.linkEnds->collect(e | e.eContainer(cs::Component).name)->sep(' - ')->toString())
```

- `linkEnds`: the two ends of the link (physical ports, usually); the component is the port's
  container. For one node: `self.containedPhysicalPorts.involvedLinks`.
- `sourcePhysicalPort` / `targetPhysicalPort` give the two ports directly.

<!-- test: {"size": 21, "contains": ["Gigabit Ethernet: Application Server HW / SW - Ethernet Switches", "Gigabit Ethernet: Ethernet Switches - Private Video Display Unit"]} -->

### R42. Component exchanges allocated to a physical link or path

**Self:** a physical link or physical path.

```aql
self.allocatedComponentExchanges
```

- From a component exchange: `self.allocatorPhysicalLinks`.

IFE allocates no component exchange to its physical links: empty result.

<!-- test: {"self": "self.eAllContents(cs::PhysicalLink)->first()", "size": 0} -->

### R43. Physical components realizing a logical component

**Self:** a logical component (here `Media Server`).

```aql
self.realizingPhysicalComponents
```

- From a physical component: `self.realizedLogicalComponents`.

<!-- test: {"self": "self.eAllContents(la::LogicalComponent)->select(c | c.name = 'Media Server')", "result": ["Media Server <pa::PhysicalComponent>"]} -->

## Functional chains and scenarios

### R44. Functions and exchanges of a functional chain

**Self:** a functional chain (here the logical chain `Start Playing VOD Movie`).

```aql
self.involvedFunctions
```

- `involvedFunctionalExchanges`: its exchanges; `involvedElements`: both. A function involved
  several times in the chain is listed several times: add `->asOrderedSet()` for each function once.
- Components of the chain: `self.enactedFunctionalBlocks`.

<!-- test: {"self": "self.eAllContents(la::LogicalArchitecture).eAllContents(fa::FunctionalChain)->select(c | c.name = 'Start Playing VOD Movie')", "size": 9, "contains": ["Capture VOD Selections <la::LogicalFunction>", "Play Audio-Video Stream on Seat TV <la::LogicalFunction>"]} -->

### R45. Functional chains involving a function

**Self:** a function (here the first logical function involved in a chain).

```aql
self.involvingFunctionalChains
```

- Also on a functional exchange.

<!-- test: {"self": "self.eAllContents(la::LogicalFunction)->select(f | f.involvingFunctionalChains->notEmpty())->first()", "size": 2, "contains": ["Watch Imposed Video on Cabin Screen <fa::FunctionalChain>", "Watch Imposed Video on Private Screen <fa::FunctionalChain>"]} -->

### R46. Scenarios of a capability and their messages

**Self:** a capability (here `Provide Video Entertainment Services`).

```aql
self.ownedScenarios->collect(s | s.name + ': ' + s.ownedMessages->collect(m | m.name)->sep(', ')->toString())
```

- `ownedMessages`: the sequence messages; `m.invokedOperation` is the exchange (functional or
  component exchange, operation) the message represents; `ownedInstanceRoles` are the lifelines,
  `representedInstance` the part, function or entity of each.
- `kind` tells the scenario type (`interaction::ScenarioKind::FUNCTIONAL`, `DATA_FLOW`,
  `INTERFACE`, `INTERACTION`).

<!-- test: {"self": "self.eAllContents(ctx::Capability)->select(c | c.name = 'Provide Video Entertainment Services')", "size": 2, "contains": ["[ES] Start VOD Service: Passenger VOD Service Selection, Service Availability, Passenger VOD Service Activation, Available VOD Movies List, Displayed VOD Movies List", "[ES] Start Playing VOD Movie: Displayed VOD Movies List, VOD Movie Selection, Displayed Available Languages, VOD Movie Language Selection, Displayed Movie Description, VOD Movie Play Selection, VOD Movie Control Command, Played Audio Video"]} -->

## States and modes

### R47. States, modes and transitions of a state machine

**Self:** a state machine (here the first one).

```aql
self.eAllContents(capellacommon::StateTransition)->collect(t | t.source.name + ' -> ' + t.target.name)
```

- States and modes: `self.eAllContents(capellacommon::State)` (`capellacommon::Mode` is a subtype);
  pseudo-states (initial, choice…) are `capellacommon::Pseudostate` subtypes.
- `t.triggers` (events) and `t.guard` (a constraint) give the transition conditions.

<!-- test: {"self": "self.eAllContents(capellacommon::StateMachine)->first()", "size": 7, "contains": ["Initial -> Idle", "Idle -> Boarding"]} -->

### R48. Functions available in a state or mode

**Self:** a state or mode.

```aql
self.availableAbstractFunctions
```

- From a function: `self.availableInStates`.

<!-- test: {"self": "self.eAllContents(capellacommon::State)->select(s | s.availableAbstractFunctions->notEmpty())->first()", "size": 5, "contains": ["Listen to Audio <oa::OperationalActivity>", "Make Priority Audio Announcement <oa::OperationalActivity>"]} -->

## Data and interfaces

### R49. Classes and their properties with types

**Self:** any element of the model.

```aql
self.eContainerOrSelf(capellamodeller::SystemEngineering).eAllContents(information::Class)->collect(c | c.name + ' {' + c.ownedFeatures->filter(information::Property)->collect(p | p.name + ': ' + p.type.name)->sep(', ')->toString() + '}')
```

- Attributes and association ends are both `information::Property` in `ownedFeatures`;
  `containedProperties` is a shortcut.
- `p.type` is the class or data type; a property without type prints `'x: '`.
- Association ends without a name print `': Screen'`; skip them with
  `->select(p | p.name <> null and p.name <> '')`.

<!-- test: {"size": 34, "contains": ["Seat {class: CLASS, : Screen}", "Passenger {seat: Seat, name: String, firstName: String, : Seat, : Screen}"]} -->

### R50. Exchange items and their elements

**Self:** any element of the model.

```aql
self.eContainerOrSelf(capellamodeller::SystemEngineering).eAllContents(information::ExchangeItem)->collect(i | i.name + ' (' + i.exchangeMechanism.toString() + '): ' + i.ownedElements->collect(e | e.name)->sep(', ')->toString())
```

- `exchangeMechanism`: `UNSET`, `FLOW`, `OPERATION`, `EVENT` or `SHARED_DATA`
  (`information::ExchangeMechanism::FLOW` in a comparison).
- `ownedElements`: the exchange item elements, each with a `type`.

<!-- test: {"size": 17, "contains": ["Audio-Video Stream (UNSET): stream", "Media ID (UNSET): movie"]} -->

### R51. Enumerations and their literals

**Self:** any element of the model.

```aql
self.eContainerOrSelf(capellamodeller::SystemEngineering).eAllContents(datatype::Enumeration)->collect(e | e.name + ' = ' + e.ownedLiterals->collect(l | l.name)->sep(' | ')->toString())
```

<!-- test: {"size": 9, "contains": ["CLASS = BUSINESS | PREMIUM | ECONOMY", "Language = ENGLISH | FRENCH | CHINESE"]} -->

## EPBS

### R52. Configuration items and the physical artifacts they allocate

**Self:** any element of the model.

```aql
self.eContainerOrSelf(capellamodeller::SystemEngineering).eAllContents(epbs::ConfigurationItem)->collect(ci | ci.name + ' (' + ci.kind.toString() + '): ' + ci.allocatedPhysicalArtifacts->collect(a | a.oclAsType(capellacore::NamedElement).name)->sep(', ')->toString())
```

- `kind`: `epbs::ConfigurationItemKind::HWCI`, `CSCI`, `COTSCI`, `NDICI`, `InterfaceCI`,
  `PrimeItemCI`, `SystemCI`, `Unset`.
- `allocatedPhysicalArtifacts`: physical components, links and ports the item realizes; the
  opposite is `allocatorConfigurationItems`.

<!-- test: {"size": 11, "contains": ["System (SystemCI): ", "Streaming SW (COTSCI): DAC SW, Media Server, PVDU Video Player, Cabin Video Player, Streaming Server"]} -->

## Diagrams and M2Doc

### R53. Diagram title block: diagram name, element and its type

**Self:** the diagram (title block cell of the diagram).

```aql
self.name + ' (' + self.target.name + ', ' + self.target.eClass().name + ')'
```

- In a title block `self` is the diagram descriptor (`DRepresentationDescriptor`), `self.target`
  the element the diagram belongs to (`contexts.md` §3).
- Capella services also work there, e.g. `self.target.getLastModificationDate()` — not in M2Doc.

Runs only in Capella (needs a diagram).

<!-- test: {"skip": "needs a diagram"} -->

### R54. M2Doc table of the components and their functions

**Self:** in an M2Doc template, the declared variable `self` (here a `capellamodeller::SystemEngineering`).

The loop expression:

```aql
self.eAllContents(la::LogicalComponent)->reject(x | x.actor)->sortedBy(x | x.name)
```

In the template (inside a table, one row per component):

```
{m:for c | self.eAllContents(la::LogicalComponent)->reject(x | x.actor)->sortedBy(x | x.name)}
| {m:c.name} | {m:c.allocatedFunctions->collect(f | f.name)->sep(', ')} |
{m:endfor}
```

- An `{m:for}` written on one line adds nothing between iterations: the items run together
  (checked in Capella 7.1.1). Put the body in its own paragraph or table row, or end it with a separator.
- In M2Doc, `{m:…}` takes the expression without `aql:`; `->sep(', ')` is rendered as text
  directly (no `->toString()` needed).
- Capella Java services (`isActor()`, …) do not exist in M2Doc; use the metamodel features
  (`contexts.md` §5–6).

<!-- test: {"size": 19} -->

### R55. Diagrams of an element (M2Doc)

**Self:** in an M2Doc template, a logical component (here `IFE System`).

```aql
self.representationByDescriptionName('Logical Architecture Blank')
```

- `representationByDescriptionName` (M2Doc Sirius services) returns the diagrams of that kind
  whose target is the element; insert them with
  `{m:for d | self.representationByDescriptionName('…')}{m:d.asImage()}{m:endfor}`.
- IFE: the 6 LAB diagrams all belong to `IFE System` ("[LAB] IFE System - All Components, CEs", …).
- Needs the `SiriusSession` option in the generation configuration (`m2doc-services.md`).

Runs only in M2Doc.

<!-- test: {"skip": "M2Doc Sirius service"} -->
