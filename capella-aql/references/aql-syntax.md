# AQL syntax for Capella

Capella 7.0 and 7.1 ship **AQL 7.0.0** (Acceleo 3.7.15). Everything below was checked
by running it with that AQL version on the In-Flight Entertainment System (IFE) sample model
shipped with Capella (`samples/In-Flight Entertainment System` in the Capella sources),
with `self` = the `capellamodeller::SystemEngineering` element (the model root under the project).
Results quoted as "IFE:" come from that run.

Code block conventions in this file:
- `aql` blocks: valid expressions, one per line, copy them as they are;
- `aql-wrong` blocks: mistakes, shown so that you recognise them; never copy them.

The `aql:` prefix is part of the expression in Capella fields (Interpreter view, title blocks, VSM
expressions) but **not** in M2Doc templates (`{m:...}`). See `contexts.md`. The examples below omit it.

## 1. Basics

- An expression starts from a variable. `self` is the current element; other variables depend on
  the context (`contexts.md`).
- `.` reads a feature (attribute or reference) or calls a service: `self.name`, `self.eContents()`.
- **There is no implicit `self`**: `name` alone means "the variable called name". Always write `self.name`.
- Names are case-sensitive and must exist in the metamodel: check them with `scripts/lookup.py`.
  A wrong name gives a validation error in the editor but only an empty/null result in the
  Interpreter, which is easy to miss.

```aql
self.name
self.ownedArchitectures.name
self.ownedArchitectures->size()
```

IFE: `In-Flight Entertainment System`; the 5 architecture names; `5`.

## 2. `.` versus `->`

| Form | Meaning | Example (IFE) |
|---|---|---|
| `x.f` on one object | the value of `f` | `self.name` → `'In-Flight Entertainment System'` |
| `xs.f` on a collection | **implicit collect**: `f` of every element, flattened one level | `self.ownedArchitectures.name` → 5 names |
| `xs->op()` | `op` applied to the collection itself | `self.ownedArchitectures->size()` → `5` |
| `x->op()` on one object | `x` is wrapped into `OrderedSet{x}` first (`null` → empty) | `self->size()` → `1` |

So `xs.name.size()` gives the length of each name, while `xs.name->size()` gives the number of
names. **Collection services (`select`, `size`, `first`, `isEmpty`, …) always take `->`.**
Using `.` on a collection with them applies the service to each element instead.

```aql
self.eAllContents(la::LogicalComponent).name->select(n | n.startsWith('S'))
self.eAllContents(la::LogicalComponent)->select(c | c.actor).name
```

IFE: 7 names starting with S; `Passenger, Cabin Crew, Aircraft, Ground Operator`.

## 3. Literals and type literals

| Literal | Example | Notes |
|---|---|---|
| String | `'text'`, `'it\'s'`, `'a\nb'` | **single quotes only**; `"text"` is a syntax error; Java escapes |
| Integer | `42` | |
| Real | `3.14` | see §4 for mixing with integers |
| Boolean | `true`, `false` | |
| null | `null` | |
| Sequence | `Sequence{1, 2, 2}` | list, keeps duplicates |
| OrderedSet | `OrderedSet{1, 2}` | no duplicates, keeps order |
| Enumeration literal | `pa::PhysicalComponentNature::NODE` | `package::Enum::LITERAL` |
| Type | `la::LogicalComponent` | `package::Class`, package short name mandatory |
| Type union | `{la::LogicalComponent \| ctx::SystemComponent}` | any of the listed types |
| Built-in types | `String`, `Integer`, `Real`, `Boolean`, `Sequence(String)`, `OrderedSet(T)` | |

Type names use the **short name of the package that declares the class**, even for sub-packages:
`la::LogicalComponent`, `fa::FunctionalExchange`, `datavalue::LiteralNumericValue`. The nested form
`information::datavalue::LiteralNumericValue` is read as an enumeration literal, fails with
"invalid enum literal" and shows an empty result in the Interpreter. Use
`scripts/lookup.py packages` for the prefixes.

```aql
self.eAllContents(pa::PhysicalComponent)->select(c | c.nature = pa::PhysicalComponentNature::NODE)->size()
self.eAllContents({la::LogicalComponent | ctx::SystemComponent})->size()
```

IFE: `25`; `28`.

## 4. Operators

From weakest to strongest binding, as defined by the AQL 7.0.0 grammar (`Query.g4`); operators of
one row are evaluated left to right:

| Operators | Notes |
|---|---|
| `implies` | |
| `xor` | |
| `or` | **not** `\|\|` |
| `and` | **not** `&&` |
| `=` `==` `<>` `!=` `<` `<=` `>` `>=` | one level; `=`/`==` are equal, `<>`/`!=` are equal |
| `+` `-` | `+` also concatenates strings; `+`/`-` also join/subtract collections |
| `*` `/` | `/` on two integers truncates: `5 / 2` → `2` |
| `not`, unary `-` | bind **tighter than comparisons** and are applied after `.`/`->` calls |
| `.` and `->` calls | strongest |

When in doubt, add parentheses: `(a or b) and c`.

Traps (all checked):
- `not a = b` is `(not a) = b`: write `not (a = b)` or `a <> b`.
- `-3.abs()` is `-(3.abs())` → `-3`: write `(-3).abs()`.
- **Integers and reals don't mix**: `5 / 2.0`, `5.0 / 2` and `'3.5'.toReal() * 2` all fail
  ("Couldn't find the 'divOp(…)' service"). Use reals on both sides: `5.0 / 2.0` → `2.5`.
  Comparisons fail too, some silently: `1 = 1.0` → `false`, `1 < 2.5` → no result (evaluation error).
- **`->sum()` returns a Long**, which mixes with nothing either: `Sequence{1,2}->sum() = 3` →
  `false` without error, `->sum() + 1` and `->sum() > 2` fail. Compare with a Long
  (`->sum() > 2.toLong()`) or convert (`->sum().toString().toInteger()`). `->size()` is an Integer.
- `'a' + 1 + 2` → `'a12'` but `1 + 2 + 'a'` → `'3a'` (evaluated left to right; as soon as one
  side is a String, `+` concatenates).
- `&&`, `||` and double quotes are syntax errors ("token recognition error at: '&'"; with
  `"abc"`, also "Couldn't find the 'abc' variable"). The Capella Interpreter shows them as errors
  with no result; other tools may print a result after recovering, so read the messages, not
  only the result.
- A precedence mistake can give a plausible value: `not 1 = 2` is `(not 1) = 2`, and the Capella
  Interpreter shows `false` with only "1 warning detected" (checked in Capella 7.1.1). Always
  parenthesize `not (…)`.

```aql
1 + 2 * 3
not (1 = 2)
(-3).abs()
5.0 / 2.0
self.eAllContents(la::LogicalComponent)->size().toString() + ' components'
```

```aql-wrong
not 1 = 2
true && true
"abc"
5 / 2.0
```

## 5. Lambdas

The ten services below take a lambda `variable | expression` (no other service does). The variable
must be named and used explicitly; its type can be given: `c : la::LogicalComponent | c.actor`.
They are called with `->` on a collection.

| Service | Result |
|---|---|
| `xs->select(x \| cond)` | elements for which `cond` is true |
| `xs->reject(x \| cond)` | elements for which `cond` is false |
| `xs->collect(x \| expr)` | `expr` for each element (flattened one level) |
| `xs->any(x \| cond)` | the first element matching, or `null` |
| `xs->exists(x \| cond)` / `xs->forAll(x \| cond)` / `xs->one(x \| cond)` | Boolean |
| `xs->isUnique(x \| expr)` | true if `expr` gives distinct values |
| `xs->sortedBy(x \| expr)` | sorted by `expr`, ascending |
| `xs->closure(x \| expr)` | the elements of `xs` **themselves** plus everything reached by applying `expr` repeatedly (e.g. a function and all its sub-functions) |

**Nested lambdas need different variable names.** An inner lambda reusing the outer name shadows
it without any error: `Sequence{1,2,3}->select(i | Sequence{2,3}->exists(i | i = 2))` returns all
three elements.

```aql
self.eAllContents(la::LogicalComponent)->select(c : la::LogicalComponent | c.actor)->size()
self.eAllContents(la::LogicalComponent)->select(c | c.allocatedFunctions->exists(f | f.name.startsWith('Load'))).name
self.eAllContents(la::LogicalComponent)->sortedBy(c | c.name)->first().name
self.eAllContents(la::LogicalFunction)->select(f | f.name = 'Root Logical Function')->first()->closure(f | f.ownedFunctions)->size()
```

IFE: `4`; `Media Server`; `Aircraft`; `64` (the root function and its 63 sub-functions: add
`->excluding(…)` or `->size() - 1` to leave the start element out).

## 6. `let` and `if`

```aql
let a = 1, b = 2 in a + b
let root = self.eAllContents(la::LogicalFunction)->select(f | f.name = 'Root Logical Function')->first() in root.ownedFunctions->size()
if self.name.startsWith('In') then 'yes' else 'no' endif
```

- `let` declares one or more variables (comma-separated) for the expression after `in`.
- `if … then … else … endif` is an expression: **`else` and `endif` are mandatory**.

## 7. Types, tests and casts

| Expression | Meaning |
|---|---|
| `x.oclIsKindOf(T)` | `x` is a `T` or a subtype of `T` |
| `x.oclIsTypeOf(T)` | `x` is exactly a `T` |
| `xs->filter(T)` | keep the elements of type `T` (and subtypes); also narrows the static type |
| `x.eClass().name` | the class name of `x`, e.g. `'LogicalComponent'` |

**Evaluation** never needs a cast: AQL reads any feature that exists on the actual object.
**Validation** (the VSM and M2Doc editors, `aql_runner.py`, `aql_check.py`) works on declared types, and some
Capella references are declared with an abstract supertype: `cs::Part.type` is a
`capellacore::Type`, `fa::ComponentExchange.source` an `modellingcore::InformationsExchanger`.
`part.type.allocatedFunctions` then evaluates correctly but is reported as an ERROR
("Feature allocatedFunctions not found in EClass Type") by the validators. The Capella
Interpreter view does not validate: it shows the 4 functions with no warning (checked in 7.1.1).
Narrow the type to make the expression valid everywhere (a diagram definition or an M2Doc
template is validated):

```aql
self.eAllContents(cs::Part)->select(p | p.name = 'Seat TV Core Interactions Manager').type->filter(cs::Component).allocatedFunctions.name
self.eAllContents(cs::Part)->select(p | p.name = 'Seat TV Core Interactions Manager')->first().type.oclAsType(cs::Component).allocatedFunctions.name
```

IFE: the 4 functions allocated to that component, both times. `oclAsType(T)` fails at evaluation
when the object is not a `T`; `->filter(T)` drops it instead, so prefer `filter`.
`null.oclIsKindOf(T)` is false (`null` conforms to no type).

```aql
self.eAllContents(la::LogicalComponent)->first().oclIsKindOf(cs::Component)
self.eAllContents(la::LogicalComponent)->first().oclIsTypeOf(cs::Component)
self.ownedArchitectures->filter(la::LogicalArchitecture).name
```

IFE: `true`; `false`; `Logical Architecture`.

**Enumerations are compared with literals, not strings**: `c.nature = 'NODE'` is always false
without any error. Write `c.nature = pa::PhysicalComponentNature::NODE`, or compare text with
`c.nature.toString() = 'NODE'`. Use `scripts/lookup.py enum <Name>` for the literals.

```aql-wrong
self.eAllContents(pa::PhysicalComponent)->select(c | c.nature = 'NODE')->size()
```

## 8. null and empty values

- There is **no `oclIsUndefined()`**: write `x <> null` / `x = null`.
- Reading a feature of `null` returns `null`, no exception (the validator reports it when it can see
  the `null`).
- `->` on `null` treats it as an empty collection: `null->size()` → `0`, `null->isEmpty()` → `true`.
- `->first()` / `->any()` on an empty collection return `null`.
- Single-valued references can be `null`; many-valued ones are empty collections, never `null`.
- An empty text attribute (`summary`, `description`, …) can be `null` or `''` depending on its
  history: test both, `x.summary <> null and x.summary <> ''`.
- Collections can contain `null`: remove them with `->select(e | e <> null)`.

## 9. Collections

AQL has only `Sequence` (list) and `OrderedSet` (no duplicates). Both keep their order. Indexes
start at **1**.

| Service | Example | IFE result |
|---|---|---|
| `size()` | `Sequence{1,2,3}->size()` | `3` |
| `isEmpty()` / `notEmpty()` | `Sequence{}->isEmpty()` | `true` |
| `first()` / `last()` / `at(i)` | `Sequence{1,2,3}->at(1)` | `1` |
| `includes(x)` / `excludes(x)` | `Sequence{1,2}->includes(2)` | `true` |
| `includesAll(xs)` / `excludesAll(xs)` | | |
| `count(x)` | `Sequence{1,2,2}->count(2)` | `2` |
| `indexOf(x)` | `Sequence{'a','b'}->indexOf('b')` | `2` |
| `asSet()` / `asOrderedSet()` / `asSequence()` | `Sequence{1,2,2}->asSet()` | `OrderedSet{1, 2}` |
| `+` / `union` / `concat` | `Sequence{1,2} + Sequence{3}` | `Sequence{1, 2, 3}` |
| `-` / `sub` | `OrderedSet{1,2} - OrderedSet{2}` | `OrderedSet{1}` |
| `intersection(xs)` | `Sequence{1,2}->intersection(Sequence{2,3})` | `Sequence{2}` |
| `including(x)` / `excluding(x)` | `Sequence{1,2,3}->excluding(2)` | `Sequence{1, 3}` |
| `prepend(x)` / `insertAt(i, x)` | | |
| `reverse()` | `Sequence{1,2,3}->reverse()` | `Sequence{3, 2, 1}` |
| `subSequence(from, to)` / `subOrderedSet(from, to)` | `Sequence{1,2,3}->subSequence(2, 3)` | `Sequence{2, 3}` (bounds included) |
| `sum()` | `Sequence{1,2,3}->sum()` | `6`, a **Long** (see §4) |
| `sep(separator)` / `sep(prefix, separator, suffix)` | `Sequence{'b','a'}->sep(', ')` | `Sequence{'b', ', ', 'a'}`; add `->toString()` for `'b, a'` |

- There is **no `->max()` or `->min()`** on collections (only `3.max(5)` on two numbers). Use
  `->sortedBy(x | x)->last()` / `->first()`.
- `sep` returns a **sequence** (elements and separators): the Capella Interpreter shows
  `->sep(', ')` on 4 names as a list of 7 items (checked in 7.1.1). For one String (checked: one line), add
  `->toString()` (with `->`: `.toString()` would convert each item):
  `….name->sep(', ')->toString()` → `'Passenger, Cabin Crew, Aircraft, Ground Operator'`.
  Do this whenever one line of text is wanted (labels, title blocks, comparisons).
- `Sequence{…}` with literal collections inside is flattened by `collect`.

```aql
Sequence{3,1,2}->sortedBy(i | i)->last()
self.eAllContents(la::LogicalComponent)->collect(c | c.name)->asSet()->size()
self.eAllContents(la::LogicalComponent)->select(c | c.name = 'Media Server').allocatedFunctions.name->sep(', ')->toString()
```

## 10. Strings

Indexes start at **1**. There is no `at()` on strings: use `substring(i, i)`.

| Service | Example | IFE result |
|---|---|---|
| `size()` | `'abc'.size()` | `3` |
| `substring(start)` / `substring(start, end)` | `'HelloWorld'.substring(5)` / `'HelloWorld'.substring(1, 5)` | `'oWorld'` / `'Hello'` |
| `index(s)` / `lastIndex(s)` | `'HelloWorld'.index('o')` | `5` |
| `contains(s)` / `startsWith(s)` / `endsWith(s)` | `'abc'.contains('b')` | `true` |
| `matches(regex)` | `'abc'.matches('a.*')` | `true` (whole string, Java regex) |
| `equalsIgnoreCase(s)` | `'Ab'.equalsIgnoreCase('aB')` | `true` |
| `toUpper()` / `toLower()` / `toUpperFirst()` / `toLowerFirst()` | `'abc'.toUpper()` | `'ABC'` |
| `trim()` | `'  x '.trim()` | `'x'` |
| `replace(regex, s)` / `replaceAll(regex, s)` | `'a1b2'.replace('[0-9]', '#')` / `'a1b2'.replaceAll('[0-9]', '#')` | `'a#b2'` (first match only) / `'a#b#'` |
| `substitute(s1, s2)` / `substituteAll(s1, s2)` | `'a.b.c'.substitute('.', '#')` | `'a#b.c'`: literal text, no regex; `substitute` replaces the first occurrence only |
| `tokenize(separators)` | `'Hello World'.tokenize(' ')` | `Sequence{'Hello', 'World'}` |
| `concat(s)` / `+` / `prefix(s)` | `'abc'.prefix('x')` | `'xabc'` |
| `toInteger()` / `toReal()` | `'12'.toInteger() + 1` | `13` |
| `toString()` | `42.toString() + '!'` | `'42!'` |

Note: the upstream AQL documentation gives `'HelloWorld'.substring(5)` = `'World'`. That is wrong:
the result is `'oWorld'` (1-based start index).

## 11. Navigating the model

| Service | Returns |
|---|---|
| `x.eContainer()` | the direct container |
| `x.eContainer(T)` | the nearest container of type `T` (searches upwards, not `x` itself) |
| `x.eContainerOrSelf(T)` | `x` if it is a `T`, else `eContainer(T)` |
| `x.ancestors()` / `x.ancestors(T)` | all containers, nearest first (optionally of type `T`) |
| `x.eContents()` / `x.eContents(T)` | direct children |
| `x.eAllContents()` / `x.eAllContents(T)` | all children at any depth (optionally of type `T` or a type union) |
| `x.siblings()` / `x.siblings(T)` | the other children of the same container |
| `x.eInverse()` / `x.eInverse(T)` / `x.eInverse('feature')` | objects that point to `x` (all, of type `T`, through the named feature), **including its container** |
| `x.eCrossReferences()` | objects that `x` references |
| `x.eClass()` | the metaclass, e.g. `x.eClass().name` |
| `x.eGet('feature')` | reflective feature read |
| `x.eContainingFeature().name` | the name of the feature that stores `x` |

- **Do not use `allInstances()`**: in the Capella Interpreter it returns an empty result. Start
  from a root and use `eAllContents(T)`. From any element:
  `self.eContainerOrSelf(capellamodeller::SystemEngineering).eAllContents(T)`
  (from a diagram element, start from `self.target`).
- `eInverse` uses the session's EMF cross-referencer. It returns the container of `x` (through its
  containment feature, e.g. `eInverse('ownedLogicalComponents')`), objects pointing to `x` through
  stored references, and objects pointing to `x` through features that have an opposite, derived
  ones included. It does **not** follow derived features without an opposite: `eInverse('type')`
  is empty, use the stored feature `eInverse('abstractType')`. Better: use the derived opposite
  feature when `lookup.py` shows one (e.g. `representingParts` instead of `eInverse(cs::Part)`).
- So `x.eInverse(la::LogicalComponent)` includes the parent component of `x`. Filter by a precise
  type, and don't count `eInverse()`: in Capella it **also returns diagram elements** pointing at
  `x` (checked in 7.1.1: on IFE's Media Server, `DNode`, `DNodeContainer`, `DEdge` and
  `DAnnotation` on top of the model elements). `eInverse(T)` with a model type excludes them.

```aql
self.eAllContents(la::LogicalComponent)->first().eContainer(la::LogicalArchitecture).name
self.eAllContents(la::LogicalComponent)->first().ancestors(la::LogicalArchitecture).name
self.eAllContents(la::LogicalComponent)->select(c | c.name = 'Media Server')->first().eInverse(cs::Part).name
self.eAllContents(la::LogicalComponent)->first().eContainingFeature().name
```

IFE: `Logical Architecture`; `Logical Architecture`; `Media Server` (the part typed by the
component); `ownedLogicalComponents`.

## 12. Numbers

`abs()`, `floor()`, `round()`, `div(n)` (integer division), `mod(n)`, `max(n)`, `min(n)`,
`toDouble()`, `toLong()`; comparisons with `<`, `<=`, `>`, `>=`. Example: `7.div(2)` → `3`,
`7.mod(2)` → `1`, `2.5.round()` → `3`.

## 13. Capella operations and services

- Every Capella element has the EOperations `getLabel()` (name, or `[Unnamed element]`) and
  `getFullLabel()` (path from the project root, `/`-separated). They work in every context.
- Capella's Java services (`isActor()`, `getComponentType()`, …) only exist where Capella's
  diagram definitions are loaded (Interpreter, diagram expressions), not in M2Doc.
  See `contexts.md` §5.
- Semantic browser queries are Java, not AQL: see `contexts.md` §4.

## 14. Checklist before giving a query

1. Every type is `package::Class` with the declaring package's short name (`lookup.py class`).
2. Every feature exists on the static type at that point (`lookup.py class` lists inherited ones);
   narrow with `->filter(T)` where a reference is declared with an abstract supertype (§7).
3. Collection services use `->`; `.` is only for features and per-element services.
4. Lambdas name their variable; nested lambdas use different names.
5. Single quotes; `and`/`or`/`not`; `not (a = b)`; `if … then … else … endif`.
6. Enumerations compared with `package::Enum::LITERAL`.
7. No `allInstances()`, no `oclIsUndefined()`, no `->max()`.
8. Integers, reals and `->sum()` (a Long) are not mixed in arithmetic or comparisons.
9. The context's `self` and variables are right (`contexts.md`).
10. `scripts/aql_check.py --context … --self …` reports no ERROR and no "not found" (it checks
    1–8 against the metamodel, without Java); then run it with `aql_runner.py` when possible.
