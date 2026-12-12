# Proposing Ontology Terms

The vocabulary is deliberately limited (`philosophy.md`). Add to it only after
trying to compose from existing microtypes
(`microtypes-and-contextons.md`, "Compose or add a term?").

## Finding and verifying terms

Every term written into a package is looked up, not remembered.

- Ontology files are in the directory named by `$CORAL_ONTOLOGIES` (repository
  `.env`); the installed copy is `/home/coral/prod/data_import/ontologies/`.
- `scripts/find_term.py <words>` searches names and synonyms in the project's
  own ontologies and prints, for each hit, the identifier, exact name, scalar
  type, where the term may be used, permitted units, parents, synonyms and
  definition. Add `--in chebi` (or `envo`, `ncbitaxon`) or `--all` for the
  large ontologies; `--children <CURIE>` lists a value set or a branch.
- **Use the name exactly as printed.** The validator rejects a label that
  differs from the ontology file.
- **Check the role.** A term can be valid as a data variable, a dimension, a
  dimension variable or a property (context); the lookup prints "usable as".
  A statistic or any variable in a multi-variable brick must be usable as a
  dimension variable.
- **Check the units.** The lookup prints `units:` (units the term accepts)
  and `unit class (children only):` (a class whose listed children are
  accepted; the class itself is rejected). Unit names come from
  `unit_standalone.obo`, the file the validator reads; `unit.obo` and `uo.obo`
  can name the same identifier differently.
- **List a small ontology** when a search word is a guess:
  `find_term.py --list data_type_ontology` (brick data types),
  `--list process_ontology` (process types), `--list enigma_specific_ontology`
  (campaigns, labs, people).
- **Value sets.** A term whose scalar type is an ontology term takes values
  from the branch named in its `ORef:` xref (`find_term.py --children`).
- **Data type** of a brick: a term from the data type ontology
  (`find_term.py --in data_type_ontology <word>`). **Process type**: the
  process ontology. **Campaigns, labs, people**: the project ontology.
- Re-verify every identifier and label when a package is rebuilt after an
  ontology change.

## Before proposing

1. Search the installed ontologies by name and synonym, including the unit
   ontology and ChEBI. Search for the concept, not only the source's wording.
2. List the nearest existing terms and say why each does not fit.
3. Show where the new term would sit: its parent, its siblings, and that it
   does not collide with any of them.

## What a proposal contains

- Name: short, specific, lower case unless a proper noun; no units in it.
- Parent term.
- Scalar type (number, text, boolean, ontology term, object link).
- Permitted units, or a unit parent class.
- Where it may be used: data variable, dimension, dimension variable,
  property (context). A term used as a statistic or as a variable in a
  multi-variable brick must be valid as a dimension variable.
- A one-sentence definition that says what goes in context.
- Synonyms people will search for (IC50, CEC).
- Links (`xref`) to related terms in community ontologies or registries.

The user decides whether a term is added. Present the proposal with its
neighbours, as in the "relative growth" review.

## Conventions

- **COMO** (`context_measurement_ontology`, prefix `ME:`) holds ENIGMA's
  microtypes. New terms take the next free identifier
  (`scripts/find_term.py --next-id ME`). Two files are kept in step: the `.obo`
  (what CORAL and the validator read) and the indented `.txt` outline of the
  same hierarchy (a term's line shows its scalar type and units; `*` marks a
  term usable as a dimension variable; `alias:` lines are synonyms). In the
  `.obo`, new `[Term]` stanzas go before the first `[Typedef]` stanza; in the
  `.txt`, under the parent's line at the parent's indent plus two spaces.
- **Value-set microtypes** declare their allowed values with
  `xref: ORef:<parent term>` (as ENIGMA Campaign does).
- **Molecules not in ChEBI** (`ME:0000365`, itself under ChEBI's "chemical
  entity") holds compounds CORAL's ChEBI lacks, so that every compound can be
  written as a term in the same column. Each such term carries the source
  spelling as an exact synonym, a CAS number as `xref: CAS:<number>` where
  known, and `xref:` links to the nearest ChEBI terms: the anhydrous compound
  for a hydrate (whose name is also added as a related synonym), and both the
  metal and the ligand for a metal complex. Use the ChEBI terms the rest of
  CORAL already uses (for metals, the atom terms used by the ICP-MS bricks).
- **Units** not in the unit ontology are COMO terms under "units not in UO"
  and also under the appropriate unit class.
- **A new ontology file** (for example a soil behaviour classification) needs
  more than the file itself: registration in the hub's upload configuration,
  the validator's file list, and the sync's prefix map. See `update-coral`.
- **Process types** live in the process ontology; **campaigns, labs and
  people** in the ENIGMA-specific ontology. A campaign is added when its data
  are added, not before.

## Packaging

An ontology change is its own small package
(`coral_import/ontology_update_<date>_<topic>/`) with `baseline/` (the files
as installed), `production/` (the files to install) and a README listing the
terms and their first use. Build and validate bricks against a staged copy of
the `production/` files. Installing is a change to CORAL and is done under
`update-coral`, with the user's approval.

## Links and the Lakehouse

A term's `xref` lines are copied to `sys_oterm_links`. The linked term has its
own row in `sys_oterm` only if some table uses it, so add the linked compound's
name as a synonym when name search matters.

## Direction: COMO, BERVO and the internal `ME:` ontology

CORAL currently uses an internal copy of the context-and-measurement ontology
with `ME:` identifiers. BERVO, used by projects without a CORAL instance, has
since gained terms and corrections that COMO lacks. The user's intended
direction (stated 2026-12-11, not yet scheduled) is to merge those BERVO
updates back into COMO and to move CORAL to the released COMO ontology in
place of the internal `ME:` one. When adding a term to either vocabulary,
check whether the other already has it, use the same name and definition, and
note the counterpart, so the eventual merge is mechanical.

## Writing the term into the files

A proposal is a pair of edited copies (`.obo` and `.txt`) in an
`ontology_update_<date>_<topic>/` directory beside the packages: `baseline/`
(the installed files, to detect drift), `production/` (the files to install)
and a README. Never edit the installed files.

`.obo` stanza, placed before the first `[Typedef]`:

```
[Term]
id: ME:0000529
name: relative growth
namespace: measure.ontology
property_value: data_type "float" xsd:string
property_value: is_microtype "true" xsd:boolean
property_value: is_valid_data_variable "true" xsd:boolean
property_value: is_valid_dimension "true" xsd:boolean
property_value: is_valid_dimension_variable "true" xsd:boolean
property_value: is_valid_property "true" xsd:boolean
property_value: valid_units_parent "UO:0000190" xsd:string
def: "Growth of a culture under a test condition, expressed relative to ..." []
synonym: "growth relative to control" EXACT []
is_a: ME:0000078 ! growth parameter
```

- `data_type`: `float`, `int`, `string`, `boolean`, `oterm_ref` or
  `object_ref`.
- Include only the `is_valid_...` lines that are true.
- `valid_units` lists accepted units; `valid_units_parent` a class whose
  children are accepted. Omit both for a term without units.
- A value set: `xref: ORef:<CURIE of the branch>`. A link to a static object:
  `xref: Ref:<type term>.<Type>.<field>`.

`.txt` outline line, indented two spaces under its parent:

```
      *relative growth (float, ratio)
        alias: growth relative to control
```

| Marker | Meaning |
| --- | --- |
| `*` before the name | usable as a dimension and a dimension variable |
| `*-` | dimension variable only |
| `+` before the name | microtype usable as a property (context) |
| `-` before all other markers | hidden |
| name ending in `:` | its own children are its value set |
| `(type, unit)` | scalar type, then a unit or unit class by name; a class means "its children" |
| `+` before a unit class | the class itself is accepted as well as its children |
| `alias:` line below | synonym |

After editing, confirm the new stanza with `find_term.py --ontologies
<production directory>` and validate the bricks against a staged copy.
