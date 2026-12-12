# How the Model Appears in the BERDL Lakehouse

The Lakehouse namespace `enigma.coral` is a tabular mirror of CORAL. Modelling
decisions are also table-design decisions, so predict the tables before a
package is presented. The mechanics of producing the tables belong to the
`sync-coral-to-berdl` skill; the *rules* are here.

## What becomes what

| CORAL | Lakehouse |
| --- | --- |
| Static type | one table `sdt_<type>`; the unique name column is the join key |
| Brick (current version only) | one table `ddt_brick<id>`, one row per cell of the array, one column per dimension variable and per data variable |
| Brick catalogue | `ddt_ndarray` (name, description, type, shape, array context as `ddt_ndarray_metadata`, lifecycle) |
| Brick column definitions | `sys_ddt_typedef` (one row per column: term, context, unit, dimension and variable numbers, foreign key) |
| Processes | `sys_process`, with one row per link in `sys_process_input` and `sys_process_output` |
| Ontology terms in use | `sys_oterm` (only terms referenced by data or schema; a term's `xref` lines go to `sys_oterm_links`) |

Withdrawn or superseded bricks stay in `ddt_ndarray` with their lifecycle
fields but have no data table.

## From an N-dimensional brick to a table

A brick table is the brick in long form. These rules define the table a brick
must become; a project without CORAL builds the same table directly.

- **One row per cell**: one row for each combination of positions along all
  dimensions. A brick of shape [209, 52, 3, 3] has up to 209 x 52 x 3 x 3 rows.
  The shape itself is recorded in `ddt_ndarray`, not in the table.
- **Every dimension variable is a column**, repeated on each row that shares
  that position along its dimension.
- **Every data variable is a column.** A brick with several data variables has
  several value columns on the same rows.
- **The dimension-variable columns together identify a row.** Model the
  dimensions so that they do: if two positions along a dimension have identical
  values for all of its variables, the rows cannot be told apart (add the
  distinguishing variable, such as a replicate series).
- **Missing values keep their row.** A cell with no value is a row whose value
  column is null, so `value IS NULL` means "not measured" and the table keeps
  the brick's shape. (CORAL's own export omits null cells; the converter writes
  them back.)
- **One exception: replicates that were never run.** When a brick has a
  `replicate series` dimension and a combination of another dimension's
  position with a replicate has no value in any cell, that replicate was not
  performed and no row is written. Count tables carry rows only for replicates
  that exist.
- **Row order carries no meaning.** Anything that orders the data (time,
  depth, replicate) must be a dimension variable.
- **Column numbering** in `sys_ddt_typedef` follows the brick: the dimension
  number, and the variable number within the dimension; data variables are
  numbered separately.
- **Types**: numbers become `DOUBLE` or `BIGINT`; text, links and term
  identifiers `STRING`; a text variable whose values look boolean stays text.

Check after a sync that the row count is the product of the dimension sizes
(less any unperformed replicates) and that a sample of cells matches the brick.

## Which things are columns

- **Columns come only from dimension variables and data variables.**
- **Array context is not a column**, with one exception: context that links
  the whole brick to an object or term a user would join or filter on
  (Location for a single-location time series, Strain, a carbon source). That
  is materialised as a constant column so the table is joinable.
- **Campaign and lab/personnel context are never columns.** They describe the
  whole brick, are recorded on the producing process, and stay in
  `ddt_ndarray_metadata`. (They are columns only if a brick really has them as
  a dimension variable or variable.)
- **Array-level comments are not columns.** They stay in
  `ddt_ndarray_metadata`. A `comment` (or `description`) used as a dimension
  variable or data variable is a column like any other, so keep its category
  to a word or two.

## Column names

A brick column name is generated from the contexton: primary microtype, then
each context microtype followed by its value, then the unit, lower case with
underscores. A **dimension variable is prefixed with its dimension type**
unless it is a link; a data variable has no prefix.

| Contexton | Column |
| --- | --- |
| data variable `concentration`; `molecule from list` = dioxygen; `physiochemical state` = dissolved; milligram per liter | `concentration_molecule_from_list_dioxygen_physiochemical_state_dissolved_milligram_per_liter` |
| dimension `molecule`, variable `molecular weight`, dalton | `molecule_molecular_weight_dalton` |
| dimension `environmental sample location`, variable `depth`; top = ground surface; bottom = borescope; foot | `environmental_sample_location_depth_top_ground_surface_bottom_borescope_foot` |
| link to a Sample | `sdt_sample_name` |
| link to an ontology term, `molecule from list` | two columns: `molecule_from_list_sys_oterm_id`, `molecule_from_list_sys_oterm_name` |

The dimension type is therefore part of every dimension column's name: choose
a short, specific dimension type too.

There is **no hard length limit**. The aim is the shortest name that still
tells two columns of the same table apart and says what the value is. These
rules were reviewed with the user on 2026-12-11. A case they do not cover is
discussed with the user first and then added here. Whether
a part belongs in the name is decided at modelling time, by what goes into the
contexton:

**Keep a part when**

- it is the quantity itself (the primary microtype), always;
- it distinguishes two columns in the same brick (which molecule, which
  statistic, lower or upper, which replicate series, which method when two
  methods are both present);
- it changes the meaning of the number (what a value is relative to; dissolved
  or total; the two reference ends of a depth);
- it is the unit. The unit is always part of the name.

A column that is a foreign key is always named for its target's key
(`sdt_location_name`, `sdt_strain_name`) and is kept as is; the shortness
rules do not apply to it.

**Drop a part (leave it out of the variable's context) when**

- it is the same for every column in the brick. Put it in array context once;
  an instrument that is identical for all variables is array context, not a
  qualifier on each one;
- the protocol or the brick description already states it and it does not
  distinguish columns (method details, extraction steps, instrument settings).
  A method qualifier is kept only when two methods appear in the same brick.
  It is acceptable for columns in two different bricks to have the same name
  although the methods differ, because each brick's protocol states its method;
- it repeats what another part already says. Two columns whose names differ
  only by near-synonymous context are a sign that one qualifier is redundant
  or that the two are really one variable;
- it is campaign or personnel;
- it is explanatory prose. Explanations go in the brick's comments; where a
  source column name needs explaining, keep the short term in the model and
  put the original column name in the comment (for example a variable modelled
  simply as "microbes", with the source header explained in the comment).

**Prefer**

- a short, specific microtype name over a long generic one plus qualifiers,
  including when proposing new terms;
- as a category value, the words that name the actual source over vaguer
  ones (`category = source OTU label`, not `lab label`);
- a name microtype that says what kind of name it is ("gene name", not
  "gene"), and a link microtype only when the value really is a foreign key
  (something called "probe ID" must resolve to an object);
- one new specific term over a chain of three or four qualifiers that will
  recur across many bricks.

**Flag for discussion** any name that still needs about three or more
qualifiers after applying these rules, or is otherwise long. Do not silently
accept it and do not silently shorten it: show the user the predicted name,
the alternatives (drop a qualifier, move it to array context, propose a term)
and a recommendation.

Check the predicted names while reviewing a brick. The names are only
confirmed when the sync runs, so say so when presenting them.

## Join keys

- Join on object names, ontology term identifiers, and physical coordinates
  (location, port, depth, date-time). Never on free text.
- Two bricks about the same things must use the same microtypes and the same
  value sets for those things, so their columns join. Example: a brick of fitted IC50 values
  and the growth-curve bricks carry the same `molecule from list` terms.
- A foreign key's declared target type must be right in CORAL. A wrong target
  is fixed with a corrected brick in CORAL, never by adjusting the importer.

## Comments

Every table and every column in the Lakehouse has a comment. Comments are part
of the model: they are how a reader, or a program, learns what a column means
without CORAL. They are generated from the model, never typed by hand, and
never taken from a live source file.

### Table comments

Plain text, one sentence or two.

| Table | Comment |
| --- | --- |
| Static type `sdt_<type>` | what one row is: "A sample of material collected from a field location on which further assays or experiments are performed" |
| Brick `ddt_brick<id>` | `<brick name> - <brick description>` |
| System table | what the table holds: "Normalized CORAL process input-object links" |

Because a brick's table comment is its description, write brick descriptions
to stand alone: lab, what was measured, on what, where and when, and the
source (paper, table). No internal jargon, no file paths.

### Column comments

A JSON object. Keys:

| Key | When | Value |
| --- | --- | --- |
| `description` | always | static tables: a sentence saying what the value is; brick tables: the contexton as text, `primary term, context=value, context=value` |
| `unit` | every numeric column | the unit term's label |
| `type` | keys and links | `primary_key`, `unique_key` or `foreign_key` |
| `references` | foreign keys | `table.column` of the target's unique key |
| `source_column` | tables loaded from a file or feed | the source column this value came from |
| `source_label`, `source_headers` | feed tables whose source headers vary | the canonical label, and every source header mapped to it |

Rules:

- The description of a brick column is exactly its contexton, so the comment
  and the column name are two renderings of the same thing: the name is
  compact, the comment is readable. If the comment needs words the contexton
  does not have, the contexton is incomplete; fix the model, not the comment.
- A static column's description says whether it is a key
  ("... (Primary key)", "... (Foreign key)") in words as well as in `type`.
- Units appear in `unit`, not inside the description.
- A column that is a link must declare `type: foreign_key` and `references`;
  that declaration is what the foreign-key checks read.
- Longer explanation (how a value was derived, caveats, corrections to the
  source, what a category means) belongs in the brick's array-context comments,
  which are kept in `ddt_ndarray_metadata`, not in column comments.
- Projects without CORAL additionally put the term identifiers in the column
  comment (variable or dimension term, unit term); see `bervo-tabular.md`.

### Applying and changing comments

- Comments are applied by the ingest from the structured schema, then read
  back and compared; a table or column with a missing or different comment
  fails verification.
- A comment-only change is applied as a metadata update without reloading data.
- For daily feed tables, a source header that would change a comment is
  reported to the user as an action item and held; comments are changed only
  by a deliberate comment sync after the user agrees.

## Changes are never silent

Anything that would add, remove or rename a Lakehouse table or column, or
change a comment or header in bulk, is written up first (what changes, how
many tables, why, how to roll back) and needs the user's approval before the
sync. Tables of bricks that CORAL marks withdrawn or superseded are dropped at each sync: the sync lists them for review and the drop is applied with its explicit flag, which the user has asked to be used on every sync.

## Tables outside `enigma.coral`

Derived or feed-style data that does not go through CORAL (for example
`enigma.continuous_monitoring`, `enigma.sso_staging`, `enigma.fitprivate`)
follow the same naming, comment and join-key rules, and each has its own
design notes. They are not built by the CORAL sync.
