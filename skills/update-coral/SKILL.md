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
  host counts as a change. Read-only probes do not.
- Show what will be loaded: static records, processes and bricks, grouped; the
  ontology terms to install; the order of steps.
- Never print, log or copy tokens or passwords. The scripts read the hub token
  from the repository `.env`.
- Every change on the hub is recorded in the notebook
  `upload_new_data_claude.ipynb`. Never edit the user's own
  `upload_new_data.ipynb`.
- A reported error is never "expected" until its text has been read and the
  result verified. Stop, read, verify, then decide.

## Environment

- Python with the `websocket-client` package. In this project:
  `/h/jmc/src/BERIL-research-observatory/.venv-berdl/bin/python` (the system
  Python lacks it).
- Settings (hub address, user, `.env` path, notebook name) and their defaults
  are in `scripts/hubconf.py`; override with environment variables elsewhere.
- Hosts in this project: the workstation where packages are built; the hub
  host, reached by ssh as `coral-enigma.jmcnet` for file copies. The two have
  **different** `/home/coral/prod` directories; only home directories are
  shared. The hub's login shell is tcsh: wrap remote commands in
  `bash -c '...'` or copy a script over and run it.

| What | Where |
| --- | --- |
| Import files (static TSVs, process TSVs, brick JSON, by bare file name) | hub: `/home/coral/prod/data_import/data/` |
| Ontology files | workstation **and** hub: `/home/coral/prod/data_import/ontologies/` (the validator reads the first, toolx the second) |
| Registration of ontology files for upload | hub: `/home/coral/prod/modules/var/upload_config.json` |
| Stored brick files | hub: `/home/coral/prod/data_store/` |

## Scripts

| Script | Use |
| --- | --- |
| `run_import.py <import script> <log file> "<title>" "<staging note>"` | runs each `toolx.` line in a fresh session kernel; **stops at the first cell that raises or prints a failure**; records cells and output; exit status 1 if it stopped |
| `run_long.py "<code>" "<title>" "<note>"` | runs code in a kernel thread and polls; for loads that outlast a request, for `toolx.upload_ontologies()`, and for approved correction scripts (`exec(open(path).read(), {})`); records it; exit status 0 ok, 1 raised, 3 timed out |
| `coral_kernel.py <script.py>` | **read-only probes only**; not recorded; refuses code that looks like a change |
| `hub_notebook.py`, `hubconf.py` | record notebook and settings (used by the others) |

## Loading a package

1. **Compare before staging.** The package must match what it was built
   against:
   - ontology files on both hosts have the checksums of the update's
     `baseline/` (`md5sum` locally; `ssh <hub> "bash -c 'md5sum <file>'"`);
   - names the package adds do not exist yet, and names it links to do
     (read-only probe, or a fresh export).
2. **Ontology update first**, if the package needs one:
   - keep the installed files beside the new ones as
     `<file>.pre_<topic>_<date>` on both hosts;
   - `install -m 0644` the `production/` files on the workstation and `scp`
     them to the hub; confirm all three checksums agree;
   - reload with `run_long.py "toolx.upload_ontologies()" ...`. Its output
     normally contains three "cannot index term" lines for UBERON terms that
     another ontology bundles. Read the output: any other error line is a real
     failure;
   - verify with a probe that each new term is in the `OTerm` collection with
     the expected name, parent and usage flags.
   A **new ontology file** additionally needs an entry in the hub's
   `upload_config.json` (back it up first), the validator's file list
   (`coral-data-modeling/scripts/CheckGenericDir.java`), and the sync's prefix
   map; a term whose label CORAL exports as `null` means the CORAL service
   must be restarted to rebuild its index.
3. **Stage** every file listed in the package's `files_to_import.txt` with
   `scp` to the hub's import directory, and compare checksums.
4. **Import** with `run_import.py` and the package's `import_to_coral.py`.
   The order inside that script is: static records
   (`toolx.update_core(file, type)`), then bricks (`toolx.upload_brick(file)`),
   then processes (`toolx.upload_process(type, file)`), except where a process
   or brick depends on another brick.
5. **Verify**: re-poll CORAL for names, counts, foreign keys and process
   links; download the loaded bricks and compare shapes and sampled values
   with the package (a brick with several variables must export a leading
   variable axis); record the assigned brick identifiers in the package README.
6. **Report** what was loaded and anything that failed. Then, with the user's
   go-ahead, run `sync-coral-to-berdl`.

## When a step stops

`run_import.py` stops at the first failing cell and runs nothing after it.

1. Read the failing cell's output in the log. Do not rerun anything yet.
2. Find out what exists: probe CORAL for every object the cells before and at
   the failure were meant to create (by name).
3. Decide per step:
   - a cell that completed is **not** rerun. Assume that uploading a brick
     again creates a second brick, and that uploading a process again creates
     a second process;
   - a cell that failed partway may have created some of its objects; list
     them and tell the user before doing anything about them;
   - fix the cause in the builder, rebuild the affected files, restage them.
4. Resume with an import script that contains only the steps not yet done, in
   order. Keep the original and the resumed script in the package.
5. If objects were created that should not exist, removing them is a separate
   change that needs the user's approval; a brick loaded in error is withdrawn
   through a Withdraw Data process, not deleted.
6. If `run_long.py` times out, its kernel is still running. Check it on the
   hub before any further action.

Common loader messages are explained in `coral-data-modeling`
(`references/static-objects.md`, "Diagnosing loader errors").

## In-place corrections

Only for changes that alter no data value (a name's spelling, capitalisation or
systematic form), and only with the user's approval of the full list. Real data
corrections get a new brick and an Update Data process instead.

1. Write the correction as script files in a package directory, as in
   `coral_import/taxon_spelling_20261125/` (`01_rename_...py`,
   `02_apply_brick_edits.sh`, `03_verify_bricks.py`, a name map, before and
   after checksum lists).
2. Preflight with a read-only probe: every record to be changed exists and has
   the expected current value.
3. Save the records and back up the affected stored brick files to a
   directory outside the data store.
4. Run the write script through `run_long.py` so it is recorded. Writes are
   guarded (change a record only if its current value is the expected one) and
   keep identifiers. A static object's name also lives in the name index
   (`SYS_ObjectTypeID`: `upk_id`), in process inputs and outputs, and in
   stored brick files that hold it by name, current and superseded alike.
5. Compare checksums before and after; reload every affected brick through
   CORAL; download and check the changed objects, bricks and tables.
6. The sync treats brick identifiers as unchanging, so give it the lists of
   bricks and tables to redo (`prepare_brick_tables.py --force-convert-file`,
   `select_changed_tables.py --force-reload-file`, after re-downloading those
   bricks).
7. Keep the backups until the user says to remove them.

## Things that have gone wrong

- A plain copy onto a symlink in a staging directory wrote through to the
  installed ontology. Stage copies, never links.
- The import runner used to stop only on the word "Error" and missed the
  loaders' printed failures. It now matches them, but read the log anyway.
- A script's summary line failed after all its writes had succeeded; verify
  state with a separate probe before rerunning anything.
- Renaming a static object without updating the name index makes later process
  uploads fail to resolve it.
- A wait loop that searched for its own command line never finished; wait on a
  file or a process identifier.

## Logging

Add a dated section to the repository's `AGENT_LOG.md` for every load:
package, objects and brick identifiers, ontology changes, verification
results, and the sync run that followed.
