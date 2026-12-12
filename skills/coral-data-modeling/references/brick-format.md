# Brick JSON Format

A brick (CORAL "generic ndarray") is one JSON file. This is the format CORAL's
`toolx.upload_brick` reads and `scripts/check_generic.sh` validates. Build it
with `scripts/coral_build_lib.py`, which writes exactly this.

## Annotated example

Two strains by three molecules, two data variables. Built and validated with
the library (see its docstring for the code).

```json
{
 "name": "example_lab_nitrogen_species_strains_2027.hndarray",
 "description": "Example Lab concentrations of nitrate, dioxygen and nitrite in cultures of two strains ...",
 "data_type": {"term_name": "Chemical Measurement", "oterm_ref": "DA:0000005", "oterm_name": "Chemical Measurement"},

 "array_context": [
  {"value_type": {"term_name": "data variables type", "oterm_ref": "ME:0000293", "oterm_name": "data variables type"},
   "value": {"scalar_type": "oterm_ref", "oterm_ref": "DA:0000005", "string_value": "Chemical Measurement"}},
  {"value_type": {"term_name": "ENIGMA Campaign", "oterm_ref": "ENIGMA:0000002", "oterm_name": "ENIGMA Campaign"},
   "value": {"scalar_type": "oterm_ref", "oterm_ref": "ENIGMA:0000004", "string_value": "ENIGMA Microbial Isolation Characterization"}},
  {"value_type": {"term_name": "comment", "oterm_ref": "ME:0000011", "oterm_name": "comment"},
   "value": {"scalar_type": "string", "string_value": "Source: ..."}}
 ],

 "n_dimensions": 2,
 "dim_context": [
  {"data_type": {"term_name": "strain", "oterm_ref": "ME:0000042", "oterm_name": "strain"},
   "size": 2,
   "typed_values": [
    {"value_type": {"term_name": "strain ID", "oterm_ref": "ME:0000044", "oterm_name": "strain ID"},
     "values": {"scalar_type": "object_ref",
                "object_refs": ["FW104-10B01", "FW300-N2E2"],
                "string_values": ["FW104-10B01", "FW300-N2E2"]}}
   ]},
  {"data_type": {"term_name": "molecule", "oterm_ref": "ME:0000027", "oterm_name": "molecule"},
   "size": 3,
   "typed_values": [
    {"value_type": {"term_name": "molecule from list", "oterm_ref": "ME:0000381", "oterm_name": "molecule from list"},
     "values": {"scalar_type": "oterm_ref",
                "oterm_refs": ["CHEBI:17632", "CHEBI:15379", "CHEBI:16301"],
                "string_values": ["nitrate", "dioxygen", "nitrite"]}}
   ]}
 ],

 "typed_values": [
  {"value_type": {"term_name": "concentration", "oterm_ref": "ME:0000129", "oterm_name": "concentration"},
   "value_units": {"term_name": "millimolar", "oterm_ref": "UO:0000063", "oterm_name": "millimolar"},
   "values": {"scalar_type": "float", "float_values": [1.5, 0.2, null, 2.5, 0.1, 0.05]}},
  {"value_type": {"term_name": "below", "oterm_ref": "ME:0000363", "oterm_name": "below"},
   "value_context": [
    {"value_type": {"term_name": "relative", "oterm_ref": "ME:0000020", "oterm_name": "relative"},
     "value": {"scalar_type": "string", "string_value": "detection limit"}}],
   "values": {"scalar_type": "boolean", "boolean_values": [0, 0, 1, 0, 0, 0]}}
 ]
}
```

## Field by field

| Field | Meaning |
| --- | --- |
| `name` | unique brick name plus a suffix: `.hndarray` when there is more than one data variable, `.ndarray` when there is one. The name is how processes refer to the brick (`Generic: <name with suffix>`) |
| `description` | one or two sentences that stand alone; it becomes the Lakehouse table comment |
| `data_type` | the brick's data category, a term from the data type ontology (`DA:`) |
| `array_context` | scalar contextons for the whole brick |
| `n_dimensions`, `dim_context` | one entry per dimension, in order |
| `dim_context[].data_type` | the dimension type: a term that is valid as a dimension |
| `dim_context[].size` | number of positions along the dimension |
| `dim_context[].typed_values` | the dimension variables: each an array of length `size` |
| `typed_values` | the data variables: each an array of length = product of the dimension sizes |

A term is always the triple `term_name`, `oterm_ref`, `oterm_name`, with the
name exactly as in the current ontology file.

### Contextons

- **Array of values** (dimension variable or data variable): `value_type`,
  `values`, optional `value_units`, optional `value_context`.
- **Scalar** (array context, or an entry in `value_context`): `value_type`,
  `value`, optional `value_units`.

`values` / `value` hold a `scalar_type` and the data:

| `scalar_type` | Array field | Scalar field | Notes |
| --- | --- | --- | --- |
| `float` | `float_values` | `float_value` | needs `value_units` |
| `int` | `int_values` | `int_value` | needs `value_units` (for example `count unit`) |
| `string` | `string_values` | `string_value` | |
| `boolean` | `boolean_values` | `boolean_value` | written as 1 and 0 |
| `object_ref` | `object_refs` + `string_values` | | the object's unique name in both lists |
| `oterm_ref` | `oterm_refs` + `string_values` | `oterm_ref` + `string_value` | CURIE, and the label (for arrays: the source's own label for that term) |

Missing values are JSON `null`. Never a fake term or string such as `none`.

### Order of values

Each data variable is flattened in row-major order: the **last dimension
varies fastest**. In the example, the six concentrations are (strain 1 x
molecules 1-3), then (strain 2 x molecules 1-3).

### Several data variables

When `typed_values` has more than one entry, the brick is heterogeneous:

- the name ends `.hndarray`;
- `array_context` carries exactly one `data variables type` property whose
  value is the brick's own `data_type` term. CORAL uses it to add the leading
  variable axis on export; without it the validator may still pass but values
  can be lost;
- after loading, the exported shape is `[V, D1, ..., Dn]` for `V` variables.
  Check it.

A single-variable brick may instead write `typed_values` as one object (as the
high-throughput growth bricks do); the validator accepts both.

### Choosing the terms

- **Data type**: by what most of the brick's data are. For example amplicon
  or OTU count bricks are `Taxonomic Abundance`; bricks that assign taxa to
  sequences are `Taxonomic Assignment`; a brick holding both takes the type of
  the majority, usually abundance. List candidates with
  `scripts/find_term.py --in data_type_ontology <word>`.
- **Dimension type**: a term usable as a dimension (`find_term.py` prints
  "usable as"). Its variables must be usable as dimension variables.
- **Data variables**: usable as data variables; in a brick with several
  variables they must also be usable as dimension variables.
- **Units**: one of the term's permitted units or a child of its unit class.
- **Context**: terms usable as properties.

See `microtypes-and-contextons.md` for how to compose them and
`ontology-terms.md` for finding and verifying terms.

## Validating

```
scripts/check_generic.sh brick.json                      # against the installed ontologies
scripts/stage_ontologies.sh /path/staged <update>/production
scripts/check_generic.sh --ontologies /path/staged brick.json    # against terms not installed yet
```

A brick is valid only if its `.check` output ends with `Generic is OK!`. The
validator checks term validity, roles, units, value-set membership, lengths
against the shape, and that the brick references at least one object ("no data
islands"). It does not check that referenced objects exist, that values are
right, or that a heterogeneous brick will export losslessly; check those
separately.
