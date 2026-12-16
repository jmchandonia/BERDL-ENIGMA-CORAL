---
name: sync-coral-to-berdl
description: Export CORAL data into a BERDL-ready local package and sync changed tables into the KBase BERDL Lakehouse using the supported BERDL ingest workflow. Use when updating the canonical Iceberg enigma.coral tables from CORAL typedef/static tables or dynamic data bricks, especially when comments and relationship metadata must be preserved.
---

# Sync CORAL To BERDL

Use this skill to prepare and run a CORAL-to-BERDL sync. It reuses the CORAL
export framework from `/h/jmc/src/CORAL/convert/spark-minio/`, but routes
upload and table creation through BERDL ingest instead of the legacy manual
MinIO copy plus notebook paste workflow.

The canonical target is the Iceberg namespace `enigma.coral`, written through
KBase's supported `data_lakehouse_ingest` package. The legacy Delta namespace
`enigma_coral` was retired in October 2026: the BERDL Spark cluster rejects
`USING delta` table creation and the MCP API no longer lists the schema, so
run the driver with `--skip-delta-compat` (Iceberg only). The dual-write code
path remains available only for a cluster that still accepts Delta.

## Related skills

Design rules live in `coral-data-modeling`: which brick context becomes a
column, how column names are kept short, join keys, comments, and the rule that
table or column changes are never silent (`references/berdl-representation.md`
there). This skill implements them. Loading data into CORAL itself is
`update-coral`.

## The EDR file mirror is a separate sync

This skill syncs CORAL's **tables** to `enigma.coral`. The **files** those
tables link to (reads, assemblies, bins, genomes, images) reach the Lakehouse
by a different route: `sync_berdl.sh`, in the root of the ENIGMA Data
Repository on dipa (`/data/edr/sync_berdl.sh`). Neither sync runs the other.

- **What it does**: mirrors the EDR directory on dipa (dipa, not niya) to BERDL
  object storage at
  `cdm-lake/tenant-general-warehouse/enigma/datasets/enigma-data-repository`.
  That path is the `enigma-data-repository/` prefix this skill rewrites CORAL's
  repository links to (`scripts/repository_paths.py`), so a link in a table
  resolves only after the file mirror has carried the file.
- **How**: `rclone` through a SOCKS tunnel to the KBase login host, with the
  storage credentials read from the user's MinIO client configuration (never
  printed or copied). Four stages: regular files under 100 MiB; valid file
  symlinks, copied as their targets; regular files of 100 MiB and more; then
  deletion of objects whose source file no longer exists or is now excluded.
- **Guards**: comparison is by size only; the delete stage refuses to remove
  more than `MAX_DELETE` objects (default 2,000) and writes the list to
  `LOG_DIR/edr_delete_removed_files.txt`. `--delete-dry-run` lists without
  deleting, `--no-delete` skips the stage, `--start-at pass1|pass1b|pass2|pass3`
  resumes, `--screen` runs detached.
- **Not mirrored**: scripts ending `.sh`, `local_apps/`, `tools/`, `tmp/`,
  `raw_sequencing_archive_files/`, `genomes_from*/`, `kbase_genome_downloads/`,
  `kbase_analysis_output/`, `external_genome_processing/`, `assets/`,
  `KnowledgeGraph`, `y12_weather_restricted/`, editor backups.
- **Order**: the two syncs do not have to wait for each other. Links in the
  tables may be unresolved for a while (before the file mirror has carried a
  new file, or after it has deleted a moved one); that temporary inconsistency
  is accepted (user, 2026-12-16). A move or rename in the EDR shows up in the
  mirror as new uploads plus deletions of the old paths, so run
  `--delete-dry-run` first after any reorganisation and check the count against
  what was moved. Running it is the user's decision, like any Lakehouse change.

## Preparing a run

`scripts/sync_prep.sh <previous completed run directory>` (run from the
repository root) does everything up to review: static export, brick download
and conversion, lifecycle classification, live table inventory
(`scripts/list_live_tables.py`) and changed-table selection, and prints the
counts and lists to check. `FORCE_BRICKS` and `FORCE_TABLES` name files
listing bricks and tables to redo after an in-place correction in CORAL. Then
run the pipeline command above on the run directory it printed.

## Guardrails

- Do not run the actual CORAL export until the user confirms the working disk.
- Default runtime work directory: `sync-coral-to-berdl/exports/<run_id>/`.
- Keep generated TSV/CSV/manifest output out of git.
- Include an unambiguous creation date in every generated CORAL correction or
  addition filename, including static-type TSVs and process TSVs. Use
  `YYYYMMDD` in this workflow, for example
  `Community_additions_20260724.tsv`.
- Never drop Lakehouse tables just because they disappeared from the current CORAL export; report removals for review.
- Obsolete brick tables are the exception: after explicit CORAL lifecycle
  provenance or reviewed lifecycle inference identifies a brick as withdrawn or
  superseded, exclude its `ddt_brick...` data table from ingest and generate a
  reviewed Lakehouse drop plan if the table already exists.
- Reload a table only when its data/schema changed, it transitioned from
  lifecycle-obsolete to current, it is missing from the live namespace, or an
  explicit import-strategy migration affects it. Apply comment-only changes as
  metadata updates without rewriting table data.
- Before each import, inventory the canonical Iceberg namespace and
  automatically backfill any enabled table absent from `enigma.coral`. This
  makes the first Iceberg migration and an interrupted backfill resumable while
  keeping routine Delta writes restricted to `ingest/changed_tables.txt`.
- Treat a successful Iceberg write as mandatory. A successful compatibility
  Delta write must never mask an Iceberg failure. Record per-table status for
  both providers and verify provider identity, row counts, and comments in each.
- Every staged TSV is written by Python `csv` with minimal quoting, so every
  reader of it, including the supported ingest `defaults.tsv` options, must
  use quote `"`, escape `"`, and `multiLine` true. Reading with quoting
  disabled stores literal quote characters and splits multi-line fields into
  extra rows; the verifier fails on any string value wrapped in quotes.
- Use BERDL ingest structured `schema` entries for column comments. Generate manual `ALTER TABLE` SQL only when comment validation shows BERDL ingest did not apply a required comment, or for table-level comments not supported by ingest.
- Expand array-level context into brick columns only when the context term has
  an unambiguous foreign-key mapping in `sys_ddt_typedef` and links the brick to
  an object; campaign and personnel context are never expanded. Keep comments,
  instrumentation, measurements, and other non-foreign-key context only in
  `ddt_ndarray_metadata`.
- Normalize legacy ENIGMA repository URLs and filesystem paths to
  `enigma-data-repository/...` in every BERDL-ready static, system, and dynamic
  brick TSV. Reused immutable artifacts must already contain this normalization;
  when the normalization or another import algorithm changes, force a scoped
  rebuild and reload of every affected brick table.
- Apply any importer-side source-value correction only through an exact
  brick-ID, column-name, and complete-value mapping. Never use prefix or
  substring matching, and report every changed cell. Use this only for a known,
  bounded representation defect such as capitalization; prefer a superseding
  CORAL brick for substantive data corrections.
- Never change a declared foreign-key target type in the BERDL importer to make
  values pass validation. When CORAL declares the wrong object type, require a
  corrected superseding brick and update-data provenance in CORAL.
- `sdt_image.link` is not CORAL's `/images/<name>`: the sync looks each Image up in the EDR
  images manifest (`dipa:/data/edr/images/manifest.tsv`, override with `EDR_IMAGES_MANIFEST`)
  and writes `enigma-data-repository/images/<lab>_<subject>_<technique>/<name>`. A CORAL Image
  without a manifest row, or a manifest row without a file, fails the build; add the file and
  its manifest row (and run the EDR `sync_berdl.sh`) before syncing.
- Static/system table schemas map CORAL `int` to `BIGINT` (CORAL ints are
  unbounded; `sdt_image.size_byte` holds multi-gigabyte image stacks) and the
  brick converter infers `long` for integer columns beyond 32 bits.
- CORAL's CSV export omits data cells that are null, so a dimension entry whose
  every value is null is absent from the data block. `convert_bricks.py` writes
  those entries back as rows with empty value columns (an unmeasured sample,
  date, taxonomic rank, molecule...), so a brick table keeps the brick's shape
  and `value IS NULL` means "not measured". The one exception: when a
  `replicate series <ME:0000005>` dimension `r` and another dimension `d` exist
  such that no exported cell has the entry's (d, r) index pair, that replicate
  was never run and no row is written (ASV count tables carry rows only for
  performed replicates; AODC raw bricks only for counted microscope fields).
- A term value exported by CORAL as `null <CURIE>` means the CORAL service's
  in-memory ontology index predates the term's ontology file (it is rebuilt only
  at service start). `convert_bricks.extract_values` replaces such names from the
  staged OBO term map; a new ontology file also needs the hub's
  `upload_config.json`, `CheckGenericProduction.java`, `CANONICAL_ONTOLOGY_BY_PREFIX`
  and `FULL_INCLUDE_ONTOLOGIES` in `coral_metadata.py`, and a CORAL service restart.
- `convert_bricks.is_compatible_type_conversion` keeps a CORAL `string` variable
  as a string column when its values look boolean (`yes`/`no`, `0`/`1`): Spark
  cannot cast those into a BooleanType column. Numeric-looking string variables
  are still narrowed to integer/double (thousands of loaded comment/description
  columns rely on it); a statistic used as a primary data-variable term in a
  heterogeneous brick needs `is_valid_dimension_variable` in COMO.
- Build `sys_oterm` from terms referenced by static/system data, schemas, and
  ontology-ID columns in brick TSVs. Emit each CURIE exactly once, preferring
  its native ontology over copies bundled in imported or stub OBO modules.
  Materialize referenced OBO `alt_id` values with canonical term metadata so
  legacy secondary CURIEs remain valid foreign-key targets.

## Workflow

For a prepared run package, prefer the stable end-to-end driver:

```bash
/h/jmc/src/BERIL-research-observatory/.venv-berdl/bin/python \
  skills/sync-coral-to-berdl/scripts/run_sync_pipeline.py \
  --run-dir sync-coral-to-berdl/exports/<run_id> \
  --prefer-env-file --skip-delta-compat --resume
```

Pass `--prefer-env-file` so the token in the repository `.env` overrides a
stale `KBASE_AUTH_TOKEN` exported by the login shell. The driver loads the repository `.env`, normalizes `KB_AUTH_TOKEN` to
`KBASE_AUTH_TOKEN`, checks/starts the local BERDL proxy path, provisions the
remote Spark session when a live stage remains, imports only changed tables,
backfills canonical Iceberg tables that are missing, verifies both providers'
row counts and comments, runs scoped foreign-key checks against Iceberg, publishes
schema references, and refreshes the installed skill. It records every stage
in `reports/sync_pipeline_<run_id>.json`; `--resume` skips stages already marked
passed. Use `--plan-only` for a local, no-write/no-network preflight.

Obsolete Lakehouse table drops are off unless `--apply-obsolete-drops` is
passed. The user's standing instruction for `enigma.coral` is to pass it on
every sync, after looking at the generated obsolete-table list
(`ingest/live_obsolete_tables.txt`); say what will be dropped before running. Do not replace this stable command with a run-specific compound shell
command or require the user to source `.env` manually.

1. **Preflight**
   - Confirm the target tenant/dataset and the canonical Iceberg namespace
     `enigma.coral` (the Delta namespace `enigma_coral` is retired; only a
     run without `--skip-delta-compat` would still target it).
   - Check available disk space before export.
   - Confirm `.env` has `CORAL_TYPEDEF` and `CORAL_ONTOLOGIES`; these are
     the canonical sources for static table schemas/comments and `sys_oterm`.
   - Confirm `KBASE_AUTH_TOKEN`, BERDL ingest prerequisites, and MinIO configuration using the `berdl-ingest` skill workflow.

2. **Export CORAL locally**
   - Use the CORAL scripts as source material:
     - `download_typedef_tsvs.py` for system/static typedef TSV export.
     - `to_spark.py` for schema/comment derivation patterns.
     - `convert_bricks.py` for brick conversion and DDT metadata.
     - `convert_to_berdl_loader.py` for existing BERDL config/comment mapping ideas.
   - Write raw CORAL exports under `<work_dir>/coral_export/`, not inside the skill directory.
   - Always re-export system/static types because records may be added, changed,
     or deleted between runs.
   - Treat an existing brick ID as immutable. Fetch the current brick catalog,
     reuse prior raw CSVs only for IDs still in that catalog, and download full
     brick data only for newly added IDs. Detect brick replacement or withdrawal
     from current Process provenance rather than by expecting an existing brick
     payload to change.

3. **Classify brick lifecycle**
   - After all bricks are downloaded, classify current and obsolete bricks from
     explicit CORAL `withdraw data` and `update data` process provenance.
   - Infer missing `update data` relationships only for brick families with
     clear version/date naming progressions and no existing explicit lifecycle
     provenance.
   - Treat single-letter date suffixes such as `240314b` as corrected versions
     of that date, and recognize embedded version tokens such as
     `_v2_ASV_count`.
   - For HTCP growth bricks 215-343, infer updates to later RELOADS data when
     row overlap supports replacement; infer withdrawals for the remaining
     accepted obsolete HTCP bricks.
   - Write candidate inferred updates to `process_update_data_<run_id>.tsv`
     for CORAL import/review only when at least one row is present.
   - Write candidate inferred withdrawals to
     `process_withdraw_data_<run_id>.tsv` for CORAL import/review only when at
     least one row is present.
   - If any non-empty `process_*_<run_id>.tsv` file is generated, stop the sync
     before BERDL ingest. Tell the user to import the generated process file(s)
     into CORAL, then rerun the CORAL export so the updated `Process` table is
     used for lifecycle classification.
   - Keep obsolete bricks in `ddt_ndarray` with `withdrawn_date` and
     `superceded_by_ddt_ndarray_id` where known, but do not expose obsolete
     bricks as BERDL `ddt_brick...` tables.

4. **Build the ingest package**
   - Keep raw server output under `coral_export/static_tsv/` and `coral_export/brick_csv/`.
   - Put BERDL-ready table files under `berdl_upload/data/`, brick schemas under `berdl_upload/schema/`, and intermediate sidecars under `metadata/brick_sidecars/`.
   - Put source metadata files to upload under `berdl_upload/source/`:
     `source/data/typedef.json`, `source/ontologies/*.obo`, and
     `source/upload_manifest.json`.
   - Scan only `*_sys_oterm_id` columns when collecting brick-valued ontology
     references so large bricks without ontology values are skipped after their
     header. Deduplicate selected ontology terms by CURIE before writing
     `sys_oterm`, using deterministic native-ontology precedence.
   - Put reports directly under `reports/` and generated metadata directly under `metadata/`.
   - Produce BERDL ingest config with structured per-column schema maps, not `schema_sql`, so ingest applies column comments.
   - Materialize foreign-key-valued array context that links a brick to an
     object (Location, Strain, a carbon-source term) as a constant column in the
     brick TSV, with the same foreign-key comment and a corresponding
     `sys_ddt_typedef` variable row. Never materialize ENIGMA Campaign or ENIGMA
     Labs and Personnel context (user decision 2026-11-10): they describe the
     whole brick, are recorded on the producing process, and stay in
     `ddt_ndarray_metadata`; `expand_array_context_foreign_keys` removes such
     columns and their derived typedef rows from reused brick tables, but keeps
     them where a brick declares them as a real dimension variable or variable. Reconcile those three artifacts
     independently so reruns restore derived typedef rows even when the brick
     column already exists. Report and skip ambiguous mappings.
   - Regenerate `sys_process_input` and `sys_process_output` from the current
     normalized `sys_process` arrays on every run. Emit one process-object link
     per row, use explicit FK columns for every CORAL static object type, and
     map every `Brick-*` reference to `ddt_ndarray_id` in both directions.
   - Use `scripts/download_coral_bricks.py` with the prior complete run to fetch
     the current catalog, copy immutable prior brick CSVs for IDs still present,
     and download only newly added brick IDs.
   - Use `scripts/prepare_brick_tables.py` when a prior complete run is
     available. It hard-links converted artifacts for reused immutable brick
     inputs with complete sidecars and converts every new brick. Atomic
     derived-column rewrites break the current-run link without mutating the
     prior baseline. After a converter algorithm change, pass
     `--force-convert-file <brick IDs>` to convert the affected bricks again;
     their changed table hashes then select them for reload.
   - Keep bounded importer-side source-value corrections keyed by exact brick
     ID, exact column, and exact full source value. Include changed-cell counts
     in `reports/brick_preparation.json`; a broad match is a failed preflight.
   - Treat a wrong CORAL relationship type as source metadata corruption, not a
     value-normalization case. Stop before ingest and request a superseding
     brick plus update-data process record.
   - Prefer TSV or Parquet-compatible output when CSV parsing risk is high.

5. **Detect changed tables**
   - Compute a stable hash per table from data bytes, normalized schema, column comments, table comment, and source metadata.
   - Compare against the prior sync manifest from the previous run or Lakehouse/MinIO.
   - Run `scripts/select_changed_tables.py` with both the prior manifest and
     prior ingest config to compare logical table names and lifecycle enabled
     state, classify data/schema/comment-only changes, and write
     `ingest/changed_tables.txt`.
   - When a live table inventory is available, use
     `ingest/live_obsolete_tables.txt` as the reviewed drop scope for
     `run_full_import.py --drop-table-file`. It includes newly obsolete tables
     plus cleanup left by an interrupted prior sync. Otherwise use
     `ingest/newly_obsolete_tables.txt`. Do not resubmit every historical
     obsolete table for deletion during each sync.
   - Supply `--force-reload-file` only for tables affected by an import-strategy
     change. Optionally supply a live table inventory with `--live-tables-file`
     so lifecycle-current tables missing from BERDL are restored.
   - Preserve `enabled` as the lifecycle-current flag, and select only changed
     data/schema tables for upload and import through
     `ingest/changed_tables.txt`.
   - Write `ingest/changed_tables_with_foreign_keys.txt` as the intersection of
     the reload set and tables with JSON column comments declaring
     `type: foreign_key`. Also include unchanged source tables when a reloaded
     target lost values from a referenced key column. Do not rescan unchanged
     sources when the target only gained keys. If current-versus-previous
     target-key comparison is unavailable or fails, include affected sources
     conservatively.
   - Treat comment-only changes as a comment sync path, avoiding unnecessary data upload.

6. **Run BERDL ingest**
   - Follow the `berdl-ingest` skill for infrastructure, upload, supported
     Iceberg ingest, and row-count verification.
   - Invoke the installed `data_lakehouse_ingest` package for the canonical
     `enigma.coral` table. The supported importer owns namespace creation,
     governed schema application, Iceberg `writeTo(...).createOrReplace()`, and
     table/column comment application.
   - Only when `--skip-delta-compat` is not passed (retired path): after each
     successful canonical write, write the same staged TSV and governed schema
     to `enigma_coral` as Delta compatibility.
     Keep the compatibility implementation isolated so it can be removed when
     KBase deprecates Delta.
   - Use the generated config and metadata files from this skill.
   - Pass `--table-file ingest/changed_tables.txt` to `run_full_import.py` so
     changed tables are rewritten in both providers. The importer also detects
     and stages any enabled table absent from canonical Iceberg, without adding
     those backfill-only tables to the Delta rewrite set. Lifecycle-disabled
     brick tables remain the reviewed obsolete-drop set.
   - Pass `--drop-table-file ingest/live_obsolete_tables.txt` when live
     inventory was supplied, or `ingest/newly_obsolete_tables.txt` otherwise,
     so only reviewed obsolete brick tables that require a drop are submitted.
   - Prefer `spark_connect_remote` when installed. The sync scripts must also
     support standard PySpark Connect with the authenticated BERDL remote URI so
     an unavailable private wrapper package does not block an otherwise valid
     connection.

7. **Validate comments**
   - Inspect the supported ingest `table_comment_report` and
     `column_comments_report` for the Iceberg write.
   - Run read-back verification for `enigma.coral` with expected provider
     `iceberg` (and, only on the retired dual-write path, for `enigma_coral`
     with expected provider `delta`).
   - For Iceberg, union the changed-table list with the import report's
     automatically backfilled table list so every first-migration table gets
     row-count and comment read-back validation.
   - Read table schema metadata back from Spark for every table reloaded or
     metadata-updated in this run. Require a non-empty table comment and a
     non-empty comment for every column, compare configured values with
     read-back values, and fail on missing or mismatched metadata.
   - Trust the prior completed verification for unchanged tables. Run a full
     namespace comment audit only when establishing a baseline or changing the
     comment/import algorithm.
   - If expected comments are missing or mismatched, apply only the required
     `ALTER TABLE ... ALTER COLUMN ... COMMENT` statements after comparing
     current metadata. Apply this repair to every enabled table that has
     structured schema comments in the current reload/comment-update set.
   - Apply table-level comments separately if the target Lakehouse supports them and they are required.

8. **Validate foreign keys when triggered**
   - If `ingest/changed_tables_with_foreign_keys.txt` is non-empty, invoke the
     `check-berdl-foreign-keys` skill after all selected tables are loaded.
   - Pass the full-import report so FK-bearing tables added by automatic
     Iceberg backfill are included in the canonical relationship audit.
   - Fail the sync verification on orphaned non-null values, duplicate target
     keys, missing target tables/columns, malformed declarations, or
     incompatible source/target types.
   - Do not recheck unchanged, unrelated tables and do not run a full namespace
     foreign-key audit during routine syncs.

9. **Report**
   - Write a sync report listing updated, skipped, comment-only, failed, and removed-from-export tables.
   - Include row counts, hashes, comment validation status, and any parser workarounds used.
   - Keep the pipeline stage report as the authoritative resumability record;
     never infer completion from a terminal session or process lifetime.

10. **Publish schema updates**
   - Whenever the sync adds or drops Lakehouse tables, regenerate the
     repository `schema/` reference files from the completed sync package.
   - Copy the updated schema references into every dependent skill that vendors
     the ENIGMA CORAL schema, including `berdl-mcp` and
     `enigma-berdl-query`.
   - Run `scripts/publish_schema_references.py` after BERDL read-back
     verification. It regenerates repository schema markdown, refreshes both
     dependent skills, and fails if copied files differ. Pass
     `--installed-skills-root ~/.codex/skills` to refresh installed copies in
     the same checked operation.
   - Take schema row counts from `manifests/current.json` and read only the
     configured sample rows from data files. Never rescan complete brick tables
     while generating schema markdown.
   - Commit and push the sync workflow changes plus schema reference updates to
     GitHub after BERDL verification.

## References

- For the exact staged flow, read `references/workflow.md`.
- For manifest fields and hash inputs, read `references/manifest_schema.md`.
- For BERDL ingest comment behavior and fallback policy, read `references/comment_contract.md`.
- For CSV/TSV parser risk handling, read `references/csv_import_pitfalls.md`.
- For current/obsolete brick classification and inferred update provenance, read `references/brick_lifecycle.md`.
