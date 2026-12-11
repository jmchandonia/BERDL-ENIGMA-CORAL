# CORAL-Style Tabular Data with BERVO (non-ENIGMA projects)

Some projects publish to the BERDL Lakehouse with no CORAL instance and no
COMO: the Watershed SFA soil moisture benchmark
(`/scratch/jmc/bioepic-benchmark-datasets`, "WFSFA") and the CHESS / East River
datasets (`/scratch/jmc/chess`). They apply the same paradigm directly in
tables, with the BERVO ontology for concepts and UO for units. This file
states the common rules, then how the two projects differ. Surveyed 2026-12-11.

## Common rules

- **One logical array per dataset.** Row dimensions are columns of the data
  table; measured values are data variables; the array is described by one row
  of `ddt_ndarray` and one row per column in `sys_ddt_typedef`.
- **The same thinking as CORAL** (`philosophy.md`,
  `microtypes-and-contextons.md`): a primary term for the quantity, qualifiers
  for subject and conditions, a unit term for every number, links instead of
  text where a target table exists.
- **CURIEs** are written `BERVO:8000528` and `UO:0000008` (never the OBO's
  `bervo:BERVO_8000528`), always with the label beside the identifier. In
  comments and metadata the form is `Label <BERVO:id>`.
- **Dimension variables first**, grouped by dimension; `dimension_number` is
  set on dimension columns and empty on measurements; numbering in
  `sys_ddt_typedef` must agree with `ddt_ndarray`.
- **Constants.** A value that is the same on every row belongs in
  `ddt_ndarray_metadata`, not in a column, unless it is needed as a row key.
  A value missing on some rows is not a constant.
- **Missing values** are empty cells (null), never sentinel strings; source
  sentinels (`-999`, `NA`) are converted. Wholly empty source columns are
  dropped; no all-null column is published without an explicit decision.
- **`sys_oterm`** holds the complete BERVO and UO snapshot used for the
  dataset, not only the referenced terms.
- **Provenance of each column** is kept: the source header and any
  transformation (for example a unit conversion) in the typedef's last column
  and in the comment.
- **Never silently drop, invent or "fix" a field.** Suspect values are kept
  and counted; source header errors (for example swapped latitude and
  longitude) are corrected and documented.
- **No term fits:** prefer a specific BERVO term when one exists; otherwise
  compose; otherwise propose a term to BERVO and regenerate. An approximate
  mapping is allowed only with a written caveat, and is not silently replaced
  later.
- **Uniqueness:** every column must map to a unique combination of term and
  qualifiers.
- **Staged CSVs contain commas and JSON**; readers must use quote `"` and
  escape `"`.

## Table set

| Table | Purpose |
| --- | --- |
| data table(s) | the long-form array |
| `ddt_ndarray` | one row per array: name, description, type term, shape, dimension and variable terms, `ddt_ndarray_metadata`, lifecycle |
| `sys_ddt_typedef` | one row per data column (15 columns: array id, column name, data type, scalar type, foreign key, comment, unit term id and name, dimension number and term, variable number and term, source description) |
| `sys_oterm` | ontology snapshot |
| `sdt_*`, `sys_typedef` | static object tables and their column definitions (WFSFA only) |

## How the two projects differ

| Aspect | WFSFA | CHESS |
| --- | --- | --- |
| Namespace | Iceberg `bervodata.watershed_sfa_soil_moisture` (plus a Delta mirror) | Delta `bervodata_chess` |
| Table names | `ddt_`, `sdt_`, `sys_` prefixes; static tables with foreign keys | bare `<study>_<table>` names; no static tables, no foreign keys |
| Qualifiers | none; one term per column | "BERVO combination" text in the typedef comment: `Main concept, Qualifier = value, ...`; only the main concept has a term id |
| Column names | hand-written: BERVO label plus unit label; `is_` booleans; link columns named for the target | derived `<dimension prefix>_<combination>_<unit label>`, lower case, `Context = ...` dropped; many later columns hand-named |
| Column comments | JSON with description, term and unit CURIEs, foreign key | JSON with the combination and unit label, no CURIEs |
| `berdl_column_data_type` / `scalar_type` | physical type / logical type | role (dimension variable or variable) / physical type |
| `ddt_ndarray` lists | comma-separated strings | JSON arrays |
| Constants | on `sdt_dataset` rows | moved to `ddt_ndarray_metadata` as `["Label <BERVO:id>", value]` |
| Booleans | `BOOLEAN`, `is_...` | strings typed "Binary" |
| QC flags | location codes rewritten as a method description | kept as a string variable with a "Quality control flag" term |
| Last typedef column | `original_csv_string` | `original_description` |

A reader cannot yet use one rule for both databases. New BERVO projects should
follow the WFSFA conventions (prefixes, static tables with foreign keys,
CURIEs in comments) and the CHESS practice of moving constants to array
metadata, unless the user decides otherwise.

## Column names

No hard length limit in either project. The guidance in
`berdl-representation.md` ("Column names") applies: keep what distinguishes
columns and what changes the meaning, drop what is constant, redundant or
explanatory. Additional BERVO-specific practice: the full UO unit label is
appended, not an abbreviation; dots are not allowed in names (Spark reads them
as nested fields); a dimension prefix is not repeated when the name already
starts with it.

## Known inconsistencies (not yet resolved; do not copy)

- CHESS uses BERVO identifiers that were later renumbered (the LAI terms
  around `BERVO:8000532`-`8000536`); it has not been regenerated.
- Two CHESS LAI columns lost their term and unit through a duplicate row in
  the mapping file.
- CHESS labels `UO:0010002` "millisiemens per meter"; in UO it is
  "millisiemens".
- Volumetric water content is a ratio in WFSFA and a percentage in CHESS.
- Statistics are composed both ways in CHESS (measurement-first and
  statistic-first). The rule in this skill is statistic first.
- Three notations for "no term" in CHESS mapping files (`suggested`,
  `not added`, a `proposed_bervo_term` column).
- No documented rule in either project for when to compose versus add a term;
  use `microtypes-and-contextons.md`.

Project-specific procedures: the import skill in
`/scratch/jmc/bioepic-benchmark-datasets/skills/` and the scripts in
`/scratch/jmc/chess/scripts/`.
