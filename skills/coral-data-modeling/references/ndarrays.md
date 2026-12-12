# Designing a Brick

The JSON format, field by field, with an annotated example and the validator
commands, is in `brick-format.md`. This file is about what to put in it.

## Value typing

### `object_ref`

Use for a concrete imported object. Put the stable unique name in
`object_refs` and mirror it in `string_values`. Do not use a future
CORAL-assigned primary key.

### `oterm_ref`

Use for ontology terms. Put CURIEs in `oterm_refs` and the original mapped
source labels in `string_values`.

### Numeric values

Every numeric variable must have an explicit unit, including dimensionless
scales when an appropriate UO term exists.

## Context and dimensions

- Keep array-wide constants in `array_context`.
- When `typed_values` contains more than one measured variable, mark the array
  as heterogeneous with exactly one array-context scalar property:

  ```json
  {
    "value_type": {
      "term_name": "data variables type",
      "oterm_ref": "ME:0000293",
      "oterm_name": "data variables type"
    },
    "value": {
      "scalar_type": "oterm_ref",
      "oterm_ref": "<the ndarray data_type CURIE>"
    }
  }
  ```

  CORAL uses this marker to add the leading data-variable axis during CSV
  export. Its value must match the top-level `data_type.oterm_ref`.
- For single-location time series, keep location at array level.
- For shared depth, store depth once at array level. For mixed depths, describe
  the channel/screen distinction without inventing an ambiguous bare depth.
- Make depth reference endpoints explicit.
- Keep row-level provenance aligned as a dimension variable.
- Preserve timestamp timezone offsets and DST-distinguishable observations.

## Compound microtypes

A variable's primary term (its `value_type`) is the thing actually measured or
computed; the context terms that follow only qualify it. A statistic is
therefore primary, and its context says what it is a statistic of:

- Standard deviation of a concentration: `standard deviation <ME:0000149>`;
  `measurement <ME:0000120>` = `concentration <ME:0000129>`, in the
  concentration's unit; not `concentration` with `statistic` = `standard
  deviation`.
- Coefficient of variation of AODC cell counts: `coefficient of variation
  <ME:0000358>`; `measurement` = `count <ME:0000126>`; `category` = `cell`.
- Mean cells per microscope field: `average <ME:0000147>`; `measurement` =
  `count`; `category` = `cell`.

Always name the measured quantity for `standard deviation`, `average`,
`coefficient of variation` and other statistics; a bare statistic with only a
unit is ambiguous. The `measurement` context takes any term under
`measurement <ME:0000120>` as its value (concentration, count, ion intensity,
...). Older bricks such as `adams_metals_27ws` used the reverse order
(`concentration`; `statistic` = `standard deviation`); do not copy it.

Use a specific microtype rather than a near miss: retention time is not
`time series`, and an observed m/z is not `mass` or `exact mass` (a property of
a reference compound). When no term fits, propose a new ontology term rather
than overloading `description` or `comment`.

## Common pitfalls

- Using stale ontology labels.
- Omitting numeric units.
- Making a qualifier the primary term, such as `concentration` with
  `statistic` = `standard deviation` instead of `standard deviation` with
  `measurement` = `concentration`.
- Failing to mirror `object_ref` values.
- Filling ID fields with unregistered source strings.
- Reusing stale `.check` files.
- Writing a fake value (`none`, `NA`, 0) where the value is missing.
- Using BERDL/CDM aliases as CORAL static-import headers. Static TSVs require
  the typedef's literal `field_name`; these names may differ from generated
  database columns and from intuitive names.
- Treating the auto-assigned primary-key `id` as a value that must be staged.
- Omitting `data variables type <ME:0000293>` from a multi-variable ndarray.
  `CheckGeneric` can still pass, but CORAL may export only the declared
  dimensions and collapse or lose values from the implicit variable axis.

## Validation

Run `scripts/check_generic.sh` on every brick after generation and after any
change to the JSON or its file name (it overwrites the `.check` file). For a
brick with `V` data variables and dimension sizes `D1...Dn`, also verify after
loading that CORAL exports the shape `[V, D1, ..., Dn]`. Validate static TSVs
against the current typedef as described in `static-objects.md`.

## Design rules

Apply these when choosing a brick's shape and contents. Rules that are
specific to ENIGMA field data are in `domains/enigma.md`.

- **Context is short.** Every context term and value becomes part of the
  Lakehouse column name. Use a word or two (`comment; category = deployment`,
  `measurement = concentration`). Explanations, caveats and provenance go in
  brick-level comments or in the protocol of the producing process.
- **Method lives in the protocol.** Put the full method in a Protocol attached
  to the producing process. A variable's `method` context records only what
  distinguishes two variables in the same brick; omit it when the protocol was
  followed as stated. Take method details from the lab's own documentation for
  that dataset, not from an earlier brick or an unrelated protocol.
- **Physical join keys.** Related bricks share object links, ontology terms,
  position and date-time. Never join on free text such as `description`. A
  source file name may be kept as `comment; category = source file` for
  provenance only.
- **Drop derivable columns** (a second reference for the same depth, ratios of
  stored values, indices computed from stored values).
- **Per-row metadata stays a dimension variable**; only true constants move to
  array context.
- **Rows identified by a combination** get each part as its own dimension
  variable (strain plus replicate series when a source lists an item twice).
- **Treatments and conditions:** a plain condition dimension with a name, and
  dose or pH where the source states them, is preferred to minting Condition
  records for a handful of treatments. Follow the existing pattern within an
  existing family of bricks.
- **Chemicals are terms** on every brick that mentions them, so bricks join.
- **Null means not available.** Use JSON `null`, never a fake term such as
  `none`. Below or above a measurable range: null value, a `below` or `above`
  flag, and the limit in its own variable when the source prints one. Zero is
  not a substitute for "below detection".
- **Derived values keep their source.** Do not recompute published values from
  raw data; store what was published and link the raw bricks through a process.
- **Dates:** a run date, an upload date and a publication date are different
  things. Store the one the source gives and say which it is.
- **Timestamps** carry their UTC offset; state the clock's basis when the
  instrument does not observe daylight time.
- **Source defects** (cells damaged by a spreadsheet, a title that contradicts
  a header, shifted columns, a label that is not a group heading) are resolved
  on evidence and recorded in the brick's comments.
- **One brick per plate or per instrument file** is acceptable for a family
  already modelled that way; name the bricks systematically.
- **Reuse an existing family's exporter** when adding more of the same kind of
  data.
