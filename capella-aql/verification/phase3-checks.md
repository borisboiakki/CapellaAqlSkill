# Phase 3 checks to run in Capella 7.0 / 7.1 on the IFE sample

These checks confirm a selection of the recipes in `references/capella-recipes.md` in Capella
itself, on the IFE model shipped with Capella (`samples/In-Flight Entertainment System`), as in
phases 1 and 2. All 55 recipes were run with the offline runner (`scripts/check_recipes.py`); the
expected values below come from it. The selection covers each layer, the derived features the
runner now takes from Capella's Java helpers (sub-components, capability involvements,
realizations), and the three recipes that only Capella can run (diagram selection, title block,
M2Doc).

Write ✅, or ❌ with the value or error message you got, in the **Result** column. For
*observe* rows, write what you see.

In the markdown source, a `|` inside a query is written `\|`: if you copy from the raw file,
remove the backslash (`select(c | c.actor)`).

**Results (Capella 7.1.1, 2026-12-11): all 24 checks passed.**

## A. Interpreter, model root selected

In the Project Explorer select the top element **In-Flight Entertainment System**, open the
Interpreter (*Window → Show View → Other… → Interpreter*) and paste the query, `aql:` prefix
included. These recipes start with `self.eContainerOrSelf(capellamodeller::SystemEngineering)`, so
they also work with any other element selected: try one with another element to check.

| # | Recipe | Selection | Query | Expected | Result |
|---|---|---|---|---|---|
| P3-1 | R2 Find elements by name | model root | `aql:self.eContainerOrSelf(capellamodeller::SystemEngineering).eAllContents(capellacore::NamedElement)->select(e \| e.name = 'Media Server')` | 4: the logical component `Media Server`, the physical component `Media Server`, and a part for each | ✅ |
| P3-2 | R5 Number of components and functions per layer | model root | `aql:self.eContainerOrSelf(capellamodeller::SystemEngineering).ownedArchitectures->collect(a \| a.name + ': ' + a.eAllContents(cs::Component)->size().toString() + ' components, ' + a.eAllContents(fa::AbstractFunction)->size().toString() + ' functions')` | 5 lines: Operational Analysis: 8 components, 24 functions; System Analysis: 5, 44; Logical Architecture: 23, 64; Physical Architecture: 64, 103; EPBS Architecture: 11, 0 | ✅ |
| P3-3 | R6 Elements without a description | model root | `aql:self.eContainerOrSelf(capellamodeller::SystemEngineering).eAllContents(la::LogicalComponent)->select(c \| c.description = null or c.description.trim() = '')` | 23 (no logical component has a description) | ✅ |
| P3-4 | R8 Names sorted alphabetically, as one comma-separated text | model root | `aql:self.eContainerOrSelf(capellamodeller::SystemEngineering).eAllContents(ctx::SystemComponent)->select(c \| c.actor)->sortedBy(c \| c.name)->collect(c \| c.name)->sep(', ')->toString()` | one line: `Aircraft, Cabin Crew, Ground Operator, Passenger` | ✅ |
| P3-5 | R21 Leaf functions of a layer | model root | `aql:self.eContainerOrSelf(capellamodeller::SystemEngineering).eAllContents(ctx::SystemFunction)->select(f \| f.ownedFunctions->isEmpty())` | 32 system functions | ✅ |
| P3-6 | R34 Component exchanges that carry no functional exchange | model root | `aql:self.eContainerOrSelf(capellamodeller::SystemEngineering).eAllContents(fa::ComponentExchange)->select(x \| x.allocatedFunctionalExchanges->isEmpty())` | 12 component exchanges | ✅ |
| P3-7 | R39 Node and behaviour components | model root | `aql:self.eContainerOrSelf(capellamodeller::SystemEngineering).eAllContents(pa::PhysicalComponent)->select(c \| c.nature = pa::PhysicalComponentNature::NODE and not c.actor)` | 21 physical components | ✅ |
| P3-8 | R41 Physical links and the components they connect | model root | `aql:self.eContainerOrSelf(capellamodeller::SystemEngineering).eAllContents(cs::PhysicalLink)->collect(l \| l.name + ': ' + l.linkEnds->collect(e \| e.eContainer(cs::Component).name)->sep(' - ')->toString())` | 21 lines, the first `Gigabit Ethernet: Application Server HW / SW - Ethernet Switches` | ✅ |
| P3-9 | R52 Configuration items and the physical artifacts they allocate | model root | `aql:self.eContainerOrSelf(capellamodeller::SystemEngineering).eAllContents(epbs::ConfigurationItem)->collect(ci \| ci.name + ' (' + ci.kind.toString() + '): ' + ci.allocatedPhysicalArtifacts->collect(a \| a.oclAsType(capellacore::NamedElement).name)->sep(', ')->toString())` | 11 lines, the second `Streaming SW (COTSCI): DAC SW, Media Server, PVDU Video Player, Cabin Video Player, Streaming Server` | ✅ |

## B. Interpreter, element selected

Select the element in the Project Explorer (expand the model tree), then paste the query.

| # | Recipe | Selection | Query | Expected | Result |
|---|---|---|---|---|---|
| P3-10 | R17 Capabilities involving an actor | System Analysis → Structure: system actor **Passenger** | `aql:self.involvingCapabilities` | 9 capabilities: Provide Audio and Video Intercommunication Means, Provide Video Entertainment Services, Provide Video Gaming Services, Provide Wi-Fi Connectivity Service, Provide Satellite and Internal Telephony Services, Provide Moving-Map Services, Provide Audio Entertainment Services, Provide Personal Device Connectivity, Provide Access Management Control | ✅ |
| P3-11 | R26 Direct sub-components | Logical Architecture → Structure → IFE System: **Seat TV** | `aql:self.subLogicalComponents` | Seat TV Interactions Manager, Seat TV Audio Video Player, Seat TV Services Manager | ✅ |
| P3-12 | R27 All sub-components at any depth, and their functions | the same **Seat TV** | `aql:self->closure(c \| c.subLogicalComponents)->excluding(self)` | 5: the 3 above, then Seat TV Core Interactions Manager, Seat TV Airline-Specific Interactions Manager | ✅ |
| P3-13 | R29 Functional exchanges between two components | Logical Architecture: **Seat TV Core Interactions Manager** (inside Seat TV → Seat TV Interactions Manager) | `aql:let b = self.eContainer(la::LogicalArchitecture).eAllContents(la::LogicalComponent)->select(c \| c.name = 'Media Server')->first() in self.allocatedFunctions.outgoing->filter(fa::FunctionalExchange)->select(x \| b.allocatedFunctions->includes(x.target.eContainer()))` | Media Content Request | ✅ |
| P3-14 | R37 Functions realizing a function of the previous layer | System Analysis → System Functions: **Play Airline-Imposed Videos** | `aql:self.realizingLogicalFunctions` | Command Airline-Imposed Video Broadcast | ✅ |
| P3-15 | R38 Capability realizations involving a component | Logical Architecture: logical actor **Passenger** | `aql:self.involvingCapabilityRealizations` | 3: Provide Audio and Video Intercommunication Means, Provide Video Entertainment Services, Provide Access Management Control | ✅ |
| P3-16 | R40 Behaviour components deployed on a node | Physical Architecture: node **ASU Processor** | `aql:self.deployedPhysicalComponents` | 5: Applications Server, Aircraft-Specific Network Manager, Cabin Video Player, Core Aircraft Interface, Aircraft-Specific Aircraft Interface | ✅ |
| P3-17 | R43 Physical components realizing a logical component | Logical Architecture: **Media Server** (inside Aircraft Front Servers) | `aql:self.realizingPhysicalComponents` | Media Server (the physical component) | ✅ |
| P3-18 | R44 Functions and exchanges of a functional chain | Logical Architecture: functional chain **Start Playing VOD Movie** | `aql:self.involvedFunctions` | 9 functions, `Prepare Broadcasts` twice: Capture VOD Selections, Play Audio-Video Stream on Seat TV, Command VOD Session, Process VOD Movie Controls, Prepare Broadcasts, Broadcast Audio Video Stream, Watch Movie on Private Screen, Store Digital Media, Prepare Broadcasts | ✅ |
| P3-19 | R47 States, modes and transitions of a state machine | Operational Analysis → Operational Entities → Aircraft: **Operational Entity State Machine** | `aql:self.eAllContents(capellacommon::StateTransition)->collect(t \| t.source.name + ' -> ' + t.target.name)` | 7 transitions: Initial -> Idle, Idle -> Boarding, Boarding -> Takeoff, Takeoff -> Cruising, Cruising -> Landing, Landing -> Disembarkation, Disembarkation -> Idle | ✅ |

## C. Diagrams

Open the diagram **[LAB] IFE System - All Components, CEs** (Logical Architecture).

| # | Recipe | Selection | Query | Expected | Result |
|---|---|---|---|---|---|
| P3-20 | R25 Functions allocated to a component selected in a diagram | in the diagram, the box **Seat TV Core Interactions Manager** | `aql:self.target.type.allocatedFunctions` | 4: Retrieve VOD Movie Data, Start/Resume Service, Process VOD Movie Controls, Handle VOD Service Activation and Interruption | ✅ |
| P3-21 | R53 Diagram title block: diagram name, element and its type | the diagram itself, in the Project Explorer (under IFE System); *observe* also in a title block cell if you have one | `aql:self.name + ' (' + self.target.name + ', ' + self.target.eClass().name + ')'` | `[LAB] IFE System - All Components, CEs (IFE System, LogicalComponent)` | ✅ |

## D. M2Doc

In an M2Doc template whose variable `self` is the model's `SystemEngineering` element (the top
element below the project, as in phase 2), with the `SiriusSession` option set:

| # | Recipe | Template text | Expected | Result |
|---|---|---|---|---|
| P3-22 | R54 M2Doc table of the components and their functions | `{m:for c \| self.eAllContents(la::LogicalComponent)->reject(x \| x.actor)->sortedBy(x \| x.name)}{m:c.name}: {m:c.allocatedFunctions->collect(f \| f.name)->sep(', ')}{m:endfor}` (one line per component, or a table row as in the recipe) | 19 components, from Aircraft Front Servers to Streaming Server, each with its functions | ✅ |
| P3-23 | R55 Diagrams of an element (M2Doc) | `{m:for d \| self.eAllContents(la::LogicalComponent)->select(c \| c.name = 'IFE System').representationByDescriptionName('Logical Architecture Blank')}{m:d.name} {m:endfor}` | the names of the 6 LAB diagrams of IFE System ([LAB] IFE System - All Components, CEs, [LAB] [BUILD] Template, …). *Observe*: replace `{m:d.name}` with `{m:d.asImage()}` to get the images | ✅ the 19 components with their functions; written on one line, the items run together (no separator between iterations) |
