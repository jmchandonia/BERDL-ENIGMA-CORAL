# Building Contextons from Microtypes

How to say what a number, label or link *is*, using the fewest existing terms
that leave no ambiguity. Read `philosophy.md` first.

## The parts

In brick JSON a contexton is a `value_type` (the microtype term), optional
`value_units` (a unit term), optional `value_context` (a list of further
contextons that qualify it), and the value or values.

| Part | Rule |
| --- | --- |
| Primary microtype | The thing actually measured, computed or identified. |
| Unit | Required for every number. A unit term, including "dimensionless", "count unit", "percent", "pH". The unit is never part of the microtype's meaning. |
| Context | Zero or more qualifying contextons. Each is itself a microtype with a value (text, number with unit, ontology term or object link). |
| Value | Ontology term or object link where one exists; number; text only as a last resort. |

## Choosing the primary microtype

1. **It names the quantity, not the subject.** "concentration", not "nitrate".
   The subject goes in context (`molecule from list` = nitrate).
2. **A statistic is primary.** A standard deviation of a concentration is
   `standard deviation`; context `measurement` = `concentration`; in the
   concentration's unit. Never `concentration` with `statistic` = `standard
   deviation`. The same holds for average, median, minimum, maximum,
   coefficient of variation, ratio, and bounds of a confidence interval.
3. **Use the specific term, not a near miss.** Retention time is not "time
   series"; an observed m/z is not "mass". A near miss is worse than a
   proposal for a new term.
4. **A link is a microtype too.** "strain ID", "environmental sample ID",
   "environmental sample location ID", "condition ID" hold references to
   static objects by their unique name.

## The qualifying contexts in use

These are the recurring building blocks. Prefer them to inventing new ones.

| Context microtype | Says | Example |
| --- | --- | --- |
| `measurement` | which quantity a statistic or derived value summarises; value is a term under "measurement" | `average`; measurement = count |
| `molecule from list` | which chemical; value is a ChEBI term, or a COMO "molecules not in ChEBI" term | `concentration`; molecule = nitrate |
| `relative` | what the value is relative to (text) | `elevation`; relative = mean sea level. `relative growth`; relative = no-stress control cultures |
| `position` | which end or side; value `upper`, `lower` ... | `confidence interval bound`; position = lower |
| `confidence` | confidence level, as a number with "confidence unit" | bound; confidence = 0.95 |
| `category` | which of several like things, as short text, when no term exists | `count`; category = cell. `comment`; category = weather |
| `method` | how it was obtained, only when it distinguishes two variables in the same brick | `azimuth`; method = borescope flow vector |
| `physiochemical state` | dissolved, total, in soil ... | `concentration`; state = dissolved |
| `top` / `bottom` | the two reference ends of a depth or height | `depth`; top = ground surface; bottom = borescope |
| `instrument`, `temperature`, `replicate series` | conditions of a measurement | specific conductivity; temperature = 20 degree Celsius |
| `statistic` | on a *flag or limit* that belongs to a statistic | `above`; measurement = IC50; statistic = confidence interval bound; position = upper |
| `above` / `below` | boolean flags for censored values, with `relative` saying relative to what | below; relative = detection limit |

Order context from the most essential qualifier to the least. Context that is
the same for every variable in the brick belongs in array context, not on each
variable.

## Compose or add a term?

Compose from existing microtypes when the combination reads unambiguously and
each part is something a person would search for separately.

Propose a new term (see `ontology-terms.md`) when:

- the concept is a named quantity in its own right that people search for by
  name (IC50; relative growth; flow rate; cation exchange capacity);
- composition needs a term stretched beyond its definition (using a spatial
  "upper" for a statistical bound with nothing else to anchor it);
- the same composition would recur in many bricks and a single term makes the
  Lakehouse column name shorter and clearer;
- a value set is needed that no ontology offers (a soil behaviour class, a
  GeoChip gene category, a compound absent from ChEBI).

Do not add a term for something that is only a combination of existing ones
with no name of its own, and do not overload `comment` or `description` to
carry structured meaning.

Worked decisions (2026-12): "growth relative to control" could be composed as
`ratio`; measurement = optical density; relative = control. The user chose a
new term `relative growth` under "growth parameter" because it is a standard
named quantity reused across papers. "Confidence interval bound" was added in
preference to `IC50`; position = lower; confidence = 0.95, because the bound is
a statistic and statistics are primary. The yes/no "growth inhibition" call got
its own boolean term because the existing boolean `growth` means something
else (an inhibited culture usually still grows).

## Values

- **Chemicals:** ChEBI term. If CORAL's ChEBI lacks the exact compound, use a
  COMO term under "molecules not in ChEBI" that links (xref) to the nearest
  ChEBI term: the anhydrous compound for a hydrate, the metal and the ligand
  for a complex. Do not silently substitute the nearest ChEBI term.
- **Objects:** the unique name of the static object, mirrored in the string
  values. Never an identifier CORAL has not assigned yet.
- **Taxa, genes, samples, locations:** links to the static objects, not text.
- **Text** is acceptable for names that have no vocabulary (a treatment label,
  a plate well name) and for comments. A text value never serves as a join key.
- **Missing:** null. Null means "not available". A value outside the measurable
  range is null plus an `above` or `below` flag, and the limit itself in a
  separate variable when the source gives it.

## Dimensions

A dimension has a type term (what kind of thing varies) and one or more
1-dimensional contextons. At least one must be informative: an object link, an
ontology term, a number with a unit, or a specific name microtype. When the
rows are identified by a combination (strain plus replicate; location plus
depth plus time), put each part in its own contexton.

## Consequences for the Lakehouse

Every microtype, context value and unit chosen here becomes part of a column
name and a column comment in `enigma.coral`. Check the predicted names in
`berdl-representation.md` before settling on a composition.

## Other ontologies

The same construction applies when the vocabulary is BERVO and not COMO:
primary term for the quantity, qualifiers for subject and method, UO units.
See `bervo-tabular.md` for how it is written down in tables.
