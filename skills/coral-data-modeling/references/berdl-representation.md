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
- **Comments never become columns** or parts of column names.

## Column names

A brick column name is generated from the contexton, in this order: primary
microtype, then each context microtype followed by its value, then the unit.
For example `concentration` + `molecule from list` = dioxygen +
`physiochemical state` = dissolved + milligram per liter gives
`concentration_molecule_from_list_dioxygen_physiochemical_state_dissolved_milligram_per_liter`.
Object links are named for the target table's key (`sdt_strain_name`).

There is **no hard length limit**. The aim is the shortest name that still
tells two columns of the same table apart and says what the value is. Whether
a part belongs in the name is decided at modelling time, by what goes into the
contexton:

**Keep a part when**

- it is the quantity itself (the primary microtype), always;
- it distinguishes two columns in the same brick (which molecule, which
  statistic, lower or upper, which replicate series, which method when two
  methods are both present);
- it changes the meaning of the number (what a value is relative to; dissolved
  or total; the two reference ends of a depth);
- it is the unit.

**Drop a part (leave it out of the variable's context) when**

- it is the same for every column in the brick. Put it in array context once;
  an instrument that is identical for all variables is array context, not a
  qualifier on each one;
- the protocol or the brick description already states it and it does not
  distinguish columns (method details, extraction steps, instrument settings);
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
  including when proposing new terms (for example "GeoChip gene category");
- the label that names the actual source over a vaguer one ("source OTU
  label", not "lab label");
- a name microtype that says what kind of name it is ("gene name", not
  "gene"), and a link microtype only when the value really is a foreign key
  (something called "probe ID" must resolve to an object);
- one new specific term over a chain of three or four qualifiers that will
  recur across many bricks.

Check the predicted names while reviewing a brick. The names are only
confirmed when the sync runs, so say so when presenting them.

## Join keys

- Join on object names, ontology term identifiers, and physical coordinates
  (location, port, depth, date-time). Never on free text.
- Two bricks about the same things must use the same microtypes and the same
  value sets for those things, so their columns join. Example: the IC50 brick
  and the growth-curve bricks carry the same `molecule from list` terms.
- A foreign key's declared target type must be right in CORAL. A wrong target
  is fixed with a corrected brick in CORAL, never by adjusting the importer.

## Comments

Every table and every column has a comment. Column comments carry the term,
context, unit and, for links, the foreign-key declaration; they also record
the source column (`source_column`, or `source_label` with `source_headers`)
where known. Comments are applied only through the sync's comment path.

## Changes are never silent

Anything that would add, remove or rename a Lakehouse table or column, or
change a comment or header in bulk, is written up first (what changes, how
many tables, why, how to roll back) and needs the user's approval before the
sync. Obsolete brick tables are dropped on every sync (standing instruction).

## Tables outside `enigma.coral`

Derived or feed-style data that does not go through CORAL (for example
`enigma.continuous_monitoring`, `enigma.sso_staging`, `enigma.fitprivate`)
follow the same naming, comment and join-key rules, and each has its own
design notes. They are not built by the CORAL sync.
