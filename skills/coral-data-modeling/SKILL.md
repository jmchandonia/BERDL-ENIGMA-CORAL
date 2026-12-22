---
name: coral-data-modeling
description: Model scientific data in the CORAL paradigm (static core objects, processes as provenance, dynamic N-dimensional data bricks described by contextons built from ontology microtypes) and decide how that model is represented in the BERDL Lakehouse. Use when designing, building or reviewing CORAL generic ndarray (brick) JSON, static-object import TSVs, process TSVs, new ontology terms, naming conventions (for example metagenome assemblies, bins and MAGs), or CORAL-style BERVO tabular datasets for projects with no CORAL instance. This skill produces reviewed packages only; loading them into CORAL is `update-coral`, and publishing CORAL to the Lakehouse is `sync-coral-to-berdl`.
---

# CORAL Data Modeling

This skill covers the *design* half of the work: deciding what is an object, a
process, a brick or a piece of context; choosing microtypes and units; naming
things; building and validating an import package; and predicting how the
result will look as Lakehouse tables. It never changes CORAL or the Lakehouse.

Three layers, three skills:

1. **coral-data-modeling** (this skill): model, build, validate, present for review.
2. **update-coral**: stage files, install ontologies, run the import on the
   CORAL hub, verify. Requires the user's explicit OK for every change.
3. **sync-coral-to-berdl**: export CORAL and publish changed tables to `enigma.coral`.

Domain recipes (`update-enigma-isolates`, `update-fitprivate`) call the three
layers in order for one data family.

## How this skill is meant to be used

Modelling is a conversation, not an automated pipeline. The references record
what has been decided; they do not, and are not meant to, settle every case.
The expected rhythm is:

1. Read the source and the references, and decide what the rules do decide.
2. When a choice is not covered, or two rules pull apart, **stop and discuss
   it with the user before building on it**. Say what the question is, show
   the options with a concrete example from the data at hand (the column name,
   the brick shape, the term it would produce), and give a recommendation
   with its reason. Check how existing bricks in CORAL handled the same thing
   and say what you found.
3. Ask early and in small batches. A design sketch with three questions is
   better than a finished package built on three guesses. A draft may be built
   to make the questions concrete, but mark every guess as a guess.
4. Act on the answer, and record it: a decision that will apply again goes
   into the relevant reference file (general rule) or `domains/<project>.md`
   (project rule), in the same piece of work.
5. Questions only the data's owner can answer (what a label means, which
   samples, which method) go to the user as questions for that person; do not
   answer them by inference.

Questions that come up in most packages and have no standing answer; expect
to raise them:

- the unit and scale of a normalised or relative value;
- how to lay out a dose or treatment series, and where a compound goes when
  it is the same for the whole brick;
- whether to store raw values, the published derived values, or both;
- how to express a yes/no call;
- what to do with things that are not objects in the database (reference
  organisms, plasmids, control wells);
- which process type and brick data type fit when none is exact;
- which campaign, and whether to credit the lab or the person;
- whether a new term is warranted or existing ones compose.

## What to read

| When | Read |
| --- | --- |
| Always, once per session | `references/philosophy.md` |
| Choosing or composing terms for any variable, dimension or context | `references/microtypes-and-contextons.md` |
| Looking up a term, or no existing term fits | `references/ontology-terms.md` |
| Writing a brick: the JSON format and the validator | `references/brick-format.md` |
| Deciding a brick's shape and contents | `references/ndarrays.md` |
| Sample, Strain, Assembly ... records; naming; renaming | `references/static-objects.md` |
| Process TSVs and provenance | `references/processes.md` |
| Package layout, builders, environment | `references/packages.md` |
| Before presenting any brick, and whenever a table, column or comment would change | `references/berdl-representation.md` |
| Before presenting a package to the user | `references/review-checklist.md` |
| ENIGMA data (sample names, depths, campaigns, data families) | `references/domains/enigma.md` |
| Metagenome assemblies, bin sets, bins, MAGs | `references/domains/metagenomes.md` |
| A project with no CORAL instance (BERVO vocabulary, tables only) | `references/bervo-tabular.md` |

The philosophy comes from the CORAL paper (Novichkov, Chandonia and Arkin,
GigaScience 2022), kept in the repository under `docs/coral_paper/` (PDFs and
markdown conversions). Consult it for definitions; do not copy it here.

## Scripts

In `scripts/`:

| Script | Use |
| --- | --- |
| `find_term.py` | look up ontology terms: exact name, where usable, units, parents; next free identifier |
| `coral_build_lib.py` | build bricks, static TSVs, process TSVs and the package layout from a builder script |
| `check_generic.sh` | validate brick JSON with CORAL's validator, against installed or staged ontologies |
| `stage_ontologies.sh` | make a staged copy of the ontologies with not-yet-installed terms laid over it |

Environment and defaults are in `references/packages.md` and each script's
header.

## Workflow

1. **Understand the source.** Read the data and its documentation. Establish
   what was measured, on what, by whom, when and how. Write down every question
   the source cannot answer; ask the user or the lab, do not guess.
   Read the header rows of **every sheet** of every workbook (and every table in
   a document, every member of an archive): column names, units and lab labels
   say what a file holds. Workbooks often carry different data on later sheets,
   and compilations carry data filed under another lab's or another topic's
   folder. Do not decide what a file contains, or whether CORAL already has it,
   from its folder, its name or its first sheet. Comparing values against CORAL
   is a secondary check for "is this exact data loaded"; it fails on unit
   conversions, rounding and reformatting, so a non-match is not evidence that
   data are new and a match is not evidence that a sheet is understood.
2. **Find the backbone.** Identify the static objects the data attaches to and
   whether they already exist (`references/packages.md`, "Environment").
   Every brick must reach a core object, directly or through another brick.
3. **Choose the shape.** Dimensions from what varies; constants in array
   context; measured values as data variables.
4. **Describe every part with contextons.** Look up every term
   (`scripts/find_term.py`). Compose from existing microtypes first; propose a
   new term only when composition would be ambiguous or unsearchable.
5. **Predict the Lakehouse table**: rows, column names, join keys, comments.
6. **Build with a script** in `tools/` using `scripts/coral_build_lib.py`, so
   the package is reproducible; the library validates every brick.
7. **Check** the package against the source and against CORAL's current
   contents (below).
8. **Present for review** following the checklist. Group objects that are
   essentially the same. State what was left out and why.
9. **Hand over** to `update-coral` only after the user approves.
10. **Log** what was done in the repository's `AGENT_LOG.md`, as a dated
    section, in the same turn as the commit.

## Standing rules

- Review first. Nothing reaches CORAL or the Lakehouse without the user's
  explicit approval of that specific change.
- Never invent identifiers, samples, dates or units. Null means "not available".
- Real-world join keys only (object names, ontology terms, position, time).
  Never join on free text such as a description.
- Correct errors in the source only on evidence; record every correction in
  the brick's comments and the package README.
- Keep source files (or a durable pointer to them) with the package.
- Every ontology identifier and label is looked up in the current ontology
  files, never written from memory.
- A case the references do not cover is discussed with the user and the
  answer then recorded; do not extend a rule silently, and do not guess.

## Checks before review

- Bricks: `scripts/check_generic.sh` passes for every JSON (the `.check` file
  ends `Generic is OK!`), against the ontologies as they will be installed. If
  the package needs terms that are not installed, validate against a staged
  copy made with `scripts/stage_ontologies.sh` (a copy, never a symlink into
  the installed directory).
- Bricks with several data variables: `data variables type` marker present.
- Static TSVs: headers equal the typedef field names; required values
  present; foreign keys resolve by unique name; no assigned identifiers.
- Process TSVs: every referenced object exists in the package or in CORAL;
  bricks are named with their suffix (`Generic: <name>.ndarray`).
- New names do not already exist in CORAL.
- Values in the built files spot-checked against the source; counts in the
  README computed from the built files.

## Worked examples

Builders in the repository's `tools/` directory (`build_*_coral_import.py`),
one per package, and the README of each package under `coral_import/`.
`references/domains/enigma.md` lists which builder illustrates which data
family.
