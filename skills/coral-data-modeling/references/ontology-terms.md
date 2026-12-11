# Proposing Ontology Terms

The vocabulary is deliberately limited (`philosophy.md`). Add to it only after
trying to compose from existing microtypes
(`microtypes-and-contextons.md`, "Compose or add a term?").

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
  microtypes. New terms take the next free identifier. Both the `.obo` and the
  `.txt` source are updated; new terms go before the `[Typedef]` section of
  the `.obo`.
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
