# CORAL Static-Object Import TSVs

## Source of truth

Use the current CORAL typedef, preferably from the live CORAL application or a
fresh `sys_typedef` export. Determine for each property:

- `field_name`: literal header accepted by the entity loader;
- required/optional status;
- primary-key and unique-key status;
- foreign-key target type and target unique property;
- scalar/list type and validator constraints.

Do not derive import headers from BERDL table columns, `cdm_column_name`,
generated schema names, or an older package.

## Addition contract

For a new object TSV:

1. Omit an auto-assigned primary-key `id`.
2. Include every required non-PK property.
3. Use each property's exact `field_name` as the header.
4. For FKs, write the target object's stable unique name, not its assigned ID.
5. Include optional properties only when the current loader accepts their
   missing-value representation.
6. Validate exact headers and every required cell before delivery.
7. Resolve all FK values against previously imported or same-package objects.

## Where the definitions are

The static types and their fields are defined in the typedef file named by
`$CORAL_TYPEDEF` in the repository `.env` (a JSON file with `static_types` and
`system_types`; each type lists its fields with `name`, scalar type,
`required`, `PK`, `UPK`, `FK`, units and constraints). Read it at the start of
every package; do not rely on a remembered header list. Worked header examples
for ENIGMA are in `domains/enigma.md`.

## Preflight

- Header list exactly equals the approved typedef-field list.
- No undeclared property appears.
- Every required non-PK cell is nonblank and is not `null`/`nan`.
- Names follow the project's naming rules (for ENIGMA samples, `domains/enigma.md`).
- Unique-name columns have no duplicates within the TSV or collisions with
  unintended live objects.
- Every FK value resolves by target unique name.
- Assigned-ID patterns such as `Gene0000001` do not appear in staged additions
  or brick references.
- Static files import in dependency order; after each phase, re-poll CORAL and
  verify counts, names, and FKs before loading dependent bricks.

## Diagnosing loader errors

- `undeclared property`: the header is not a typedef `field_name`.
- `required property ... absent`: a required header is missing or was supplied
  under an alias.
- `KeyError` naming a property: the loader expected that literal typedef field
  for unique-key lookup or validation.

Do not address these by adding both alias variants. Replace the wrong header
with the current typedef field name and rerun the full preflight.

## Naming

- An object's unique name is its join key everywhere (CORAL, process files,
  bricks, Lakehouse). Names are systematic and derived from real things: a
  sample name, a strain name, a date. Arbitrary sequencing-library or bench
  codes are not names; keep them as searchable attributes.
- Derived objects carry the name of what they derive from, extended with a
  short, ordered suffix (isolate genome versions `<strain>.<n>`; metagenome
  assemblies, bin sets, bins, MAGs and MAG genomes as in
  `domains/metagenomes.md`).
- No spaces in names that become file or directory names.
- Earlier names and external accessions are kept as attributes, not lost.

## Name-only corrections

A correction that changes no data value (spelling, capitalisation, a
systematic rename) may be made in place instead of issuing new versions, with
the user's approval each time:

1. Show the complete list of changes first.
2. Back up the affected records and stored brick files.
3. Rename the object, and every place that stores the name (the type's name
   index, process inputs and outputs, stored brick files that hold the name).
4. Verify by re-exporting: the changed objects, the bricks that reference
   them, and the downloaded tables.
5. Force the next sync to re-download, re-convert and reload the affected
   bricks and tables, since their identifiers did not change.

The mechanics are in the `update-coral` skill.

## When not to create objects

- No sample-like object when nothing was collected (instrument-only measurements).
- No Condition records for one-off treatment labels; use ontology terms.
- No object for something that is only a grouping (a bin set is a name
  component, a folder and a process, not an object type).
- A campaign, lab or person term is added to the ontology when its data
  arrive, not in advance.

## Names in the source that are not in CORAL

Never create an object, or link to a near match, to make a row fit.

1. Look for the same object under another name: case and separators
   (`FW305_37` / `FW305-37`), the source's own identifier columns (accession
   numbers, earlier names), and the isolate spreadsheet for strains.
2. If it is still unmatched, **hold those rows out of the draft**, list them
   in the README and the review with everything the source says about them,
   and ask. State how many of the source's rows the draft therefore holds.
3. Adding the object (a new Strain, Sample ...) is a separate decision for the
   user, and usually belongs to the recipe for that object type.

The same applies to a block of source data that is internally inconsistent
and cannot be resolved on evidence: leave the block out, describe the defect
with examples, and ask.
