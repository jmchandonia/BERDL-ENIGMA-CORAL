---
name: coral-data-modeling
description: Model scientific data in the CORAL paradigm (static core objects, processes as provenance, dynamic N-dimensional data bricks described by contextons built from ontology microtypes) and decide how that model is represented in the BERDL Lakehouse. Use when designing, building or reviewing CORAL generic ndarray JSON, static-object import TSVs, process TSVs, new ontology terms, naming conventions (for example metagenome assemblies, bins and MAGs), or CORAL-style BERVO tabular datasets for non-ENIGMA projects. This skill produces reviewed packages only; loading them into CORAL is `update-coral`, and publishing CORAL to the Lakehouse is `sync-coral-to-berdl`.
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

## Read first

| When | Read |
| --- | --- |
| Always, once per session | `references/philosophy.md` |
| Choosing or composing terms for any variable, dimension or context | `references/microtypes-and-contextons.md` |
| Building or reviewing a brick | `references/ndarrays.md` |
| Building or reviewing Sample, Strain, Assembly ... records, or renaming them | `references/static-objects.md` |
| Writing process TSVs or deciding provenance | `references/processes.md` |
| No existing term fits | `references/ontology-terms.md` |
| Before presenting any brick, and whenever a table or column would change | `references/berdl-representation.md` |
| Before presenting a package to the user | `references/review-checklist.md` |
| A project with no CORAL instance (BERVO vocabulary, tables only) | `references/bervo-tabular.md` |
| Metagenome assemblies, bin sets, bins, MAGs | `references/domains/metagenomes.md` |

The philosophy comes from the CORAL paper (Novichkov, Chandonia and Arkin,
GigaScience 2022). A markdown conversion is in the repository at
`docs/coral_paper/giac089.md`; consult it for definitions, do not copy it here.

## Workflow

1. **Understand the source.** Read the data and its documentation. Establish
   what was measured, on what, by whom, when and how. Write down every question
   the source cannot answer; ask the user or the lab, do not guess.
2. **Find the backbone.** Identify the static objects the data attaches to
   (Location, Sample, Community, Strain, Reads, Assembly, Genome ...) and
   whether they already exist. Every brick must reach a core object, directly
   or through another brick.
3. **Choose the shape.** Decide dimensions from what varies; put constants in
   array context; decide which values are measured variables.
4. **Describe every part with contextons.** Primary microtype, qualifying
   context, unit. Compose from existing microtypes first; propose a new term
   only when composition would be ambiguous or unsearchable.
5. **Predict the Lakehouse table.** Column names, join keys, comments.
6. **Build with a script** in `tools/` so the package is reproducible, and
   validate (`CheckGeneric` for bricks, typedef comparison for static TSVs,
   name resolution for foreign keys and processes).
7. **Present for review** following the checklist. Group objects that are
   essentially the same. State what was left out and why.
8. **Hand over** to `update-coral` only after the user approves.
9. **Log** what was done in the repository's `AGENT_LOG.md`.

## Standing rules

- Review first. Nothing reaches CORAL or the Lakehouse without the user's
  explicit approval of that specific change.
- Never invent identifiers, samples, dates or units. Null means "not available".
- Real-world join keys only (object names, ontology terms, depth, time). Never
  join on free text such as a description.
- Correct errors in the source only on evidence; record every correction in
  the brick's comments and the package README.
- Keep source files (or a durable pointer to them) with the package.
- Ontology labels must match the current ontology files exactly.

## Validation

- Bricks: `gov.lbl.enigma.app.CheckGeneric` on every JSON, overwriting stale
  `.check` files. When a package needs terms that are not installed yet, check
  against a *staged copy* of the ontology (never a symlink into the installed
  ontology directory).
- Heterogeneous bricks: `data variables type` marker present; exported shape
  begins with the number of measured variables.
- Static TSVs: headers equal the typedef `field_name`s; required values
  present; foreign keys resolve by unique name.
- Process TSVs: every referenced object name exists in the package or in CORAL.
- Spot-check values in the built package against the source.

## Worked examples

Builders in the repository's `tools/` directory are the worked examples, one
per package (`build_*_coral_import.py`); each package under `coral_import/`
has a README stating what was built and why. Shared helpers currently live in
`tools/build_sso_batch_ab_coral_import.py`.
