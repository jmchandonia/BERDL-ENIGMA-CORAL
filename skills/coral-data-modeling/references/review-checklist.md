# Presenting a Package for Review

The user reviews every brick and static object before anything is loaded.
Present a package so that the review is quick and nothing is hidden.

## Order

1. One or two sentences: what the package adds and what is not loaded yet.
2. **Static objects**, by type: count, and the records themselves when few;
   grouped when they are essentially the same (list the names, state the
   pattern once).
3. **Processes**: type, person, campaign, protocol, dates, inputs to outputs.
4. **Bricks**: one description per distinct structure. Bricks that differ only
   in strain, sample, plate or date are one group with a table of the members.
5. **What the source showed** that the user should know: discrepancies,
   corrections made, things that could not be determined.
6. **What was left out** and why.
7. **Open choices**, each with a recommendation.
8. What loading would do, in a few lines (ontology terms to install, then
   static records, bricks, processes: `packages.md`, "Load order and calls"),
   and the question.

## For each brick structure

- Name, data type, shape.
- Array context (campaign, lab, instrument, publication, comments in brief).
- Each dimension: its type and every contexton (microtype, context, unit,
  how many are null, an example value).
- Each data variable: microtype, context, unit, range or counts, nulls.
- The predicted Lakehouse column names when they are long or unusual.

## Checks to have done before presenting

- Validator passes for every brick, against the ontology as it will be
  installed.
- Values spot-checked against the source, in the built files.
- Every object link resolves to an existing or same-package object.
- Every compound, taxon, unit and category that could be a term is a term.
- No derivable columns; no constants repeated on every row; no free-text keys.
- Depths are below ground surface with both reference ends stated; timestamps
  carry their offset.
- Source defects found (damaged cells, mislabelled headers, duplicates,
  shifted columns) are listed with what was done about each.
- Counts in the summary were computed from the built files, not from memory.

## Wording

- Say "samples", not "bottles".
- State what was verified and how, and what was not.
- A pairing or identification that rests on inference is labelled with its
  basis and strength in the brick's comment as well as in the review.
- End with the specific action being requested.
