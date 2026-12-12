# CORAL-Style Tabular Data without a CORAL Instance (BERVO)

A project that has no CORAL instance can still model its data in the CORAL
paradigm and publish it to the BERDL Lakehouse as tables. The concepts come
from the BERVO ontology instead of COMO, units from UO, and the description of
every array and column is carried in system tables that mirror what the CORAL
sync produces for `enigma.coral`. Follow these conventions so that such
databases read the same way as `enigma.coral`.

Read `philosophy.md` and `microtypes-and-contextons.md` first; the thinking is
identical and only the vocabulary and the packaging differ.

## Table set

| Table | Content |
| --- | --- |
| `ddt_<name>` | one data table per logical array, in long form: one row per cell, dimension columns first, then measured variables |
| `ddt_ndarray` | one row per array: identifier, name, description, type term, shape, dimension and variable terms, array metadata, lifecycle |
| `sys_ddt_typedef` | one row per data-table column |
| `sdt_<type>` | static object tables (sites, datasets, samples ...) that data tables point at |
| `sys_typedef` | one row per static-table column |
| `sys_oterm` | the complete snapshot of every ontology used (BERVO, UO), not only the referenced terms |

Table names are singular. Each array has exactly one data table, and its
identifier in `ddt_ndarray` and `sys_ddt_typedef` matches the table.

### `sys_ddt_typedef`

`ddt_ndarray_id`, `berdl_column_name`, `berdl_column_data_type`,
`scalar_type`, `foreign_key`, `comment`, `unit_sys_oterm_id`,
`unit_sys_oterm_name`, `dimension_number`, `dimension_oterm_id`,
`dimension_oterm_name`, `variable_number`, `variable_oterm_id`,
`variable_oterm_name`, `original_csv_string`.

- `berdl_column_data_type` is the column's role: `dimension_variable` or
  `variable`. `scalar_type` is the value type (`string`, `float`, `int`,
  `boolean`, `object_ref`, `oterm_ref`). This matches `enigma.coral`.
- `dimension_number` is set on dimension columns and empty on measured
  variables. Columns that describe the same dimension share its number and
  its dimension term; `variable_number` restarts at 1 within each dimension,
  and measured variables are numbered 1..n.
- `foreign_key` is `table.column`, pointing at the unique name column of a
  static table.
- `original_csv_string` records the source header and any transformation
  (for example "multiply by 1000 to convert kPa to Pa").
- Numbering and terms here must agree with the array's row in `ddt_ndarray`.

### `ddt_ndarray`

List-valued columns are JSON arrays; dimension-variable lists are nested, one
inner list per dimension. `ddt_ndarray_shape` lists the size of each
dimension. `ddt_ndarray_metadata` is a JSON list of `[label, value]` pairs
whose label is `Term name <CURIE>` with any qualifier
(`Date, Context = Start <BERVO:...>`), exactly as array context appears in
`enigma.coral`. Lifecycle columns (`withdrawn_date`,
`superceded_by_ddt_ndarray_id`) are present even when empty.

### `sys_typedef` (static tables)

`type_name`, `field_name`, `berdl_column_name`, `scalar_type`, `is_required`,
`is_pk`, `is_upk`, `fk`, `constraint`, `comment`, `units_sys_oterm_id`,
`units_sys_oterm_name`, `type_sys_oterm_id`, `type_sys_oterm_name`. One row per
column of each `sdt_` table; `fk` is `table.column`.

## Worked example

Soil temperature at two depths, logged hourly at several sites.

Data table `ddt_soil_temperature` (long form):

| sdt_location_name | time_datetime | depth_centimeter | temperature_degree_celsius |
| --- | --- | --- | --- |
| SITE-A | 2027-06-01T00:00:00-06:00 | 5 | 11.2 |
| SITE-A | 2027-06-01T00:00:00-06:00 | 20 | 9.8 |

`sys_ddt_typedef` rows (abridged; real rows carry term identifiers and labels
taken from the ontology release in use):

| berdl_column_name | berdl_column_data_type | scalar_type | foreign_key | unit | dimension_number | dimension term | variable_number | variable term |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| sdt_location_name | dimension_variable | object_ref | sdt_location.sdt_location_name | | 1 | Location | 1 | Identifier |
| time_datetime | dimension_variable | string | | | 2 | Time | 1 | DateTime |
| depth_centimeter | dimension_variable | float | | centimeter | 3 | Depth | 1 | Depth |
| temperature_degree_celsius | variable | float | | degree Celsius | | | 1 | Temperature |

`ddt_ndarray` row: identifier and name `ddt_soil_temperature`; type term for
the kind of data; shape `[sites, hours, 2]`; dimension types
`["Location", "Time", "Depth"]` with their identifiers; dimension-variable
types nested per dimension; variable types `["Temperature"]`; metadata such as
`[["Instrument <BERVO:...>", "thermistor string"], ["Link <BERVO:...>", "doi:..."]]`.

Had the logger been the same at every site, "instrument" would be a metadata
pair as shown, not a column. Had each row carried a replicate number, it would
be a fourth dimension column.

## Checks before publishing

- Every data column has exactly one `sys_ddt_typedef` row, and every row
  names an existing column.
- Every term identifier and label matches the `sys_oterm` snapshot shipped
  with the package; every numeric column has a unit term.
- Every combination of term and qualifiers is unique within a table.
- The dimension columns together identify a row (no duplicate keys, or the
  duplicates are counted and explained).
- Every foreign-key value resolves to a row of its static table.
- No column is constant on every row, entirely empty, or holds a sentinel.
- Row counts and a sample of values match the source.
- After loading: comments read back equal the generated ones.

The BERVO and UO files used are those of the project's ontology checkout at
the release it pins; record that release in the package.

## Describing a column

- **One primary term** for the quantity, in `variable_oterm_id`, with its
  label beside it.
- **Qualifiers** follow the same construction as CORAL context:
  `Main concept, Qualifier = value, ...`. Qualifier keys and values are
  ontology concepts wherever a term exists; units inside a qualifier are
  written out (`Depth = 20 (centimeter)`).
- **Statistic first**: `Standard error, Context = leaf area index`, not the
  measurement with `statistic = ...`.
- **Every column has a unique combination** of term and qualifiers. Two
  columns with the same combination mean a qualifier is missing (replicate,
  depth, statistic, method).
- **Prefer a specific term** to a generic one plus qualifiers when the
  ontology has it (a named water-content measure, Easting and Northing).
- **Units** are UO terms for every number, including dimensionless
  quantities (ratio, percent, count, dimensionless). The same quantity uses
  the same unit across datasets of one database.
- **Links**: a column that names a row of a static table is a foreign key to
  that table's unique name column, named for the target
  (`sdt_location_name`). Codes are resolved to names; raw codes are not
  published.

## Writing terms

- CURIEs are `BERVO:8000528` and `UO:0000008`, never the OBO's
  `bervo:BERVO_8000528`. The label is always stored beside the identifier; in
  comments and metadata the form is `Label <BERVO:id>`.
- Check identifiers against the ontology release in use every time a package
  is regenerated. Identifiers can be renumbered between releases; a package
  must be internally consistent with the `sys_oterm` snapshot it ships.
- A term label must be the ontology's label, not a local paraphrase. If the
  ontology has no term for a unit or concept, do not attach a different
  term's identifier with a rewritten label.

## When no term fits

1. Compose from existing concepts (see `microtypes-and-contextons.md`).
2. Otherwise propose the term to the ontology, add it, and regenerate. Record
   the proposal in one place in the mapping file (a `proposed_term` column),
   not in ad hoc notations.
3. An approximate term is allowed only with a written caveat in the comment
   and the data model notes, and is not silently replaced in a later refresh.
4. Administrative source fields that carry no scientific meaning are marked
   as not needed and left out.

"A term exists" is not proof that it means the same thing; check the
definition.

## Column names

The guidance in `berdl-representation.md` ("Column names") applies. In
addition:

- lower case; spaces, commas, `=`, hyphens and dots become `_`; parentheses
  dropped; no dots (Spark reads them as nested fields);
- a dimension column is prefixed with its dimension (`location_`, `time_`,
  `taxon_`), unless the name already starts with it; measured variables have
  no prefix;
- the full UO unit label is appended, not an abbreviation;
- a `Context = ...` qualifier is left out of the name unless it is what tells
  two columns apart;
- booleans are `BOOLEAN` columns named `is_...`.

## Values

- **Constants.** A value that is the same on every row is removed from the
  data table and recorded in `ddt_ndarray_metadata`, unless it is needed as a
  row key. A value that is missing on some rows is not a constant.
  Dataset-level facts (DOI, campaign, date range, coordinate reference
  system) go there too, or on the static dataset record.
- **Missing values** are empty cells that load as null. Source sentinels
  (`NA`, `-999`, `-9999`) are converted. Columns that are entirely empty in
  the source are left out; no all-null column is published without an
  explicit decision.
- **Suspect values** (out of range, duplicates, rows with no measurement) are
  kept and counted, and the counts are pinned in tests. They are source-data
  decisions, not something to edit silently.
- **Quality flags** from the source are kept as a variable with a
  quality-control-flag term and their value set explained in the comment. A
  caveat that applies to a whole column goes in that column's comment.
- **Unit conversion** is done only when the unit ontology lacks the source
  unit; the conversion is stated in the comment and in
  `original_csv_string`, and checked by the validator.
- **Timestamps** are ISO 8601 strings that keep their offset. A date, a
  date-time and a time of day are different terms.
- **Source errors** in headers (for example swapped latitude and longitude)
  are corrected and documented.

## Comments

Every table and column has a comment. A column comment is a JSON object with
the description, the variable or dimension term (identifier and label), the
unit term, and for links `type: foreign_key` with `references`. Comments are
generated from the typedef tables, applied at ingest, and verified by reading
them back.

## Rules that hold throughout

- Never silently drop, invent or alter a field. Never infer missing
  provenance or coordinates.
- Preserve the provenance of every column.
- Staged CSVs contain commas and JSON: readers must use quote `"` and escape
  `"`. Decide whether a staged file changed by its checksum, not its size.
- Publish to an Iceberg namespace `<tenant>.<dataset>`.

## Relation to COMO

BERVO is a good alternative vocabulary to COMO, and work on BERVO has produced
terms and corrections that COMO lacks. The intended direction (not yet
scheduled) is to merge those BERVO updates back into COMO, and to move CORAL
from its internal `ME:` ontology to the released COMO ontology. Until then:
ENIGMA data in CORAL use COMO `ME:` terms; projects without CORAL use BERVO;
when the same concept is added to one, note it for the other.
