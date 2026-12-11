# Processes and Provenance

A process is an edge in the provenance graph: it takes input objects and
produces output objects, and records who did it, when, under which campaign
and by which protocol. See `philosophy.md` (Principle 2).

## Rules

- **One real step, one process.** Sampling, filtering, sequencing, assembly,
  binning, an assay, a computation. Do not merge steps to save records, and do
  not invent steps that did not happen.
- **Every new object needs a producing process**, and every brick must be the
  output of a process whose inputs reach a core object.
- **Inputs are what the step consumed.** A fit computed from growth curves
  takes the growth-curve bricks as input, not the strains. An assay performed
  on strains takes the strains.
- **Outputs of one process share a method and a moment.** All bins of one
  binning run are outputs of one Binning process; a second binning of the same
  assembly is a second process.
- **Person** is who did the work (or the lab); **campaign** is the project or
  field campaign and is required; **protocol** names a Protocol record that
  describes the method; **dates** are the real dates and are left empty when
  the source gives none. Never substitute a publication or upload date for a
  run date without saying so.
- **Process type** comes from the process ontology. If no type fits, propose
  one (see `ontology-terms.md`); do not stretch a near miss.
- **Derived values keep their lineage.** When data in a brick were computed
  from other bricks, model the computation as a process ("Computation") from
  those bricks.

## Process TSV format

Columns: `process`, `person`, `campaign`, `protocol`, `date_start`,
`date_end`, `input_objects`, `output_objects`.

- Ontology values are written `Label <CURIE>`.
- Objects are written with the loader's type prefix and the object's unique
  name: `Strain: FW104-10B01`, `Sample: ...`, `Generic: <brick name>`.
  Several objects are separated by commas.
- Validate every referenced name against the package and against a current
  CORAL export before delivery.

## Lifecycle

Bricks are immutable once loaded. A substantive correction is a new brick plus
an "Update Data" process from the old brick to the new one; a retraction is a
"Withdraw Data" process. The Lakehouse shows only current bricks.

The one exception is a name-only correction (spelling, capitalisation, a
systematic rename) where no data value changes: with the user's approval the
record is corrected in place, with a backup and a full list shown first. See
`static-objects.md`.

## Checks

- No object is the output of two conflicting processes.
- Person and campaign on a process agree with the brick's array context.
- A corrected brick's lab is still discoverable (on the original version's
  process and in the metadata row).
- After a load, re-poll CORAL and confirm each process resolved its inputs and
  outputs.
