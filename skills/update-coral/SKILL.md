---
name: update-coral
description: Load a reviewed import package into the live CORAL instance through its JupyterHub (stage files, install ontology updates on both hosts, run toolx imports in order, record every action, verify), and make approved in-place corrections. Use only after a package built with `coral-data-modeling` has been reviewed and the user has explicitly approved this specific change. Every action here changes shared data.
---

# Update CORAL

This skill changes the authoritative CORAL database. It follows
`coral-data-modeling` (which builds and reviews packages) and precedes
`sync-coral-to-berdl` (which publishes CORAL to the Lakehouse).

## Before anything

- **Explicit approval for this specific change, every time.** Approval of a
  design, or of an earlier load, does not carry over. Copying files to the hub
  counts as a change. Read-only probes do not.
- Show what will be loaded: static records, processes and bricks, grouped; the
  ontology terms to install; the order of steps.
- Never print, log or copy tokens or passwords. Tokens are read from the
  repository `.env` by the scripts.
- Every action on the hub is recorded in the notebook
  `upload_new_data_claude.ipynb` (the scripts append to it). Never edit the
  user's own `upload_new_data.ipynb`.

## Hosts and directories

- The hub is `coral-enigma` (JupyterHub user session). Its
  `/home/coral/prod` is **not** the same directory as on the workstation;
  only home directories are shared.
- Import files go to `/home/coral/prod/data_import/data/` on the hub (static
  TSVs, process TSVs, brick JSON, by bare file name).
- Ontology files go to `/home/coral/prod/data_import/ontologies/` on **both**
  the workstation (the validator reads it) and the hub (toolx reads it).
- Stored brick files are in `/home/coral/prod/data_store/` on the hub.
- The hub's login shell is tcsh: wrap remote commands in `bash -c '...'`, or
  copy a script over and run it.

## Scripts

In `scripts/` (they read the hub token from the repository `.env`):

| Script | Use |
| --- | --- |
| `run_import.py <import_script> <log> "<title>" "<staging note>"` | runs each `toolx.` line of an import script in a fresh session kernel, stops at the first error, appends cells and output to the record notebook |
| `run_long.py "<statement>" "<title>" "<note>"` | runs one long statement in a kernel thread and polls; for loads that outlast a request; use `exec(open(path).read(), {})` to run a script file |
| `coral_kernel.py <script.py>` | read-only probes in a throwaway kernel; import `DataProvider` and `toolx` before `services` |
| `hub_notebook.py` | appends markdown and code cells to the record notebook |

## Loading a package

1. **Compare before staging.** Confirm the hub's current state is what the
   package was built against (ontology file hashes on both hosts equal the
   package baseline; names the package adds do not already exist).
2. **Ontology updates first**, if any: keep the installed files beside the new
   ones (`*.pre_<topic>_<date>`), install on the workstation and copy to the
   hub, verify hashes on both, then `toolx.upload_ontologies()`. The reload
   prints three known harmless "cannot index term" errors for UBERON terms
   bundled in another ontology; the runner reports them as an error, so verify
   by querying the term collection for the new terms.
   A **new ontology file** additionally needs an entry in the hub's upload
   configuration (back it up first), the validator's file list, and the sync's
   prefix map.
3. **Stage** every file listed in the package's `files_to_import.txt`.
4. **Import in dependency order**: static records
   (`toolx.update_core(file, type)`), then bricks (`toolx.upload_brick`), then
   processes (`toolx.upload_process(type, file)`), unless a brick or process
   depends on another brick, in which case follow the package's import script.
5. **Verify**: re-poll CORAL for names, counts, foreign keys and process links;
   download the loaded bricks and compare shapes and sampled values with the
   package; record the assigned brick identifiers in the package README.
6. **Report** what was loaded and anything that failed. Then, with the user's
   go-ahead, run `sync-coral-to-berdl`.

## In-place corrections

Only for changes that alter no data value (a name's spelling, capitalisation or
systematic form), and only with the user's approval of the full list. Real data
corrections get a new brick and an Update Data process instead.

1. Preflight every record; save the records and back up affected brick files
   outside the data store.
2. Rename with guarded writes that keep identifiers. A static object's name
   also lives in the name index (`SYS_ObjectTypeID`: `upk_id`), in process
   inputs and outputs, and in stored brick files that hold it by name
   (current and superseded bricks alike).
3. Compare checksums before and after; reload every affected brick through
   CORAL; download and check the changed objects, bricks and tables.
4. Tell the sync to re-download, re-convert and reload those bricks and
   tables, because their identifiers did not change.
5. Keep the backups until the user says to remove them.

Worked example: `coral_import/taxon_spelling_20261125/`.

## Things that have gone wrong

- A plain copy onto a symlink in a staging directory wrote through to the
  installed ontology. Stage with `cp --remove-destination`, and never point a
  staging directory at installed files.
- A probe's summary line failed after all writes had succeeded; verify state
  with a separate read-only probe before re-running anything.
- Renaming a static object without updating the name index makes later process
  uploads fail to resolve it.
- A check that searched for its own command line never finished; wait on a
  file or a process identifier, not on a pattern that matches the waiter.

## Logging

Add an entry to the repository's `AGENT_LOG.md` for every load: package,
objects and brick identifiers, ontology changes, verification results, and the
sync run that followed.
