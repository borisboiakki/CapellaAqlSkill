# Where AQL runs in Capella, and what `self` is

<!-- check_docs: ignore .nam -->

The same AQL expression can be right in one place and wrong in another, because `self`, the
available variables, the prefix and the available services change. **Ask (or state) the context
before writing a query.** Default: the Interpreter view with a model element selected in the
Project Explorer.

| Context | Prefix | `self` | Other variables | Capella Java services | Details |
|---|---|---|---|---|---|
| Interpreter view, element selected in the Project Explorer | `aql:` | the model element | — | yes (§5) | §1 |
| Interpreter view, element selected in a diagram | `aql:` | the **diagram element** (`diagram::DNodeContainer`, `DNode`, `DEdge`, …); model element = `self.target`, which is a **`cs::Part`** for a component box in an architecture diagram (component = `self.target.type`) | — | yes | §1 |
| Diagram title block cell (Content) | `aql:`, `feature:`, `capella:` | diagram title block: the diagram descriptor (`viewpoint::DRepresentationDescriptor`), model element = `self.target`; element title block: the referenced model element | — | yes | §3 |
| Diagram definitions (VSM / `.odesign`): mappings, styles, labels, filters | `aql:` | usually the model element (the mapping's target) | `view`, `container`, `containerView`, `diagram`, `sourceView`, `targetView`, … | yes | §2 |
| Semantic browser | none (Java) | — | — | — | §4 |
| M2Doc template (`.docx`) | none: `{m:expression}` | only what the template declares (`m:var:` properties) | template variables | no; M2Doc services instead | §6 |

AQL itself (operators, services) is the same everywhere: `aql-syntax.md`.

`scripts/aql_check.py --context C` checks a query for one of these contexts without Java:
`interpreter`, `title-block` and `diagram` accept Capella's Java services (§5) and the Sirius
types (`diagram::DDiagram`, …), `m2doc` accepts the M2Doc services instead (§6), and `aql`
accepts the standard services only, like `aql_runner.py`. Give the type of `self` with `--self`
and the other variables with `--var NAME=TYPE` (e.g. `--var view=diagram::DNodeContainer`).

## 1. Sirius Interpreter view

Open it with *Window > Show View > Other… > Sirius > Interpreter*. Type an expression with the
`aql:` prefix in the upper field; it is evaluated on the current selection and re-evaluated when
the selection changes. The result is shown in the lower field.

- **Project Explorer selection**: `self` is the model element (e.g. a `la::LogicalComponent`).
- **Diagram selection**: `self` is the Sirius view element, not the model element. Use
  `self.target`. Checked in Capella 7.1.1 on IFE: selecting the component "Seat TV Core
  Interactions Manager" in an architecture diagram gives `self` = a `diagram::DNodeContainer`
  and `self.target.name` = `'Seat TV Core Interactions Manager'`.
- **Component boxes show parts.** In LAB, PAB and EAB diagrams (and for actors in SAB) a component
  box represents the `cs::Part` that uses the component, not the component (the diagram mappings
  have domain class `Part`); in OAB, entity boxes are the entities themselves. In IFE's
  "[LAB] IFE System - All Components, CEs" all 23 boxes target parts (read from the sample `.aird`,
  and checked in Capella 7.1.1: `self.target.eClass().name` = `Part` on a component box).
  The part has the component's name, so `self.target.name` hides it. Use `self.target.type` for the
  component (`self.target.type.allocatedFunctions`), or `self.target.getComponentType()` in Capella.
- Other view features: `name` (the displayed label), `eContainer()` (the parent view),
  `self.eContainerOrSelf(diagram::DDiagram)` (the diagram). An edge (`diagram::DEdge`) has
  `sourceNode` and `targetNode` (views; for a component exchange they are the port views, and
  `self.sourceNode.target` is a `fa::ComponentPort`). The diagram background is the
  `diagram::DSemanticDiagram`; its `target` is the element the diagram was created on.
- **`allInstances()` returns an empty result** here (checked: `0`). Start from a root instead:
  `self.eContainerOrSelf(capellamodeller::SystemEngineering).eAllContents(la::LogicalComponent)`
  from a model element, or the same expression on `self.target` from a diagram element
  (`eContainerOrSelf` works from a part as well).
- "No target for evaluation of aql:…" (1 error, no result) means nothing is selected: select an
  element first (it becomes `self`).
- Problems are counted in the view header ("1 warning detected", "2 errors detected"); hover
  the count to read the messages. Checked in Capella 7.1.1:
  - syntax errors are **errors** and give no result: `aql:true && true` → 2 × "token
    recognition error at: '&'"; `aql:"abc"` → 2 × "token recognition error at: '"'" plus
    "Couldn't find the 'abc' variable";
  - an expression that fails at evaluation is only a **warning**: `aql:5 / 2.0` shows an empty
    result (type null), and `aql:not 1 = 2` even shows a plausible `false` (the runner reports
    both as a validation ERROR, e.g. "Couldn't find the 'not(java.lang.Integer)' service").

  - a misspelled feature gives an empty result and one warning **per element**:
    `aql:self.eAllContents(la::LogicalComponent).nam` → 23 × "Feature nam not found in EClass
    LogicalComponent" (the runner only reports a validation INFO "Empty collection: Feature nam
    not found").

  Treat any warning as a wrong expression, not as a detail. An unknown type often just gives an
  empty result.
- The `capella:` prefix (semantic browser queries, §4), `feature:name` and `var:self` also work here.

To develop a diagram expression (§2) in the Interpreter, select an element of that diagram and
replace `self` by `self.target` and `view` by `self`.

## 2. Diagram definitions (Viewpoint Specification Models)

This applies only when someone extends or creates Capella diagrams in a Viewpoint Specification
Project (`.odesign`). Normal Capella users don't write these expressions. Capella's own diagrams
use about 13,000 `aql:` expressions written this way.

In these expressions, **`self` is the model element** (the semantic target of the mapping), not the
view. The variables per expression type come from the Sirius 7.4 metamodel documentation:

| Expression | `self` | Variables | Must return |
|---|---|---|---|
| Mapping *Semantic Candidates Expression* | semantic element of the container (diagram root or parent node) | `containerView`, `diagram` | elements to display |
| Mapping *Precondition Expression* | the candidate element | `container`, `containerView`, `diagram`; edges also `source`, `sourceView`, `target`, `targetView` | Boolean |
| *Conditional Style* predicate | the mapping's semantic element | `view` (the diagram element), `container` (semantic container); Capella also uses `diagram` | Boolean |
| *Label Expression* | the semantic element | `view`, `diagram` | String |
| *Tooltip Expression* | the semantic element | `view` | String |
| *Mapping Filter* semantic condition | the semantic element | — | `true` to **keep** the element visible |
| *Mapping Filter* view condition | the view element | — | `true` to keep visible |
| *Decoration* precondition | the semantic element | `view`, `element`, `containerView`, `container`, `diagram` | Boolean |
| Diagram *Precondition* (creation) | the element the diagram is created on | — | Boolean |
| Edge style *Size Computation* | the semantic element | `view`, `sourceView`, `targetView`, `diagram` | Integer |

Examples from Capella's own definitions:

```text
aql:self.nature = pa::PhysicalComponentNature::NODE                      (conditional style)
aql:self = container                                                      (conditional style)
aql:diagram.activatedFilters->select(f | f.name = 'collapse.ports.filter')->size() = 0
aql:self.isFunctionPortWithoutExchanges(self.eContainerOrSelf(diagram::DDiagram))   (view condition)
aql:'[EAB] ' + self.name                                                  (diagram title)
```

Notes:
- `diagram` is a `diagram::DSemanticDiagram`; `diagram.target` is the element the diagram was
  created on; `diagram.activatedFilters` lists active filters.
- Filters and conditional styles are evaluated at every refresh: keep them cheap (no
  `eAllContents()` from the root).
- Use `filter(T)` or a typed lambda if the editor cannot infer the type of a variable.

## 3. Diagram and element title blocks

Capella diagrams can hold *title blocks* (tables of name/content cells), set in the cell's
Properties view (*Content* field) or as defaults in *Window > Preferences > Capella > Diagram >
Title Block*. A Content cell is evaluated through the session interpreter, so these prefixes work:
`aql:`, `feature:<feature>` and `capella:<query>` (§4).

- **Diagram title block**: `self` is the diagram's `viewpoint::DRepresentationDescriptor`.
  `self.name` is the diagram name, `self.target` the model element the diagram is created on,
  `feature:documentation` the diagram's documentation.
  Checked in Capella 7.1.1 on IFE's "[LAB] IFE System - All Components, CEs":
  `aql:self.eClass().name` → `DRepresentationDescriptor`, `aql:self.target.name` → `IFE System`.
- **Element title block**: `self` is the model element the title block references.

Capella's default diagram title block:

| Name | Content |
|---|---|
| Name | `feature:name` |
| Last change date | `aql:self.getLastModificationDate()` (a Capella service) |
| Summary | `aql:self.target.summary` |
| Description | `feature:documentation` |

Examples (diagram title block):

```text
aql:self.target.name
aql:self.target.eContainer(cs::BlockArchitecture).name
aql:self.target.getFullLabel()
```

## 4. Semantic browser and the `capella:` prefix

The *Semantic Browser* view (current / referenced / referencing elements) is implemented with Java
queries, **not AQL**: there is no AQL to write or change there. Capella registers an extra Sirius
interpreter that runs one of these queries from an expression:

```text
capella:allocatedLogicalFunctions
```

The name is the browser label in lower camel case ("Allocated Logical Functions" →
`allocatedLogicalFunctions`). The query runs on the selected element (a diagram element is
resolved to its model element). A `capella:` expression is a whole expression on its own: it
cannot be combined with AQL operators or used inside an `aql:` expression. It works in the
Interpreter view and in title blocks. On a diagram box of a part (LAB/PAB/EAB component), it
runs on the **component**, not on the part, unlike `aql:self.target` (see §1).

`semantic-browser-queries.md` lists every query (309 names in Capella 7.0/7.1) by the type it
applies to. To get the same information inside an AQL expression, navigate the metamodel instead
(e.g. `self.allocatedFunctions`); the semantic browser label usually matches a derived feature
(`lookup.py search`).

## 5. Capella Java services

Capella's diagram definitions declare Java service classes (`CsServices`, `CapellaServices`,
`FaServices`, …). In a Capella session these services can be called from `aql:` expressions like
features: `self.isActor()`. They are **not standard AQL**, are not documented by Capella, and do
not exist in M2Doc or in the offline runner. Checked in the M2Doc interpreter (Capella 7.1.1):
`c.isActor()` gives "ERROR: Couldn't find the 'isActor(EClassifier=LogicalComponent)' service";
the runner reports the same message. In M2Doc use the feature instead (`c.actor`).

They also work in the Interpreter view and in title blocks (checked in Capella 7.1.1:
`c.isActor()` selects the 4 IFE actors in the Interpreter; `aql:self.getLastModificationDate()`
gives a date in a diagram title block).

Read-only services that are often useful (signatures from the Capella 7.1.1 source):

| Service | Receiver | Result |
|---|---|---|
| `isActor()` | any element | true for an actor component or a part typed by one |
| `getComponentType()` | `cs::Component`, `cs::Part`, `information::Port`, a diagram element | the component itself, the part's type, the port's owner |
| `getSubComponents()` | `cs::Component`, `cs::BlockArchitecture` | sub-components, actors excluded |
| `getRelatedComponents()` | `cs::Interface` | components using or implementing the interface, directly or through their ports (unordered) |
| `isAbstract()` | any element | `abstract` flag of classes, data types and values |
| `computeComponentLabel()` | a component | the label shown in diagrams |
| `getLastModificationDate()` | `viewpoint::DRepresentationDescriptor` | last change date of a diagram (formatted) |

A service can differ from the feature with a similar name: `getAllocatedFunctions()` returns the
allocated functions **plus the parent function of each**, unlike the `allocatedFunctions` feature.

Rules:
- Prefer metamodel features (portable, checkable with `lookup.py`); use a service only when it
  saves real work, and say that it requires a Capella session.
- Never call services whose names start with `create`, `move`, `set`, `remove`, `delete`, `add`,
  `show`, `hide`, `reconnect`, `ensure` or `force`: they modify the model or diagrams. Even
  `getRootFunction()` creates the root function if it is missing.

## 6. M2Doc templates

M2Doc (an Obeo add-on, installed from the Capella extensions update site) generates Word
documents from `.docx` templates. **M2Doc 4.0.2** is the version distributed for Capella 7.0.x and
7.1.x; Capella 7.0 users may also have 3.3.x / 4.0.0 / 4.0.1.

Statements:

| Statement | Syntax |
|---|---|
| Insert a value | `{m:expression}` |
| Condition | `{m:if expression}` … `{m:elseif expression}` … `{m:else}` … `{m:endif}` |
| Loop | `{m:for x \| expression}` … `{m:endfor}` |
| Variable | `{m:let x = expression}` … `{m:endlet}` |
| Comment | `{m:comment text}` |
| Bookmark / link | `{m:bookmark 'id'}` … `{m:endbookmark}`, `{m:link 'id' 'text'}` |
| Kept user text | `{m:userdoc 'id'}` … `{m:enduserdoc}` |

The bookmark name, link text and user doc id are AQL expressions too: write a literal in single
quotes (`'intro'`) or build it (`{m:bookmark 'comp-' + c.id}`).

- The expression is plain AQL **without** the `aql:` prefix. Since M2Doc 4.0 statements are
  plain text `{m:…}` typed in the document (M2Doc 4 migrates older templates); M2Doc 3.x uses
  Word fields holding `m:…`.
- `{m:` has no spaces inside; a statement starts and ends in the same paragraph.
- There is no implicit `self`: the variables are declared in the template properties
  (`m:var:<name>` = type, e.g. `m:var:self` = `capellamodeller::SystemEngineering`; types use the same
  `package::Class` names) and get their values from the generation configuration (`.genconf`).
- The metamodels used in types are declared in the template properties as `m:uri:<nsURI>`, e.g.
  `m:uri:http://www.polarsys.org/capella/core/la/7.0.0` (one per Capella package used:
  `…/core/modeller/7.0.0`, `…/core/cs/7.0.0`, `…/core/fa/7.0.0`, …; the nsURIs are in
  `data/metamodel.json`) and, for diagrams, `m:uri:http://www.eclipse.org/sirius/1.1.0` and
  `m:uri:http://www.eclipse.org/sirius/diagram/1.1.0`. The *Edit Template properties* command
  (right-click on the `.docx` template) edits these properties.
- Capella and Sirius services must be imported in the template properties (select the Capella
  package, or `m:import:org.obeonetwork.capella.m2doc.aql.queries.M2DocGenServices` and
  `…SemanticBrowserServices`). The Sirius services need the `SiriusSession` option (the `.aird` file).
- The *M2Doc interpreter* view (*Window > Show View > Other… > M2Doc*) evaluates expressions
  against a `.genconf`, with the template variables plus `selection` (the selected element).
  Checked in Capella 7.1.1 with the sample project "In-Flight Entertainment System With M2Doc"
  (`Template SA Complete.genconf`): `self.eAllContents(la::LogicalComponent)->size()` → `23`.
  That sample project's templates are good starting points for a new template.

`m2doc-services.md` lists the services: diagrams as images (`asImage()`,
`asImageByRepresentationDescriptionName(...)`), Capella helpers and the semantic browser queries as
AQL services (e.g. `getAllocatedLogicalFunctions()` on a logical component). These exist **only in
M2Doc**.

Example with `m:var:self` = `capellamodeller::SystemEngineering`: one line per logical component that
is not an actor, then every Logical Architecture Blank diagram (LAB) as an image. LAB diagrams are
created on logical components (IFE: 6 of them), so they are found from the components:

```text
{m:for c | self.eAllContents(la::LogicalComponent)->reject(x | x.actor)}
{m:c.name}: {m:c.allocatedFunctions.name->sep(', ')}
{m:endfor}
{m:for d | self.eAllContents(la::LogicalComponent).representationByDescriptionName('Logical Architecture Blank')}
{m:d.asImage()}
{m:endfor}
```

## 7. Not AQL

These Capella features take no AQL: validation rules, the semantic browser (except through
`capella:`), Properties views, Python4Capella scripts (Python; they read the same metamodel), and
the Mass Editing / Mass Visualization views.
