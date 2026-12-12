# Import Packages and Builders

A package is one reviewable, loadable unit: everything needed to add one
dataset (or one correction) to CORAL, plus the evidence that it is right.

## Layout

```
coral_import/<topic>_<YYYYMMDD>/
  README.md               what it adds and why; counts; decisions; what was left out; what is not yet loaded
  json/                   one file per brick
  static/                 <Type>_additions_<tag>.tsv, one per static type added
  process/                process_<type>_<topic>_<YYYYMMDD>.tsv
  check/                  <brick>.json.check: validator output for every brick
  reports/                build_summary.json (counts, ontology directory used, file hashes), mapping tables, notes
  files_to_import.txt     every file to be staged on the CORAL host, one per line, relative to the package
  import_to_coral.py      the load, one `toolx.` call per line, in the order to run them
```

- The date in the folder and file names is the build date (`YYYYMMDD`). Every
  generated static and process TSV carries it.
- `import_to_coral.py` contains only `toolx.` calls and comments. Its first
  comment lines state the prerequisites (ontology updates, other packages).
- A package that depends on another names it in the README and the import
  script; if two packages must load in an interleaved order, one of them
  carries a combined import script.
- Source files, or a durable pointer to them, are kept beside the package
  (`coral_import/<topic>_source/`) with where and when they were obtained.
- An ontology change is a separate package (`ontology-terms.md`).
- Older packages in this repository do not all have this layout; new ones do.

## The builder

Each package is produced by a script in `tools/`
(`build_<topic>_coral_import.py`) so it can be rebuilt and audited.

A builder:

1. reads the source files, checking their structure (headers, row counts,
   expected labels) and failing loudly if they differ from what it was written
   for;
2. reads a current CORAL export for the names it will link to (strains,
   samples, locations, protocols) and fails if a link does not resolve or a
   new name already exists;
3. builds the objects with `scripts/coral_build_lib.py`;
4. writes the package with `Package`, which validates every brick;
5. refuses to overwrite an existing package directory;
6. prints a summary computed from what it wrote.

The module docstring says what the source is, what each brick holds, and what
was not taken and why.

Minimal builder:

```python
import sys; sys.path.insert(0, "skills/coral-data-modeling/scripts")
import coral_build_lib as cb

ont = cb.Ontology()                       # or cb.Ontology("/path/to/staged") for terms not installed yet
pkg = cb.Package("coral_import/topic_20270101", ont)
b = cb.brick(ont, "lab_what_where_2027", "Description that stands alone.", "Chemical Measurement",
             array_context=[...], dims=[...], variables=[...])
path = pkg.write_brick(b)
pkg.write_process("process_assay_geochemistry_topic_20270101.tsv",
                  [dict(process="Assay Geochemistry", person="...", campaign="...", protocol="...",
                        date_start="2027-01-01", date_end="2027-01-01",
                        input_objects=["Sample: ..."], output_objects=[f"Generic: {b['name']}"])])
pkg.finish(import_lines=[f"toolx.upload_brick('{path.name}')",
                         "toolx.upload_process('Assay Geochemistry', 'process_assay_geochemistry_topic_20270101.tsv')"],
           readme="# ...")
```

Existing builders in `tools/` are worked examples. Many of them import shared
helpers from `tools/build_sso_batch_ab_coral_import.py`; new builders should
use `coral_build_lib.py`. To add more data to an existing family of bricks
(for example the high-throughput growth plates), reuse that family's exporter
so the new bricks have the same structure.

## Load order and calls

`import_to_coral.py` lists, in this order unless a dependency forces another:

```python
toolx.update_core('Protocol_<what>_<date>.tsv', 'Protocol')    # static records, in dependency order
toolx.upload_brick('<brick>.json')                             # bricks
toolx.upload_process('<Process type name>', 'process_<type>_<what>_<date>.tsv')   # processes
```

File names are bare: the loader reads them from the hub's import directory.
`files_to_import.txt` is written in the same order (static, bricks,
processes). A review states this order in two or three lines; the loading
procedure itself is `update-coral`.

## Library behaviour worth knowing

- `Package(dir, ont)` replaces a directory left by a build that failed before
  `finish()`; it refuses to overwrite a finished package.
- `write_static` checks the header and required values against the typedef.
  Name the file `<Type>_<what>_<date>.tsv`; the type is read from the name.
- `coral_names("Strain")` returns the unique names of a static type in the
  newest CORAL export, and `coral_names("ddt_ndarray")` the brick names. Use
  them to fail the build on a link that does not resolve or a new name that
  already exists. The export is as old as the last sync; say so in the README.
- Settings (`CORAL_ONTOLOGIES`, `CORAL_TYPEDEF`, optional `CORAL_EXPORT`) are
  read from the environment, else from the `.env` of the repository the skill
  lives in. Nothing needs to be sourced.
- A draft built outside the repository: import the library by its absolute
  path (`sys.path.insert(0, "<repository>/skills/coral-data-modeling/scripts")`).
- `stage_ontologies.sh` copies about 250 MB (ChEBI is needed by the
  validator); it leaves out NCBI Taxonomy and GO unless `STAGE_ALL=1`.

## Environment

- Python: any Python 3.10+ with `openpyxl` for spreadsheets. In this project:
  `/h/jmc/src/BERIL-research-observatory/.venv-berdl/bin/python`.
- Validator: `scripts/check_generic.sh` (needs a Java 17+ JDK and CORAL's
  compiled generics classes; see the script header for the environment
  variables and their defaults).
- Ontologies: the directory in `$CORAL_ONTOLOGIES` (repository `.env`),
  installed at `/home/coral/prod/data_import/ontologies/`.
- Static type definitions: the file in `$CORAL_TYPEDEF` (repository `.env`).
- Current CORAL contents: the newest
  `sync-coral-to-berdl/exports/sync-*/coral_export/static_tsv/<Type>.tsv`
  (one TSV per static type, including `Process.tsv`), and
  `berdl_upload/data/ddt_ndarray.tsv` for bricks. These are as of that sync;
  re-poll CORAL before loading.

## Naming

- Bricks: lower case with underscores, `<lab>_<what>_<where or campaign>_<year>`,
  version suffix `_v2` for a corrected brick. Families of per-plate or
  per-instrument bricks are named systematically
  (`<date>_<strain>_<source>_<id>`), with lower-case or title-case components.
- Protocols: lower case with hyphens, `<lab or author>-<year>-<method>`.
- Static objects: see `static-objects.md`.
