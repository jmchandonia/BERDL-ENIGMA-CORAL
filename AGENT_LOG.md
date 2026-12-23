# Agent Log

This file records the CORAL-to-BERDL work performed in this session. Runtime
exports remain under `sync-coral-to-berdl/exports/` and are intentionally not
tracked by git.

## Session History

### Initial sync and lifecycle correction

- The user requested a CORAL-to-BERDL sync after a new brick became available.
- The first lifecycle pass showed that inferred `update data` provenance could
  require a new CORAL Process record before BERDL should be changed.
- The user specified the required gate:
  - Never emit empty or header-only `process_*.tsv` files.
  - If any non-empty process import file is emitted, stop before BERDL ingest.
  - Tell the user to load the file into CORAL, then re-export CORAL so lifecycle
    classification uses the updated Process table.
- The user loaded `process_update_data_sync-20260603-112146.tsv` into CORAL.
- The sync skill was updated to use this stop-and-repoll behavior.

### Schema publication requirement

- The user required every table addition or removal to trigger regeneration of
  repository `schema/` references, propagation to dependent skills, and a push
  to GitHub.
- The dependent schema consumers in this repository are:
  - `skills/berdl-mcp/references/enigma_coral_schema.md`
  - `skills/enigma-berdl-query/references/enigma_coral_schema.md`
  - `skills/enigma-berdl-query/references/ddt_ndarray_table.md`
  - `skills/enigma-berdl-query/references/sys_ddt_typedef_table.md`

### Brick relationship questions

- The current strain-to-best-genome mapping was investigated.
- `Brick0000521` was identified as the relevant strain/genome-quality brick.
- Its genome relationship is represented by `link_context_genome`, not a
  normalized foreign-key column directly referencing `sdt_genome`.

### Comment and array-context implementation

- The user requested two sync changes before another live sync:
  1. Repair missing BERDL column comments.
  2. Materialize array-level CORAL context as a constant BERDL column only when
     the context is a foreign key to another BERDL table.
- Example requirement: array context term `ME:0000228` with object reference
  `SSO-U3` becomes a constant `sdt_location_name` column referencing
  `sdt_location.sdt_location_name`.
- Comments, instrumentation, scalar measurements, and other non-foreign-key
  context remain only in `ddt_ndarray_metadata`.

Implemented changes:

- `dry_run_tools.py`
  - Improved Spark schema comment parsing and JSON unescaping.
  - Emits structured schema entries using `column`, matching BERDL ingest.
  - Resolves array context against unambiguous foreign-key mappings aggregated
    from `sys_ddt_typedef`.
  - Adds constant context columns to brick TSVs, matching schema fields and
    `sys_ddt_typedef` rows.
  - Reports expansions, skipped context, conflicts, and mapping ambiguity.
  - Runs context expansion only after the lifecycle process-import gate.
  - Includes data, schema, comments, and combined table hashes in manifests.
- `apply_full_import_comments.py`
  - Fixed the concrete missing-comment bug: fallback column comments had been
    applied only to `ddt_ndarray` and `sys_ddt_typedef`.
  - Fallback comments now apply to every enabled table with structured schema
    comments, including static and brick tables.
- `prepare_mini_import.py`
  - Updated schema consumption from the obsolete `name` key to `column`.
- Updated `SKILL.md`, `references/workflow.md`, and
  `references/comment_contract.md` to describe the behavior.

Validation completed before live export:

- Python compilation and skill validation passed.
- `git diff --check` passed.
- Parsed 1,368 historical brick schemas containing 17,304 columns with no
  parse mismatches or blank comments.
- A rich `array_context` fixture expanded the location FK and skipped an
  instrument entry; a second run was idempotent.
- Historical `Brick0001599` expanded `sdt_location_name=SSO-U3` across 5,239
  rows and skipped four non-FK context entries.
- Historical export analysis found 405 bricks with FK-valued context and 415
  prospective columns. `Brick0000075` contains conflicting values for one
  target column and is intentionally reported/skipped.
- A fake Spark fallback test confirmed comments are now applied to static-table
  columns as well as DDT metadata columns.
- The updated repository skill was copied to the installed Codex skill and the
  two copies were verified with `diff -qr`.

### Current live sync

- The user paused brick pulling while updating CORAL.
- After the user confirmed CORAL was updated and refreshed `KBASE_AUTH_TOKEN`,
  a clean run was created at:
  `sync-coral-to-berdl/exports/sync-20260717-174244`.
- Preflight found 4.3 TB free on `/scratch`.
- The full static export completed for all 18 typedef types. Notable current
  counts include 93,091 Process rows, 223,704 OTU rows, 20,717 Reads rows, and
  6,705 Genome rows.
- CORAL reports 1,434 current bricks, compared with 1,368 files in the prior
  snapshot.
- The saved BERDL browser session was stale. `berdl-remote login` successfully
  refreshed it from the new KBase token, and a new remote kernel was created.
- The upstream brick downloader is single-threaded. After downloading 107
  current files, it was replaced with a temporary bounded four-worker runner
  that uses the same CORAL authentication and per-brick download functions,
  skips completed non-empty files, retries failures, and verifies catalog
  completeness at exit.

## Critical Process Review

### What is working well

- Runtime snapshots are isolated and reproducible rather than modifying the
  previous run in place.
- The lifecycle gate prevents inferred provenance from racing ahead of CORAL.
- Empty process files are suppressed.
- Array context expansion is deliberately limited to normalized foreign keys.
- Schema comments are structured metadata, validated after import, with a
  fallback path for every enabled table.
- Lifecycle-obsolete bricks remain represented in `ddt_ndarray` while their
  physical brick tables can be excluded or reviewed for removal.

### Gaps and improvements

1. **Changed-table detection is not actually enforced end to end.** The current
   manifest records hashes, but generated configs still enable every current
   table and mark rows `dry_run_not_compared`. Add a manifest-diff command that
   compares tables by logical table name, classifies data/schema/comment-only
   changes, and writes the exact enabled-table list consumed by import.
2. **Schema propagation is documented but not automated.** The schema generator
   writes only repository `schema/`; no script currently copies and verifies
   the references used by `berdl-mcp` and `enigma-berdl-query`. Add one publish
   command that generates, copies, checks `diff`, refreshes installed skill
   copies, and fails if any consumer remains stale.
3. **The full downloader is slow and lacks robust completion metadata.** Move
   bounded concurrency, retry/backoff, atomic temporary writes, a catalog ID
   manifest, and final non-empty-file verification into the maintained skill
   instead of relying on a temporary runner.
4. **Execution is too manual.** Export, conversion, lifecycle checking, manifest
   diff, ingest, comment verification, schema publication, and GitHub push are
   separate commands. Add a resumable orchestrator with explicit checkpoints;
   the lifecycle handoff should remain a hard stop.
5. **Credential checks can be misleading.** `berdl-remote status` checks saved
   cookies, not the newly supplied KBase token. Preflight should run token login
   when credentials changed, then status/spawn, without requiring diagnosis of
   a stale cookie failure.
6. **Schema references should come from verified BERDL state.** Generate final
   references after read-back verification of table lists, schemas, comments,
   and row counts, rather than only from the prepared local config.
7. **Lifecycle inference contains hard-coded bridges and dates.** Keep explicit
   CORAL provenance authoritative, move exceptional inference rules into a
   reviewed data file, and test them independently from export mechanics.
8. **End-to-end regression coverage is missing.** Add a small fixture containing
   a new brick, an obsolete brick, FK and non-FK array context, comment-only
   changes, and a non-empty process handoff; assert exact config, reports, and
   stop behavior.

## Current Status

- Full current CORAL export and conversion: complete (`sync-20260717-174244`).
- Lifecycle classification and process-import gate: complete; no process
  handoff TSV was generated.
- BERDL changed-table ingest and read-back verification: complete.
- Repository and dependent-skill schema publication: complete and byte-verified.
- Commit and GitHub push: pending.

### Manifest-diff enforcement added during review

- Added `select_changed_tables.py` to compare current and prior manifests by
  logical table name and classify ingest, comment-only, unchanged, added,
  lifecycle-obsolete, and removed-from-export tables.
- Added `run_full_import.py --table-file` so the generated
  `ingest/changed_tables.txt` is the explicit upload/import selection while the
  config's existing `enabled` flag retains its lifecycle meaning.
- This avoids treating unchanged disabled-for-import tables as obsolete drops,
  and keeps comment-only changes on the metadata application path.

### Incremental brick conversion added during review

- Added `prepare_brick_tables.py` to hash every current raw CORAL brick against
  the prior raw snapshot.
- Converted data, schema, and both sidecars are copied into the new run only
  when raw bytes are identical and all four prior artifacts are complete.
- Every new or changed raw brick is reconverted with the staged typedef and OBO
  files. The report records raw, converter, typedef, and ontology hashes.
- The converter's 2.4-million-term ontology maps are loaded once and reused for
  all new/changed bricks, avoiding the upstream CLI's repeated ontology parse
  for every file.
- Reused artifacts are ordinary copies rather than hard links because the
  array-context expansion intentionally rewrites current-run data and schema.

### Final comment acceptance criterion

- The user requires the completed run to prove that the missing-comment bug is
  fixed: every table must have a non-empty table comment and every column of
  every table must have a non-empty column comment.
- `verify_full_import.py` now reads metadata back for every table in the target
  namespace, reports blank table/column comments, compares configured comments
  with actual values, writes `reports/full_import_verification.json`, and fails
  the run on any missing or mismatched comment.

### One-time hydrology location-link acceptance criterion

- For this run, the user also requires explicit validation that generated
  hydrology brick tables contain normalized location links.
- After ingest, identify the hydrology bricks from current `ddt_ndarray`
  names/descriptions and the array-context expansion report, then verify for
  every corresponding BERDL table:
  - the explicit location column exists;
  - its column comment declares the intended `sdt_location` foreign key;
  - location values are populated; and
  - every distinct location value resolves to the referenced `sdt_location`
    key.
- Save a per-table report under the current run's `reports/` directory. This is
  a one-time acceptance check and is not being made a mandatory step for every
  future sync.

### One-time reload for the FK transformation change

- The user clarified that every brick whose BERDL structure changes because of
  the new array-context foreign-key behavior must be reloaded even when its raw
  CORAL CSV is unchanged.
- Change selection therefore compares post-transformation data and schema
  hashes. Adding a constant FK column changes both hashes and selects the table
  for this ingest.
- The completed current manifest will become the next baseline, so these tables
  will not be selected again unless raw input, metadata, comments, schema, or
  transformation output changes.

### Obsolete brick-table acceptance criterion

- The user reiterated that bricks made obsolete by current CORAL Process
  provenance must have their physical `ddt_brick...` tables deleted from
  BERDL, while their `ddt_ndarray` rows remain with `withdrawn_date` and/or
  `superceded_by_ddt_ndarray_id` populated.
- This behavior is already documented in the skill guardrails and lifecycle
  workflow. `run_full_import.py` drops lifecycle-disabled brick tables, and
  `verify_full_import.py` fails if an obsolete table remains or its retained
  lifecycle row lacks the required annotation.

## Completed sync-20260717-174244

- Exported all 1,434 CORAL bricks and 93,091 Process rows. Converted 66 new
  bricks and reused 1,368 byte-identical prior conversions.
- Classified 684 current and 750 obsolete bricks. No non-empty lifecycle
  process handoff file was generated. Relative to the prior package, 51 brick
  tables became obsolete and 66 new brick tables became current.
- Expanded or confirmed 464 FK-valued array-context columns across 454 bricks;
  291 currently active affected brick tables were selected for the one-time
  structure reload.
- Imported 320 initially selected tables and dropped all 750 lifecycle-disabled
  brick tables. Two transient Spark authentication failures were recovered by
  bounded reconnect and did not leave failed tables.
- Confirmed the prior missing-comment bug: fallback column comments were gated
  to only `ddt_ndarray` and `sys_ddt_typedef`. Removed that gate, changed repair
  to compare before altering, and repaired one remaining live column comment.
- Final read-back verified all 708 table comments and all 8,959 column comments
  are non-empty and exactly match the generated package. No active table is
  missing, no obsolete brick table remains, and every obsolete brick has a
  retained annotated `ddt_ndarray` row.
- One-time hydrology verification passed all 48 Brick1619-Brick1666 tables:
  237,857 rows, zero blank locations, zero orphan links, and exact FK comments
  referencing `sdt_location.sdt_location_name`.
- Found that `sys_process_input` and `sys_process_output` were previously left
  stale when `sys_process` changed. Added deterministic regeneration and
  imported 103,064 current input links plus 103,588 output links. The new
  19-column schema represents every CORAL object type and includes 753 brick
  input links that the old input schema could not encode.
- Fixed rerun idempotency so regenerated `sys_ddt_typedef` always regains the
  derived context rows even when transformed brick columns already exist.
- Fixed standalone comment/verification scripts to configure the BERDL proxy,
  and added bounded verifier reconnects for transient Spark authentication
  resets.
- Regenerated root `schema/` and refreshed repository and installed copies for
  `berdl-mcp` and `enigma-berdl-query`; all dependent files were byte-identical.

## 2026-07-20 repository-link normalization investigation

- Traced Brick1618 from the raw CORAL CSV through `prepare_brick_tables.py`
  and the upstream `convert_bricks.py` converter into the BERDL-ready TSV. The
  absolute `/auto/sahara/namib/home/gtl/enigma-data-repository/` prefix is
  preserved at every stage.
- Confirmed that the existing path rewrite is only called while normalizing
  static/system tables in `coral_metadata.py`. A duplicate rewrite in
  `prepare_mini_import.py` also covers brick data, but only in disposable mini
  validation bundles. The full brick conversion path never invokes either.
- Found 24 generated brick TSVs containing the absolute prefix. Twenty-three
  are obsolete and excluded from ingestion; Brick1618 is the sole active
  affected table and was added by `sync-20260717-174244`. Its obsolete
  predecessor Brick521 contains the same unnormalized links.
- Root cause: the normalization was implemented separately for static-table
  and mini-import workflows, while full dynamic brick conversion writes
  extracted values directly. This is a pipeline coverage bug, not a failure to
  match the Brick1618 prefix.

## 2026-07-20 Brick13 representative-sequence investigation

- Inspected published KBase Narrative `145709/1/13`, titled `Data of ENIGMA
  100 Well Survey in Ning et al 2023`. The narrative stores no KBase data
  objects but links its study files through OwnCloud and a public GitHub
  mirror.
- Located `Publication2/Data/100WSc.Rep_Seq.fasta` in the linked `iCAMP1`
  repository and compared it with Brick13 identifiers.
- The FASTA has 28,644 unique sequences, 240-254 bases long. Every FASTA ID is
  present among Brick13's 49,904 legacy OTU IDs, but 21,260 Brick13 IDs are not
  represented in this FASTA.
- Confirmed that the linked `100WSc.OTUtable.csv` contains 91 samples and
  exactly the same 28,644 OTU IDs as the FASTA. These files are therefore a
  matched, filtered study dataset rather than a complete sequence companion
  for Brick13's 212-sample by 49,904-OTU matrix.

## 2026-07-20 taxonomy-brick namespace investigation

- Compared taxonomy Bricks 11, 12, and 16. They share taxonomy column names
  but represent different Zhou datasets and identifier namespaces:
  100WS legacy OTUs, 27WS sequence-hash ASVs, and Core Pilot local OTUs.
- Their `sdt_asv_name` sets are pairwise disjoint, and there are no shared
  `(sdt_asv_name, taxonomic level, taxon)` assignments. A system selecting a
  taxonomy table from column-name compatibility alone can therefore choose a
  structurally compatible but semantically unrelated dataset.
- Recorded the intended dataset pairings: Brick11 taxonomy with Brick13
  counts; Brick12 taxonomy with Brick14 counts and Brick15 sequences; Brick16
  taxonomy with Brick17 and Brick18 counts.
- Brick12 and Brick16 have `withdrawn_date=2026-07-17` and their physical BERDL
  tables are excluded. Current discovery must filter withdrawn ndarray records
  before selecting a taxonomy brick.

## 2026-07-20 repository-link fix and Brick12/16 un-withdraw preparation

- Centralized legacy repository path rewriting in `repository_paths.py` and
  reused it from static-table normalization, mini-import preparation, and full
  brick preparation.
- Full brick preparation now normalizes TSVs after both fresh conversion and
  prior-artifact reuse, before manifest hashing. This makes unchanged raw
  Brick1618 data acquire a changed BERDL data hash on the next sync.
- Added six regression tests covering both legacy prefixes, atomic TSV
  rewriting, unchanged-byte preservation, chunk-boundary detection, fresh
  conversion, and reuse of prior converted artifacts. All tests pass.
- Validated the transformation on a copy of Brick1618: 2,815 cells were
  rewritten and no legacy repository prefixes remained.
- Traced Brick12 and Brick16 withdrawals to `Process0213633` and
  `Process0213634`, respectively. Both are single-input `Withdraw Data
  <PROCESS:0000052>` records with no outputs. No other update/withdraw process
  refers to either brick.
- Confirmed the lifecycle inference rules classify both ndarray names as
  non-versioned and will not recreate withdrawal candidates after those two
  explicit lifecycle process records are removed from CORAL.
- Refreshed the installed `sync-coral-to-berdl` skill and verified the core
  normalization files are byte-identical to the repository copy.

## 2026-07-20 ENIGMA data-asset bug report review

- Reviewed `ENIGMA_DATA.md` and `DATA_ASSETS.md` against the current
  `sync-20260717-174244` package and generated schema rather than accepting the
  July 14 census as current state.
- Confirmed several reported defects are already fixed: all 708 current tables
  and 8,959 columns passed comment verification; `ddt_brick0001481` has its
  expected FK comments; and normalized `sys_process_input` and
  `sys_process_output` contain 103,064 and 103,588 rows, respectively.
- Confirmed all 282 current bricks with a foreign-key-valued location array
  context have an explicit `sdt_location_name` column; three other current
  bricks carry the same FK as an ordinary variable. No current array-context
  location is missing its materialized column.
- Value-checked taxonomy Bricks 11, 12, and 16 against `sdt_asv`: each resolves
  100% to the parent table. Their ASV sets are mutually disjoint dataset
  namespaces, so the defect is ambiguous companion-table discovery rather than
  invalid ASV foreign keys. CORAL process co-outputs explicitly identify the
  intended sets: 11/13, 12/14/15, 16/17/18, and 1481/1482/1483.
- Identified Brick13's `sdt_sample_name` declaration as a real integrity bug:
  the values include filter labels and therefore do not directly resolve to
  `sdt_sample`, despite being advertised as a foreign key. The source model
  should split base sample object reference from filter context; the sync
  should add FK value validation so this class of error is reported.
- Recommended adding a generated, FK-commented `ddt_ndarray_companion` bridge
  from explicit co-output provenance, plus a foreign-key value-integrity report.
  Cross-tenant weather, GenomeDepot, and FitnessBrowser crosswalks should remain
  separately owned integration tables rather than CORAL-sync heuristics.

## 2026-07-20 Brick13 dimension correction

- Retracted the proposed `ddt_ndarray_companion` bridge after confirming the
  existing normalized process records already make companion bricks
  discoverable. Also recorded that `sdt_sample.timezone` has been corrected at
  the source.
- Traced all 212 first-dimension values in Brick13. Zero are exact
  `sdt_sample_name` values; all 212 are exact `sdt_community_name` values of
  type `Environmental Community`. Those communities link cleanly to 109
  distinct parent samples.
- Verified the complete provenance chain for every dimension value:
  `Sample -> Filter -> Community -> 16S Sequencing -> Reads -> Classify OTUs ->
  Brick13`. All 212 Brick13 input reads resolve to one and only one of the 212
  communities, and every community has a filtering process with a sample input.
- Concluded that Brick13's values are correct but its CORAL first-dimension
  metadata is wrong. Change it from `Environmental Sample <ME:0000100>` /
  `Environmental Sample ID <ME:0000102>` to `Community <ME:0000231>` /
  `Community ID <ME:0000233>`, matching the established Brick14 pattern. The
  next sync should consequently emit `sdt_community_name` and reload Brick13.

## 2026-07-20 Brick13 v2 CORAL import package

- Used `/scratch/jmc/field_automated_measurements` as the reference for JSON
  generation, `CheckGeneric` validation, Update Data TSVs, file manifests, and
  `toolx` upload order.
- Added `tools/build_brick13_v2_coral.py`. It starts from the current raw CORAL
  Brick13 CSV, preserves all dimension and count values, and changes only the
  name, description, and first-dimension metadata before invoking CORAL's
  `ConvertGeneric` Java class.
- Generated `coral_import/brick13_v2_20260720/` with replacement JSON
  `zhou_otu_count_100ws_v2.json`, a one-row Update Data process TSV,
  `files_to_import.txt`, `import_to_coral.py`, a validation transcript, and a
  summary report.
- The JSON name is `zhou_otu_count_100ws_v2.ndarray`; its description follows
  the hydrology convention as `Zhou Lab OTU Counts from 100 Well Survey (v2)`.
  Its SHA-256 is
  `0522cbfb271f30eec11d936063c67e30f0a70358d8f624568cac7bf7c577d8ca`.
- `CheckGeneric` passed for a 212-community by 49,904-OTU array with count-unit
  values. The process replaces `zhou_otu_count_100ws.ndarray` with
  `zhou_otu_count_100ws_v2.ndarray` under the 100 Well Survey campaign.

## 2026-07-20 prioritized ENIGMA data-gap review

- Reconciled the new P0/P1/P2 bug report with the current generated schema and
  the earlier Brick13 investigation. The current tenant has BONCAT cell-count
  bricks and active-fraction communities, but no BONCAT-seq or PMA-seq read
  assets identified by the report.
- Confirmed that the externally located `100WSc.Rep_Seq.fasta` is only a
  28,644-OTU study subset of Brick13's 49,904 OTUs. A complete representative
  set must be recovered from the original QIIME output or exact reference
  release; the partial file must not be presented as a complete companion.
- Recommended modeling field material in `sdt_sample` and derived bulk,
  active, viable, filter, treatment, incubation, and well instances in
  `sdt_community`. Sediment depth zone belongs on `sdt_sample`; BONCAT/PMA and
  size-fraction attributes belong on the derived community.
- Recommended a canonical marker-sequence registry keyed by normalized
  sequence hash plus dataset-local membership and evidence-qualified
  relationships. Exact identity, reverse-complement identity, containment,
  alignment similarity, and shared phylogenetic placement must remain distinct;
  different amplicon sequences cannot be asserted to be the same organism.
- Recommended pinning one SILVA release and SEPP reference package for 16S
  placement, while retaining GTDB for genome/MAG taxonomy. Metagenome MAG
  abundance and read-classifier abundance should remain separate evidence
  products even when exposed through a common taxonomic-abundance interface.
- Classified location columns and the full table/column comment backfill as
  resolved in the 2026-07-17 package. Timezone correction, Brick13 v2, restored
  Brick12/16 tables, and repository-link normalization remain pending the next
  CORAL-to-BERDL sync. NO3 validation, hydrograph logger-role labels, the
  enrichment/geochemistry push, FW021 alias curation, and private RB-TnSeq
  ingestion remain open workstreams.

## 2026-07-20 Brick13 representative-sequence recovery audit

- Confirmed that the public Ning OTU table is a rarefied 91-community subset:
  every sample column sums to exactly 10,800 reads. It contains the same 28,644
  identifiers as the public representative FASTA.
- Of the 21,260 Brick13 identifiers missing from that FASTA, 12,510 have no
  counts in the selected 91 communities and 8,750 have raw counts there but
  disappeared during rarefaction. The missing OTUs account for 216,527 reads
  across full Brick13; 81.4% have at most 10 reads and 91.1% at most 20 reads.
- Found no evidence that contamination explains the missing half. Brick11
  contains only 16 missing identifiers labeled `Cyanobacteria/Chloroplast`.
  Smith et al.'s documented alignment/chimera filtering applies to a separate
  26,943-OTU DBC/USEARCH product and cannot annotate Brick13 removals.
- Verified that KBase workspace 26835 has only the narrative and 222 raw-read
  objects; MG-RAST `mgp8190` and `/h/jmc/www/mg-rast` likewise provide raw or
  per-sample pipeline data, not the cross-sample QIIME representative set.
- Inspected the iCAMP repository history and found only the current 28,644-entry
  publication file. The Smith narrative's Joe Zhou original-data Drive folder
  (`0B62rJp3HQTPMbm5lamtFLTlDY1U`) and the Alm cluster folder both return HTTP
  401 and require restored sharing or authenticated access.
- Downloaded and tested the QIIME Greengenes 13_5 97% reference set. It covers
  all 4,244 missing numeric IDs, but is not a valid representative-sequence
  replacement: only 311 of 6,980 published numeric short representatives are
  exact substrings of their corresponding Greengenes references.
- Added
  `coral_import/brick13_v2_20260720/reports/brick13_representative_sequence_audit.md`
  and a missing-ID handoff TSV for recovery and validation.

## 2026-07-20 Brick13 representative-sequence brick

- Inspected the recovered root-level `rep_seq.fna`. It has 49,904 unique FASTA
  identifiers and exactly covers Brick13's 49,904 OTU IDs, with no missing or
  extra identifiers. All aligned records are 269 columns; ungapped sequences
  are 240-254 bases and contain only A, C, G, T, and N.
- Confirmed that all 28,644 records in the public Ning representative FASTA
  match the recovered file after removing alignment gaps. This resolves the
  prior gap as a publication-subset issue rather than absent source data or a
  documented contamination filter.
- Added `tools/build_brick13_repseq_coral.py`, which validates FASTA/Brick13 ID
  coverage, removes alignment gaps, orders records by Brick13's OTU dimension,
  generates a CORAL Generic JSON, runs `CheckGeneric`, and emits a validation
  summary.
- Generated `coral_import/brick13_repseq_20260720/`. The new brick is
  `zhou_otu_repseq_100ws.ndarray`, described as `Zhou Lab 100 Well Survey OTU
  16S Representative Sequences`, with the same microbial-sequence ontology
  model as Brick15. `CheckGeneric` passed; the JSON SHA-256 is
  `6971dde0fb7d03cfca6a3f11c8b34b5f779d4e54fe6e36566677f52e8c3e8661`.
- Corrected the initial provenance plan after user review: this is not an
  `Import Historic Data` operation. The package contains 212 corrected
  `Classify OTUs <PROCESS:0000031>` rows, each retaining its original reads
  input and recording the count, taxonomy, and representative-sequence bricks
  as three co-outputs, matching the 27 Well Survey pattern.
- Added separate AQL verification and cleanup files. They require all 212 new
  representative-sequence producers before deleting the original two-output
  `Process0013232` through `Process0013443` records and their input/output
  edges; each query is run separately to comply with the ArangoDB editor's
  single top-level query requirement.
- Renamed the prior missing-ID handoff to
  `brick13_previously_missing_recovered_ids.tsv` and updated the audit to state
  that every listed identifier has been recovered.
- Corrected an AQL handoff bug found during CORAL execution: `Brick-0000064`
  is an exported typed-object label, not a live ArangoDB collection. After the
  user supplied the authoritative collection name, updated all five package
  queries and the builder to resolve the new ndarray from `DDT_Brick`. Also
  replaced `LPAD` process-ID construction with the explicit `Process00`
  prefix.

## 2026-07-20 immutable-brick incremental export rule

- User clarified that a CORAL brick ID is immutable: existing brick payloads
  do not change. New brick IDs may be added, and existing bricks may become
  superseded or withdrawn through Process records.
- Static/system type records are not immutable and must be freshly exported on
  every run because rows may be added or deleted.
- Added `download_coral_bricks.py` with current-catalog discovery, immutable
  prior-CSV reuse only for IDs still in the catalog, new-ID downloads, bounded
  request timeouts, retry/backoff, atomic writes, and a completion manifest.
- Updated the sync skill and workflow so Process provenance, not brick payload
  mutation, controls lifecycle classification.

## 2026-07-20 CORAL-to-BERDL sync completion

- Completed run `sync-20260720-172424` from a fresh static/system export and a
  1,436-brick current catalog. Reused 1,434 immutable brick artifacts and
  converted only new Brick1667 and Brick1668. The current Process export has
  93,090 rows.
- The lifecycle gate produced no non-empty `process_*.tsv` handoff file, so the
  BERDL phase proceeded. Lifecycle classification retained all 1,436 records in
  `ddt_ndarray`, with 749 obsolete physical brick tables excluded and dropped.
- Fixed incremental selection to compare the prior ingest config as well as
  table hashes. This correctly selected Brick12 and Brick16 as
  `lifecycle_reactivated`; both physical tables were restored. The final reload
  set was nine tables: Brick12, Brick16, Brick1667, Brick1668, `ddt_ndarray`,
  `sys_ddt_typedef`, `sys_process`, `sys_process_input`, and
  `sys_process_output`.
- Verified 711 lifecycle-current tables exist, all 749 obsolete tables are
  absent, and every obsolete brick has withdrawal or supersession annotation.
  Scoped read-back verification passed for all nine reloaded tables: nine of
  nine table comments and all 94 column comments are non-empty and exactly
  match configured values.
- Verified Brick1668 has 49,904 rows, 49,904 distinct ASVs, and no null IDs or
  sequences; ungapped sequences are 240-254 bases. Brick1667 has 10,579,648
  rows, 212 communities, 49,904 ASVs, and no null community/ASV keys. All 212
  `Classify OTUs` processes link to Brick1668.
- Verified Brick13 is withdrawn on 2026-07-20 and superseded by Brick1667;
  Brick12, Brick16, Brick1667, and Brick1668 are current. Brick13's physical
  table is absent while its `ddt_ndarray` record remains.
- Updated the workflow contract so unchanged tables inherit prior verification.
  A table is reloaded only for data/schema change, obsolete-to-current
  transition, missing live state, or an explicit scoped import-strategy
  migration. Comment verification follows the actual reload/metadata-update
  set; full namespace audits are reserved for baselines or algorithm changes.
- Improved preparation with immutable-ID reuse, atomic hard links, resumable
  artifact detection, prior manifest hash reuse, and a normalization fallback
  for legacy baselines that cannot prove repository-path normalization.
- Added selector regression coverage for lifecycle reactivation, forced
  strategy reloads, missing-live recovery, and unchanged tables. All 10 sync
  tests pass.
- Regenerated the three repository `schema/` references and copied/verified
  eight dependent references across source and installed `berdl-mcp` and
  `enigma-berdl-query` skills.
- Refreshed the installed `sync-coral-to-berdl` skill from the verified
  repository copy and confirmed the installed directory has no differences.

## 2026-07-21 BERDL foreign-key validation skill

- Added the independent `check-berdl-foreign-keys` skill. It reads structured
  JSON column comments with `type: foreign_key`, validates the declared live
  BERDL relationship, and writes bounded JSON/TSV reports. Checks cover missing
  tables/columns, incompatible types, orphaned non-null values, duplicate
  referenced keys, and malformed serialized collections. Native Spark arrays
  and one- or two-level JSON arrays stored in string columns are exploded to
  scalar keys before comparison.
- Integrated a conditional sync handoff. `select_changed_tables.py` now writes
  `ingest/changed_tables_with_foreign_keys.txt` for reloaded FK-bearing source
  tables and for unchanged FK-bearing sources whose target table was reloaded.
  An empty file skips the live check; unchanged unrelated tables are not
  audited during routine syncs.
- Reworked the first live implementation after per-relationship Spark actions
  proved too slow. The final validator batches source coverage, target
  uniqueness, duplicate samples, and serialized-collection parsing. Added 14
  validator/selector tests; the repository suite now passes 24 tests.
- Ran the new gate against the nine tables reloaded in
  `sync-20260720-172424`: 60 declared relationships across nine source tables
  and 27 total live tables. Forty-six passed and 14 failed; all three serialized
  collection relationships parsed successfully and had no orphan values.
- The stable failure set identifies four source problems:
  `sys_oterm.sys_oterm_id` has 244 duplicate values/335 extra rows because the
  same imported ontology IDs are emitted from multiple source OBOs; Bricks 12
  and 16 use five taxonomic-rank terms present in the staged measurement OBO but
  absent from `sys_oterm`; 259 process rows use four protocol names absent from
  `sdt_protocol`; and one process output references absent `Strain0002998`.
  Reports are in the run's `reports/foreign_key_validation.{json,tsv}`.
- Confirmed the missing taxonomic-rank terms expose an existing exporter bug:
  `collect_referenced_terms()` excludes brick TSVs, so terms used only as brick
  data values are omitted. The duplicate ontology keys expose a separate
  `write_sys_oterm()` issue: it emits every included ID once per ontology file
  rather than selecting one authoritative row per CURIE. These data-generation
  fixes are intentionally left as follow-up work because the new gate correctly
  stops on the current live integrity failures.
- Installed `check-berdl-foreign-keys` and refreshed the installed
  `sync-coral-to-berdl` skill under `~/.codex/skills`; recursive diffs against
  the repository source are empty.

## 2026-07-21 Process protocol correction recovery

- The first protocol-correction handoff incorrectly treated the exported
  `protocol_id` TSV header as the only live Arango field. A later cleanup also
  removed that property broadly. A subsequent prefix-based repair was unsafe:
  its prefixes matched valid protocol families beyond the 259 intended rows,
  and pasted replacement values acquired embedded newlines.
- Stopped the BERDL reload after the fresh Process export exposed the damage.
  The pre-damage authority is
  `sync-coral-to-berdl/exports/sync-20260720-172424/coral_export/static_tsv/Process.tsv`:
  93,090 records with well-formed nine-column physical TSV rows.
- Added
  `coral_import/process_protocol_restore_20260721/restore_process_protocols.js`.
  The guarded arangosh script restores `Process.protocol` by exact process ID,
  applies only the four reviewed typo mappings, validates all 51 desired names
  against `SDT_Protocol`, requires the live count to be 93,089, permits only
  missing `Process0068062`, writes a before-state backup, updates differences
  in batches, and verifies zero remaining differences.
- Syntax-checked the script with `node --check`. The restore has not yet been
  executed; the CORAL-to-BERDL run remains paused until the user completes the
  dry run and apply run and a new Process export passes comparison.
- Rebuilt the recovery artifact as a fully self-contained 4,265,260-byte
  arangosh script so it can be copied to another server without the TSV
  snapshot. It embeds all 93,090 exact-ID desired protocol states, including
  nulls, and therefore can detect or remove unexpected protocol assignments as
  well as restore non-null values. SHA-256:
  `f07083a97728fff9c2db18604f1872630a533692a9167503472055efbfb38b7c`.
- Added `tools/build_process_protocol_restore_script.py` and its JavaScript
  template so the standalone artifact can be regenerated deterministically
  from the pre-damage Process and Protocol exports. The generated correction
  counts are 90, 51, 117, and 1 for the four reviewed typo mappings.

## 2026-07-22 Process reload, ontology repair, and relationship audit

- The user ran the exact-ID recovery successfully: 12,004 protocol differences
  were updated and post-write verification found zero remaining differences.
  A fresh CORAL export contained 93,089 Process records and exactly matched the
  pre-damage snapshot plus the four reviewed typo corrections, excluding only
  the intentionally deleted `Process0068062`.
- Fixed the OBO loader to scan only brick `*_sys_oterm_id` values, select one
  canonical ontology row per CURIE, and preserve historic CORAL unit labels for
  stable generated column names. The first corrected `sys_oterm` had 4,329
  unique IDs and restored the five rank terms needed by Bricks 12 and 16.
- Reloaded `sys_oterm`, `sys_process`, `sys_process_input`, and
  `sys_process_output` from run `sync-20260721-170409`. All four imports
  completed. Live read-back found all 711 current tables, none of the 749
  obsolete tables, all four table comments, and all 58 column comments, with no
  missing or mismatched metadata.
- The live foreign-key audit exposed a Spark transport limit: one SQL statement
  containing 1,451 relationships repeatedly ended with `RST_STREAM`, and the
  remote Spark endpoint became unhealthy. Added bounded relationship batches
  and a documented `--local-package` fallback that streams the exact imported
  package once by table. The repository suite now passes 36 tests.
- The corrected staged-package audit checked 1,451 relationships across 359
  source tables. It found nine failures. Eight are CORAL source-data defects:
  Brick364 uses isolate-like values as image links; Bricks454/458/461/478 and
  Brick1600 contain taxon values absent from `sdt_taxon`; Brick510 contains an
  unregistered serialized condition; and one `sdt_community` condition field
  contains an embargo/curation note. The updated process tables have no invalid
  foreign keys.
- The ninth failure, Brick68's `CHEBI:48505`, exposed a remaining importer bug:
  the OBO parser ignored `alt_id`. Added alternate-ID expansion so secondary
  IDs inherit canonical metadata. `CHEBI:48505` is now emitted as ribitol with
  canonical ID `CHEBI:15963`; no unresolved ontology stubs remain.
- Reloaded only `sys_oterm` after the alternate-ID fix. It now has 4,339 unique
  rows. Live read-back verified its table comment and all eight column comments,
  and a scoped staged-package recheck passed all three Brick68 relationships.

## 2026-07-23 Foreign-key correction draft

- Expanded the five taxon relationship failures into their complete distinct
  value set. The 2,704 per-table orphan counts collapse to 1,831 unique taxon
  names because many labels occur in multiple taxonomy bricks.
- Created `coral_import/taxon_fk_update_20260723/Taxon_additions.tsv` with
  1,823 unambiguous additions using the CORAL static-type import shape:
  `name` and `ncbi_taxid`, with no caller-assigned Taxon IDs. CORAL assigns
  static-type IDs during import.
- Streamed the staged 408 MB `ncbitaxon.obo` snapshot and keyword-matched
  normalized taxon names against primary names and synonyms. Assigned 985
  unambiguous primary-name and 45 unambiguous synonym mappings; left four
  ambiguous synonyms and 789 unmatched names as `null`.
- Held out eight values that should be corrected in superseding bricks instead:
  four spreadsheet-converted date strings and four capitalization-only
  duplicates of existing Taxon names. Added a provenance TSV covering every
  proposed addition and a review TSV documenting each held-out correction.
- Expanded the three non-taxon failures into review artifacts. Brick364's 94
  Image records are not missing: all are linked by `Process0031771` through
  `Process0031864`, and each brick value differs from the valid Image name only
  by a missing `.tif` extension. Brick510 has one condition that differs from
  `Condition0000685` only by initial capitalization and can be corrected in
  place. Eleven Community records contain the same embargo/curation note in the
  condition field.
- Traced Brick364 to Walian Lab's `DumpIsolateImageData.java` generator and
  protocol `walian-2022-isolate-image`; its companion process generator added
  `.tif` while the brick generator did not. Also noticed that the same source
  generator fills flagellar diameter from `heights` instead of
  `flagellaDiams`, an independent value-generation bug to address when the
  brick is replaced.
- Traced the Community records to `communities_isolates.tsv`, generated by
  `DumpIsolates5.java` from `190919_ENIGMA_Isolates.tsv`. The source embargo
  note was in `Isolation conditions/description` and was treated as a
  condition. All 11 defined strains came from sample `FW305-033116` via
  Chakraborty Lab isolation processes in the Natural Organic Matter campaign
  on 2019-03-20; the Community objects themselves have no direct process links.
- Added a deterministic scratch-local `uv` build script and README. The package
  warns that the live Taxon ID range must be checked immediately before import
  because static CORAL records can be added or deleted between exports.

## 2026-07-23 Brick364 replacement and Community deletion audit

- Audited the 11 malformed FW305 isolate Communities against the complete
  static/process TSV export and all 20 bricks whose generated sidecars declare
  a foreign key to `sdt_community`. The only occurrences are the 11 Community
  definitions themselves; there are no external brick, parent-Community, or
  process references in the 2026-07-21 snapshot.
- Added a reproducible bounded audit and reports under
  `coral_import/brick364_v2_20260723/`. The audit stops after brick dimension
  metadata, avoiding scans of multi-gigabyte value matrices that cannot contain
  Community dimension references.
- Corrected the authoritative
  `/h/jmc/src/java/classes/gov/lbl/enigma/app/DumpIsolateImageData.java` and
  recompiled it. Image object references now include the `.tif` suffix,
  flagellar diameters use `flagellaDiams` instead of cell `heights`, and an
  optional fourth argument supplies immutable version suffixes such as `_v2`.
  A portable copy and patch are included in the package.
- Regenerated the Walian source into the historical raw HNDArray form, converted
  it with `ConvertHNDArray` to CORAL's valid one-dimensional heterogeneous
  representation, and created
  `json/isolate_image_data_221011_v2.json`. `CheckGeneric` ends with
  `Generic is OK!`.
- Compared the v2 brick against the original Brick364 source JSON. All 94 Image
  references now exactly match `Image.tsv`; all 61 non-null source flagellar
  diameters are represented correctly; the original diameter vector exactly
  duplicated cell heights; and no semantic differences remain after accounting
  for the `_v2` name/description and the two intended corrections.
- Added a one-row `Update Data <PROCESS:0000053>` process TSV linking
  `isolate_image_data_221011.hndarray` to
  `isolate_image_data_221011_v2.hndarray`, plus ordered CORAL import helpers.
- Added a self-contained, dry-run-by-default arangosh deletion script for the
  11 malformed Communities. It validates exact IDs and names, checks live
  Community and process-edge references, refuses deletion on any match, and
  writes a before-state backup before an `--apply` deletion.
- Corrected the deletion script after its first remote dry run showed that
  `quit()` is unavailable in that arangosh execution context. Dry-run and apply
  behavior now use explicit branches, so a dry run exits naturally without
  falling through into deletion; `node --check` passes.

## 2026-07-23 CORAL re-poll after Brick364 replacement

- Created fresh run `sync-coral-to-berdl/exports/sync-20260723-145923` and
  re-exported all 18 system/static tables from CORAL.
- Refreshed the 1,437-brick catalog, reused 1,436 immutable prior raw brick
  files, and downloaded new `Brick0001669`
  (`isolate_image_data_221011_v2.hndarray`).
- Confirmed CORAL `Process0213897` is an explicit
  `Update Data <PROCESS:0000053>` relationship from Brick364 to Brick1669.
  Brick364 is lifecycle-obsolete but remains annotated in `ddt_ndarray`;
  Brick1669 is current.
- Confirmed all 11 malformed Community records are absent. The fresh static
  exports contain 4,643 Communities, 5,490 Taxa, and 93,090 Processes.
- Confirmed lifecycle generation produced no non-empty pending process TSVs.
- Added an exact importer-side correction for Brick510's one lowercase
  `sdt_condition_name`. The mapping is restricted to the complete brick ID,
  column, and source value; it changed one staged cell and the relationship now
  passes. Added focused tests.
- Built the package and selected 10 data/schema tables for ingest:
  `ddt_brick0000510`, `ddt_brick0001669`, `ddt_ndarray`, `sdt_community`,
  `sdt_taxon`, `sys_ddt_typedef`, `sys_oterm`, `sys_process`,
  `sys_process_input`, and `sys_process_output`.
- Ran the required pre-upload local-package foreign-key audit across all
  affected sources. Of 1,475 relationships, 1,470 passed and five failed.
- The remaining failures are taxon aliases in bricks 454, 458, 461, and 478,
  plus Brick459 declaring 37 Sample names as Communities. Details are in
  `reports/remaining_foreign_key_problems.md`.
- Stopped before BERDL upload because the skill requires zero foreign-key
  failures. No Lakehouse tables, repository schema references, dependent skill
  schemas, or GitHub state were changed by this run.
- Documented that bounded value corrections must use exact brick/column/value
  mappings and that a wrong CORAL foreign-key target type requires a
  superseding source brick rather than importer relabeling.

## 2026-07-24 Brick459 Community-model comparison

- Revisited the initial recommendation to replace Brick459 after comparing it
  with every current taxonomic-abundance brick declaring an
  `sdt_community_name` foreign key.
- Confirmed the closely related Zhou Lab ASV-count bricks consistently model
  the abundance dimension as Community. Same-name Sample and Environmental
  Community objects are established: 191 of 405 values in Brick451, all 14 in
  Brick462, 223 of 587 in Bricks464/476, and all 40 in Brick479.
- Confirmed filtered fractions use distinct Community names and `Filter`
  provenance, while same-name environmental Communities link directly through
  `Community.sample_id`. Brick479 provides the closest precedent because all
  40 names equal Sample names and none has a Community-producing process row.
- Revised the correction recommendation: preserve immutable Brick459 and add
  37 missing `Environmental Community <ME:0000326>` records whose names and
  `sample_id` values equal the existing Sample names. No update-data process or
  importer relationship relabeling is needed.

## 2026-07-24 Community and taxonomy CORAL correction package

- Added reproducible builder
  `tools/build_community_taxonomy_corrections.py` and generated
  `coral_import/community_taxonomy_corrections_20260724/` from the fresh
  `sync-20260723-145923` CORAL export.
- Generated 37 ID-free Community additions. Every row is an
  `Environmental Community <ME:0000326>` whose name and `sample_id` both equal
  one of Brick459's existing Sample names.
- Generated 37 replacement Sampling process rows preserving each original
  process term, Hazen Lab person, Subsurface Observatory campaign, dates, and
  Location input while producing both the existing Sample and the new
  same-named Community.
- Generated a self-contained, dry-run-by-default arangosh script embedding the
  exact 37 old Sampling process IDs, expected Sampling term, dates, Location
  input edges, and Sample output edges. It writes a complete backup before
  removing the old process documents and 74 edges.
- Generated four immutable taxonomy replacement JSON bricks with `_v2`
  appended to both name and description, correcting 935 cells:
  Brick454 (817), Brick458 (70), Brick461 (19), and Brick478 (29).
- Generated four `Update Data <PROCESS:0000053>` rows connecting each original
  taxonomy brick to its replacement.
- Ran `CheckGeneric` on all four JSON files; every transcript ends with
  `Generic is OK!`. Also converted each original source brick independently,
  applied only the intended metadata and taxon substitutions to that JSON, and
  confirmed byte-for-byte equality with the generated replacement.
- Validated the arangosh helper with `node --check` and recorded hashes,
  correction counts, old process mappings, import order, and remote execution
  instructions in the package reports and README.
- Corrected the Community additions after the first `toolx.update_core` attempt
  rejected export-side fields such as `sample_id`. CORAL static imports require
  the typedef property names `sample`, `parent_community`, `condition`, and
  `defined_strains`; the failed first row was not persisted.
- Added `toolx.update_core('Community_additions_20260724.tsv', 'Community')` as
  the first command in `import_to_coral.py`, dated the Community and sampling
  audit TSV filenames, updated the reproducible builder, and documented the
  `YYYYMMDD` requirement for future correction/addition files in the sync
  skill.

## 2026-07-24 Community/taxonomy sync completion

- Confirmed the corrected Community static import uses CORAL typedef property
  names (`sample`, `parent_community`, `condition`, and `defined_strains`) rather
  than export-side `sample_id`. Confirmed generated Community and process TSVs
  are dated `20260724`.
- Re-polled all 18 CORAL static/system types. The live export contains 4,680
  Communities and 93,094 Processes, matching 37 Community additions, 37
  replacement Sampling records, and four Update Data records.
- Refreshed the immutable brick catalog: 1,441 total bricks, 1,437 reused from
  the prior poll, and four new downloads. Converted `Brick0001670` through
  `Brick0001673`; lifecycle classification found 754 explicit obsolete bricks
  and generated no non-empty process TSVs requiring another CORAL round trip.
- Compared against the last completed BERDL baseline
  `sync-20260721-170409`, not the blocked 2026-07-23 package. Selected 14 table
  reloads: Brick510, Brick1669, Bricks1670-1673, `ddt_ndarray`,
  `sdt_community`, `sdt_taxon`, `sys_ddt_typedef`, `sys_oterm`, `sys_process`,
  `sys_process_input`, and `sys_process_output`.
- Selected and dropped the five newly obsolete live tables for Brick364,
  Brick454, Brick458, Brick461, and Brick478. Their CORAL records remain in
  `ddt_ndarray` with lifecycle annotations; all 754 lifecycle-obsolete brick
  tables are absent from BERDL.
- Added referenced-target key differencing to foreign-key scope selection.
  Reloaded FK-bearing tables are always checked. Unchanged sources are now
  checked only when a reloaded target lost exact referenced keys, or when key
  comparison is unavailable. This reduced this run's audit scope from 369 to
  31 source tables while retaining checks for the 11 deleted Community keys and
  37 deleted Process keys.
- Pre-upload package validation passed 79 of 79 relationships across the 13
  directly reloaded FK-bearing tables. Final live Spark validation passed 150
  of 150 relationships across all 31 direct/deletion-affected source tables,
  with zero orphaned values, duplicate target keys, declaration errors, or type
  failures.
- Uploaded 12 source metadata files and 14 changed table files, then completed
  all 14 BERDL imports. The first Spark attempt stopped before any DDL because
  the JupyterHub server had shut down; resumed cleanly from the completed upload
  report after respawning the server.
- Added a standard PySpark Connect fallback for import, verification, comment
  repair, and foreign-key validation because the maintained public bootstrap
  references private `spark_connect_remote` and `berdl_remote` repositories
  that were unavailable. A live `SELECT 1` probe and the complete sync passed
  through the fallback.
- Verified all 711 lifecycle-current BERDL tables are present and all 754
  obsolete tables are absent. For this run's 14 reloaded tables, every table
  comment and all 146 column comments are non-empty and exactly match the
  generated configuration.
- Fixed schema publication so it obtains exact row counts from
  `manifests/current.json` and reads only five sample rows per table. The old
  implementation unnecessarily rescanned every row of all 711 enabled tables.
- Regenerated `schema/` and byte-verified copies in repository and installed
  `berdl-mcp` and `enigma-berdl-query` skills. The query skill therefore
  contains the current table set, including Bricks1669-1673 and excluding the
  five superseded brick tables.

### Critical process review

- Improved foreign-key selection during this run. Reloaded FK-bearing tables
  are still mandatory checks, while unchanged sources are rechecked only when
  an updated target lost referenced keys or a safe key comparison cannot be
  completed. This preserves coverage without repeatedly scanning every large
  brick that points at an append-only static table.
- Improved schema publication during this run. Exact row counts now come from
  the current manifest and schema examples read at most five rows, eliminating
  an accidental full scan of every enabled brick.
- The next reliability improvement should make the comparison baseline an
  explicit successfully imported and verified run. This run selected that
  baseline manually because the most recent generated package was intentionally
  blocked before upload.
- The remote Spark client should gain a supported JupyterHub readiness/spawn
  step that does not depend on private helper repositories. The plain PySpark
  fallback connects correctly once the user server is running, but it does not
  currently start a stopped server.
- Source metadata and ontology uploads are repeated on every import. Content
  addressing or reuse by digest would reduce transfer work while retaining the
  exact source snapshot in each run report.

## 2026-08-10 FW300-N2E2 FEBa genome reconstruction

- Confirmed that `feba.db` contains no `ODPJKPKL_*` identifiers in the N2E2
  `Gene`, `LocusXref`, `GeneFitness`, or `FitByExp_pseudo6_N2E2` records. The
  source organism is `pseudo6_N2E2`; all 6,175 source features use
  `Pf6N2E2_*`, and 5,133 of those loci occur in the fitness tables.
- Retrieved the EDR `FW300-N2E2_Prodigal.gff` for a bounded format comparison.
  Added `tools/export_feba_genome.py`, which exports an organism directly from
  FEBa `ScaffoldSeq`, `Gene`, and `LocusXref` into matching FASTA and GFF3
  files while preserving source identifiers, coordinates, annotations, GC
  fractions, and RefSeq/UniProt cross-references.
- Generated `tnseq_genome_sources/FW300-N2E2_feba/` with a one-scaffold,
  6,919,098 bp FASTA and a GFF3 containing 6,175 genes, 6,094 CDS features, 16
  rRNAs, and 65 tRNAs. The manifest records file sizes and SHA-256 digests.
- Re-read and validated the generated files. The FASTA sequence exactly equals
  the `ScaffoldSeq` value (normalized sequence SHA-256
  `762bb6d15f840efc2dd11e68875f0f6475955701b87f8f2cca6041b917b4916a`);
  all 12,350 GFF rows have valid scaffold coordinates and unique IDs, all
  6,175 child features resolve to gene parents, and no `ODPJKPKL_*` identifier
  appears in the export.

## 2026-08-10 FEBa-to-CORAL project planning

- Read the live active and withdrawn EDR `manifest.tsv` files and established
  that version allocation must use the union of both histories, skip reserved
  `.2`, and verify actual object directories because withdrawn provenance rows
  can mention former active paths.
- Scoped the reviewed import to 25 FEBa organisms, 415 contigs, 139,581,003 bp,
  126,072 source features, 46 mutant libraries, 7,329 experiments, and
  30,756,839 fitness rows, pending confirmation that all 25 reviewed strain
  matches remain in scope.
- Identified two schema-critical namespace collisions: 5,854 FEBa locus IDs are
  reused between selected organisms, while `sdt_gene_name` is globally unique;
  1,132 experiment names are reused across organisms and can represent
  different conditions, while `sdt_condition_name` is globally unique.
- Confirmed FEBa has no primer/barcode field that can populate CORAL's required
  `TnSeq_Library.primers_model`, and that the 25 organisms contain 46 distinct
  `mutantLibrary` values. Per-experiment mapped-read counts cannot be treated as
  library-level metrics without an additional aggregation definition.
- Wrote `FEBA_CORAL_IMPORT_PLAN.md` with gated phases for EDR fingerprinting,
  deduplication and version allocation; paired FASTA/GFF publication; CORAL
  Genome/Gene/Condition/TnSeq Library imports; one fitness brick per strain;
  process provenance; and final BERDL sync and foreign-key validation.
- Corrected the source scope after the user required both public and private
  RB-TnSeq data. Queried live `kescience.fitnessbrowser.organism` (48 rows),
  `enigma.fitprivate.organism` (25 rows), and `enigma.coral.sdt_strain` (3,154
  rows). Exact current-name/full-organism matching yielded 11 public matches and
  25 private matches with no ambiguity; all 11 public matches overlap the
  private set, leaving 25 unique CORAL strains represented by 36
  source-organism datasets.
- Reviewed all 37 unmatched public organisms for normalized or substring
  candidates in `sdt_strain`; none had a defensible current-strain match. The
  scope therefore has 14 private-only organisms, 11 dual-source organisms, and
  no public-only organism.
- Verified that both result sources matter. The 11 matched public
  `fitbyexp_*` tables contain 10,264,888 rows, while their private counterparts
  contain 23,526,981 rows; every pair has a different row count. Updated the
  plan to compare genomes, genes, experiments, libraries, and exact
  `(locusId, expName, fit, t)` rows, deduplicate only identical records, retain
  both source provenances, and stop rather than silently prefer one source when
  same-key values conflict.

## 2026-08-10 public/private N2E2 comparison

- Compared live public `kescience.fitnessbrowser` and private
  `enigma.fitprivate` data for `pseudo6_N2E2`. Both sources contain the exact
  same 6,919,098 bp scaffold sequence (SHA-256
  `762bb6d15f840efc2dd11e68875f0f6475955701b87f8f2cca6041b917b4916a`)
  and the same 6,175 source gene features, including coordinates, types,
  strands, names, descriptions, and GC values.
- The public result has 188 experiments and 965,004 fitness rows; private has
  388 experiments and 1,991,604 rows. Both use the same 5,133 fitness loci.
  All 188 public experiments occur in private, and all 965,004 shared
  `(expName, locusId)` rows have numerically identical `fit` and `t` values.
- The 200 private-only experiments add 99 `ML5`, 92 `ML5b`, 7 `ML5c`, and 2
  `ML5a` experiments. By experiment group these comprise 109 stress, 43 carbon
  source, 18 LB, 12 nitrogen source, 9 denitrifying, 7 resistance, and 2
  anaerobic experiments.
- Semantically normalized metadata for the 188 shared experiments is identical
  except for publication provenance: public supplies `pubId` for every shared
  experiment (`Price18` 178, `Price21b` 6, `Price17` 4), while private leaves
  `pubId` blank. The import should deduplicate shared measurements, retain the
  200 private-only experiments, and preserve the public publication links.

## 2026-08-10 private-only source decision

- The user selected `enigma.fitprivate` as the sole import source for all 25
  matched ENIGMA strains. Public `kescience.fitnessbrowser` organisms and
  measurements will be ignored even when they overlap private organisms.
- Updated `FEBA_CORAL_IMPORT_PLAN.md` to remove the 11-organism cross-source
  reconciliation gate, scope the work manifest and genome fingerprints to 25
  private organisms, generate bricks only from private fitness data, and record
  only private source provenance.
- This intentionally omits public-only publication metadata. For N2E2, that
  means the `Price18`, `Price21b`, and `Price17` `pubId` annotations will not be
  carried into CORAL unless separately requested.

## 2026-08-10 FEBa identifier collision examples

- Rechecked the 25 selected private organisms directly against the immutable
  `feba.db`. All 5,854 reused gene locus IDs are generic `GFF<number>` names
  shared by `Phaga5` and `PseudoFW215-L2`; they identify different coordinates
  and functions. Examples include `GFF1` (phenylacetate-CoA ligase versus
  tyrosyl-tRNA ligase), `GFF100` (hypothetical protein versus CreB), and
  `GFF1369` (p-aminobenzoyl-glutamate cleavage subunit A versus OccM).
- Rechecked all 1,132 experiment names used by more than one selected organism.
  Every reused `expName` has multiple condition signatures when comparing
  description, media, temperature, pH, vessel, atmosphere, shaking, and all
  treatment/concentration fields. For example, `set1IT012` denotes sodium
  pyruvate for N2E2, D-xylose for Keio, and 200 mM sodium nitrate stress for
  Cup4G11; `set1IT081` includes anaerobic L-rhamnose for Btheta, aerobic glycine
  nitrogen source for Keio, and anaerobic potassium dichromate stress for
  MT049.
- Resolved the naming policy: qualify `Gene.gene_id` values as
  `<genome-identifier>:<FEBa-locusId>` and condition names as
  `<strain-name>:<expName>`. Pipe characters must not be used to compose
  identifiers. The gene qualifier is the version-specific CORAL `Genome.name`
  unique key, not the strain name or auto-assigned internal `Genome000...` ID.
- Audited the current exported CORAL `typedef.json`, backend validation code,
  and all static `name` values from the 2026-07-24 snapshot. Every static UPK,
  including `Gene.gene_id`, is unconstrained required unique text with no
  character regex or length limit. Live names already contain spaces, hyphens,
  underscores, periods, slashes, equals signs, semicolons, parentheses, commas,
  plus signs, percent signs, apostrophes, brackets, a degree symbol, and one
  colon; no control characters or edge whitespace were present.
- Added import-level restrictions stronger than CORAL's schema: a non-empty,
  globally unique identifier with one colon as the qualifier; no pipes,
  control characters, or edge whitespace; and a stop if either source
  component already contains a colon. Current FEBa `locusId` and `expName`
  values have zero colons, pipes, edge whitespace, tabs, or newlines.

## 2026-08-10 TnSeq library model investigation

- Audited the immutable private `/scratch/jmc/fitprivate-rbtnseq/source/feba.db`
  schema and confirmed it stores only `Experiment.mutantLibrary`; it contains
  no primer, transposon, delivery-vector, plasmid, or library-construction
  field, and private `pubId` values are blank.
- Enumerated all 46 raw `mutantLibrary` strings and their `timeZeroSet` values.
  Many strings are case, suffix, display-name, or collaborating-site variants
  of one apparent base-library lineage per organism. Shared `timeZeroSet`
  prefixes do not prove that these are the same physical pool, so the import
  plan continues to preserve all 46 CORAL library records.
- Parsed Price et al. 2018 Supplementary Table S20 and its plasmid notes. It
  resolves the selected Acidovorax, Cupriavidus, N1B4, N2C3, N2E2, N2E3, and
  GW456-L13 libraries to mariner vector pKMW3 and the Keio library to Tn5
  vector pKMW7.
- Parsed the open-access Magic Pools article XML. Table 1 resolves Brev2_ML6
  to pTGG39_NN1 and Pedo557_ML3 to pTGG43_NN2. Reviewed the Btheta methods,
  which resolve Btheta_ML6 to pTGG46_NN1, and Putida sources, which resolve
  Putida_ML5 to pKMW3.
- Found that the FW104-10B01 publication confirms a DNA-barcoded mariner
  delivery vector but does not publish its plasmid name. No exact model was
  found in source data or public pages for the remaining 12 newer/private
  physical libraries.
- Created `tnseq_library_model_evidence_20260810.tsv` with all 46 raw labels,
  their apparent base-library lineages, model/transposon evidence, URLs, and
  confidence. Twelve base lineages have exact models, one has only a
  transposon-class assignment, and twelve labels remain unresolved. Model
  inheritance for suffix/site variants remains an inference to confirm.
- Identified a legacy CORAL metadata error: `pseudo6_N2E2_ML5` is a mariner
  pKMW3 library, not pKMW7. Updated the plan to correct the static
  `TnSeq_Library.primers_model` value before reuse; immutable brick data remain
  unchanged.

## 2026-08-13 CORAL import handoff

- Corrected the static import headers to use literal CORAL typedef field names:
  `Genome.strain`, `Gene.gene_id`, `Gene.genome`, and
  `TnSeq_Library.genome`.
- Added generator preflight checks that reject undeclared headers and blank,
  `null`, or `nan` required properties; the focused FEBa suite passes 30 tests.
- Rebuilt and checksum-validated the 22-isolate package with 22 genomes,
  110,899 genes, 3,846 conditions, 34 TnSeq libraries, 22 fitness bricks, and
  one shared experiment-metadata brick.
- Added the deferred N2E2 `Update Data` process to `files_to_import.txt` and a
  runnable `import_n2e2_obsoletion_to_coral.py` helper.
- The project owner reports all package files imported into CORAL. Live
  post-import verification remains the next gate; specifically confirm the
  static and brick counts, object references, producing processes, and the
  obsolete/replacement relationship from `tnseq_n2e2.ndarray` to
  `feba_tnseq_fitness_FW300-N2E2.3.ndarray`.

## 2026-08-19 to 2026-09-30 work recorded elsewhere

- This log was not updated between the 2026-08-13 FEBA handoff and
  2026-10-01. The Brick48 v2/v3, location-region, NCBI genome, and phenotype
  prediction work from that period is documented in the package READMEs under
  `coral_import/`, in `phenotype_predictions/CORAL_IMPORT_PLAN.md`
  (implementation status section), and in
  `phenotype_predictions/BRICK_DESIGN_CHANGELOG.md`.

## 2026-10-01 skill installation and ME:0000505 install

- Reviewed the repository and this log at the start of a Claude Code session
  used for phenotype-prediction brick review.
- Installed the project skills for Claude Code as symlinks in
  `~/.claude/skills/`: the seven repository skills under `skills/` plus the
  Codex-home `berdl`, `berdl-ingest`, `berdl-ingest-remote`, `berdl-query`,
  and `berdl-minio` prerequisites. A `.claude/skills/` directory briefly
  created inside the repository was removed at the user's request. The Codex
  copies of `sync-coral-to-berdl` and `check-berdl-foreign-keys` still match
  git HEAD before the commit below and need a manual refresh.
- Committed the 2026-09-22 skill and test edits as `ab0a1e4` ("Write canonical
  Iceberg enigma.coral tables in the BERDL sync").
- Found that both antiSMASH `.check` files in
  `coral_import/phenotype_predictions_20260924/check/` predated the 2026-09-30
  18:00 rebuild of their JSON bricks; the region-evidence check still described
  the pre-review design.
- Determined that every prior ontology "install" was a file copy into
  `/home/coral/prod/data_import/ontologies/` on this host, verified by hash;
  no session has run `coral.toolx.upload_ontologies` against the live
  database. The package production ME files differed from the live files only
  by the `ME:0000505` stanza and its `.txt` hierarchy line.
- The assistant's write into the production ontology directory was denied by
  the Claude Code auto-mode permission classifier. The assistant wrote
  `phenotype_predictions/ontology_update_20260903/install_me0000505.sh`
  (pre-install hash check, backup to `baseline/*.pre-ME0000505.*`, install,
  post-install hash check, production `CheckGeneric` rerun) and validated both
  antiSMASH bricks against a staged copy of the ontology in a scratch
  directory; both passed.
- The user ran the install script. Live
  `context_measurement_ontology.obo` is now SHA-256 `635d538a…505ad` and
  `.txt` is `9679d4dd…c1f1`; both antiSMASH `.check` files were regenerated at
  12:50 and end with `Generic is OK!`. All ten phenotype bricks now pass the
  production validator.
- Updated `installation_report.json` (status
  `installed_through_ME_0000505`), the ontology-update README, the package
  README, the plan's implementation status, and the design changelog to record
  the install.

## 2026-10-01 FAMA brick review findings

- Audited `fama_genome_taxon_function_profile_20221021.json` (22 genomes x 68
  taxa x 32 functions, 1,839 non-null cells, identical null pattern for both
  variables, `CheckGeneric` passing). Object references mirror correctly; the
  `Unknown` row is the only null Taxon reference.
- Traced the source `Identity` column in upstream FamaProfiling
  (`taxonomy_profile.py`): it is the hit-count-weighted mean percent identity
  of the hits assigned to that taxon node and function, and it is left at 0.0
  when no identity attribute exists for that node/function. Eight cells have
  protein count 1 with identity 0.0; in both affected genomes the protein is a
  composite multi-function hit (`UreB,UreC` at 96.9% in GW821-FHT04B06,
  `NasB,NirB,NirD` in GW821-FHT02C03), so the 0.0 is an undefined value, not
  a measured identity. Review item: store null identity for those cells.
- Traced FAMA's `Unclassified <taxon>` rows to the same code: they are
  synthetic remainder nodes created when a parent's count exceeds the sum of
  its children, ranked one level below the parent. The brick maps 21 of them
  to real NCBI taxa (`unclassified Proteobacteria <NCBITaxon:32045>` and
  similar) and stages those as Taxon additions. Review item: whether a
  remainder bucket should be linked to an NCBI taxon or kept as a null Taxon
  reference with the exact label, like `Unknown`.
- Remaining explicit sign-off item from the plan: FamaProfiling 1.1.1 and
  nitrogen reference data 1.5 are inferred from the upstream commit, not
  embedded in the preserved KBase report.

## 2026-10-01 FAMA brick rebuild

- The project owner accepted all three FAMA review items and asked that the
  array version not carry an "(inferred)" suffix.
- `tools/build_fama_taxon_dependencies.py` now treats the 21 FAMA
  `Unclassified <taxon>` rows as null Taxon object references with the basis
  "FAMA remainder bucket"; `static/Taxon_fama_additions.tsv` dropped from 26
  rows to 5 (Bacillus azotoformans, Chelatococcaceae, Janthinobacterium sp.
  HH01, Ochrobactrum anthropi, root).
- `tools/build_fama_coral_import.py` now records version `1.1.1`, nulls
  sequence identity in the 8 cells where the workbook wrote 0 with a positive
  protein count (asserted), adds comments to taxon ID, count, and sequence
  identity, keeps `source_identity` and `identity_undefined` columns in the
  normalized TSV, and reports status `built` with the version inference marked
  as accepted on 2026-10-01.
- Rebuilt the crosswalk, Taxon additions, and brick. Production `CheckGeneric`
  passes; the three FAMA/package test modules pass (12 tests). Package README,
  plan section 7, plan implementation status, and the design changelog were
  updated.

## 2026-10-01 GapMind re-run audit

- The owner re-ran GapMind across the EDR on 2026-09-29. There are now 3,047
  current `*_gapmind_summary.tsv` files (1,617 at the 2026-09-24 inventory),
  all with 80 rows; the 33 runs that previously had 0, 18, or 62 rows now have
  80.
- All 1,564 summaries written on 2026-09-29 are contaminated: every `Compound`
  value contains raw HTML from the gapView results page, ending in the real
  compound name (`... title="L-arginine`). The 1,483 older summaries are clean.
  The `Pathway Summary` values pair correctly with the compound inside each
  title attribute, and the recovered (category, compound) set equals the clean
  80-pathway axis exactly.
- Cause: `genome_processing/scripts/summarize_gapmind.pl`, rewritten on
  2026-09-29 16:34, matches ` title="(.*?) biosynthesis - (.*?)"` with `.*?`,
  which spans across quote characters and neighbouring HTML attributes. The
  gapView HTML did not change: the same regex contaminates the 2024 result
  pages too, so the clean 2024 summaries came from the earlier extraction.
  Replacing `.*?` with `[^"]*?` in both captures yields clean 18 + 62 rows on
  the new HTML and reproduces the 2024 clean summaries byte for byte. Because
  the contaminated files have 80 rows and are newer than their HTML, the
  script's "needs update" test will not regenerate them without a forced
  rerun.
- The GapMind brick was not rebuilt from the contaminated summaries.

## 2026-10-01 GapMind summarizer fix

- At the owner's request, patched
  `genome_processing/scripts/summarize_gapmind.pl` in the EDR (backup at
  `summarize_gapmind.pl.bak-20261001`): both pathway regexes now use `[^"]*?`
  captures; a new `summary_is_contaminated` check forces regeneration of any
  summary whose data rows contain `<`, `>`, or `"` and refuses to install a
  regenerated summary that still contains markup.
- Tested on a scratch copy of one contaminated genome (EB271-A4-5A.1) and one
  clean genome (CPT15-335-S11.1): the contaminated summary was regenerated
  with 80 clean rows matching the clean 80-pathway axis, the clean summary was
  left byte-identical, and a second run was a no-op. No EDR summary was
  modified by the test. The owner will run the script over the EDR.

## 2026-10-01 GapMind rebuild

- After the owner re-ran the corrected summarizer, all 3,047 current GapMind
  summaries are clean, have 80 rows, share one (category, compound) axis, and
  use only the three allowed states (1,564 regenerated today, 1,483 older).
- Reran `tools/catalog_edr_phenotype_predictions.py` into the scratchpad and
  diffed it against the 2026-09-24 inventory: same 3,054 rows and columns; only
  `gapmind_summary` and `gapmind_current_summary` (1,430 rows, 1,617 to 3,047
  current summaries), `virsorter2_predictions` (471 rows, excluded family),
  and the two batch-driver columns (202 rows) changed. Installed the refreshed
  inventory files into `phenotype_predictions/`.
- Regenerated the cross-family source manifest; GapMind is now 3,047 available
  and included with 0 completed zero-hit runs. Other families unchanged.
- `tools/build_gapmind_coral_import.py` now expects 3,047 genomes, requires
  both gapView result pages per genome, records their dates in the manifest,
  and derives the Process date range from them (2024-07-11 to 2026-09-30)
  because the summary TSV dates reflect regeneration. The runner still uses
  the pinned `gapmind-2024-07-11/PaperBLAST` checkout, so the Protocol is
  unchanged.
- Rebuilt the brick: 3,047 x 80, 243,760 populated cells, no nulls, production
  `CheckGeneric` passes. Updated tests, plan, package README, and design
  changelog. All phenotype package and FAMA tests pass (12).
- Note for the owner: `run_gapmind.pl` still uses the `.*?` form of the
  pathway-title regex in its count-only completeness check; it counts
  correctly, so it was left unchanged.

## 2026-10-01 pre-import live dependency check

- Took a fresh read-only CORAL static export with the CORAL
  `download_typedef_tsvs.py` script (run through `uv run --with pycryptodome
  --with requests --with pyjwt` because no local Python has those modules)
  into `sync-coral-to-berdl/exports/phenotype-preflight-20261001/`.
- Genome, Strain, Taxon, Protocol, and Process are byte-identical to the
  2026-09-24 export (7,767 Genomes, 3,154 Strains, 5,492 Taxa, 58 Protocols,
  97,251 Processes).
- Rebuilt the FAMA Taxon crosswalk and additions against the fresh Taxon export:
  still the same 5 additions, no name or NCBI taxid collisions. Rebuilt the FAMA
  brick against the fresh export; the build report now records the live
  dependency snapshot and has no remaining review items.
- Resolved every package reference against the fresh export: all Genome object
  references in the ten bricks, all FAMA Taxon references (live plus staged),
  all seven staged Protocol names (none already live), and all Process input
  and output objects. Zero unresolved references.

## 2026-10-01 notebook import script and CORAL loader dependency

- Rewrote `coral_import/phenotype_predictions_20260924/import_to_coral.py` as a
  notebook-paste script in the style of the earlier import directories: Cell 0
  reloads `dtype`, `context_measurement`, `aro`, and `mibig` through
  `services.ontology._upload_ontology` (the same per-ontology path that
  `toolx.upload_ontologies` uses, without re-reading ChEBI and NCBI Taxonomy)
  and prints the new terms; Cells 1 to 3 are the `toolx.update_core`,
  `toolx.upload_brick`, and `toolx.upload_process` calls in
  `files_to_import.txt` order. The argparse version is retained only in the
  session scratchpad.
- Found that CORAL's `ontology.py` identifier patterns (`\\w+:\\d+`) reject the
  record-versioned MIBiG CURIEs: offline, the unpatched loader keeps only the
  MIBiG root term of 3,014. Wrote `coral_ontology_curie.patch` (local part
  `[\\w.]+` for `_TERM_ID`, `_TERM_ID_PATTERN`, `_TERM_PATTERN`); offline the
  patched loader reads all 3,014 MIBiG terms with correct parents, and ARO,
  ME, DA, and `Label <CURIE>` parsing are unchanged. The assistant's attempt to
  apply it in `~/src/CORAL` was denied by the permission classifier, so the
  owner applies and deploys it.
- The server's `upload_config.json` must also register `aro` and `mibig`.
- Package README and the plan's implementation status record both
  prerequisites.

## 2026-10-01 Lakehouse sync run sync-20261001-151414 (in progress)

- Started the first dual-provider sync (Iceberg `enigma.coral` canonical plus
  Delta `enigma_coral` compatibility) after the phenotype package was loaded
  into CORAL. Work directory `sync-coral-to-berdl/exports/sync-20261001-151414/`
  on `/scratch` (1.2 TB free; the prior run used 46 GB).
- Exported all 18 static types with the CORAL `download_typedef_tsvs.py`
  script using the CORAL `convert/spark-minio/.venv` interpreter (the only
  local Python with `jwt` and `Crypto`): Process 97,258, Protocol 65, Taxon
  5,497, Genome 7,767. Staged `typedef.json` and 13 OBO files, including
  `aro.obo` and `mibig.obo`, which the new bricks reference.
- Brick catalog is 1,502: reused 1,488 immutable prior CSVs and downloaded the
  14 new bricks (Brick0001721 to Brick0001734: four isolate bricks dated
  260917/260921 plus the ten phenotype bricks). `prepare_brick_tables.py`
  converted all 14 with no failures; `sys_oterm` now includes 307 ARO and 455
  MIBiG terms with no stubs.
- `dry_run_tools.py` stopped at the lifecycle gate (exit 2): it inferred four
  `Update Data` relationships for the September isolate bricks
  (Brick0000520→1724, Brick0001600→1721, Brick0000529→1723,
  Brick0001618→1722), none of which have explicit CORAL provenance. Bricks
  1721 to 1723 have no producing process in CORAL at all. The generated file
  used the legacy constant date 2026-05-27; the reviewed copy at
  `metadata/process_update_data_sync-20261001-151414.tsv` sets each date to
  the successor brick's name date (2026-09-17 or 2026-09-21), with the
  generated original kept as `.generated`.
- Blocked pending: the owner imports that process file into CORAL and
  refreshes `KBASE_AUTH_TOKEN` (the token in `.env` dated 2026-08-25 is
  rejected by KBase auth, and the BERDL hub session returns 424). Then
  re-export Process, rerun the dry run and table selection, and run
  `run_sync_pipeline.py --resume`.

## 2026-10-01 sync run: Delta retirement and Iceberg quoting defect

- The owner imported the four `Update Data` rows into CORAL and refreshed the
  KBase token. Re-exported static tables (Process 97,262); the dry run passed
  with 783 explicit obsolete bricks and no pending lifecycle files; selection
  chose 23 changed tables and 4 newly obsolete brick tables.
- First pipeline attempt failed at `berdl-remote login` because `~/.cshrc`
  exports a stale `KBASE_AUTH_TOKEN`; the driver keeps inherited values unless
  `--prefer-env-file` is passed. Relaunched with that flag.
- Second attempt: Iceberg write of `ddt_brick0001721` succeeded, then the
  Delta compatibility write failed with `Unsupported format in USING: delta`
  on the BERDL Spark 4.1.3 cluster. Existing Delta tables remain readable, but
  the platform no longer creates Delta tables, which is the retirement
  condition the skill anticipated. Continued with `--skip-delta-compat`
  (Iceberg only); `enigma_coral` now lags `enigma.coral` and consumers should
  move to the canonical namespace.
- `enigma.coral` already held 791 tables from the earlier Iceberg migration,
  so only the 14 new bricks were backfilled. The four superseded isolate
  tables were dropped in both namespaces.
- Third attempt loaded all 23 tables but Iceberg verification failed:
  `sdt_protocol` had 189 rows instead of 65, and the live inventory showed 58
  lifecycle-obsolete brick tables still present in `enigma.coral`.
- Root cause of the row-count failure: the supported ingest path passes the
  per-table `csv` block from `ingest/config.dry_run.json` (quote NUL, escape
  backslash, multiLine false, originally preview-only options that the old
  Delta importer ignored) as `defaults.tsv`. Every staged TSV is written by
  Python `csv` with minimal quoting, so quoted fields were stored with literal
  wrapping and doubled quotes (for example `"[""ME:0000045""]"` in
  `ddt_ndarray`) and multi-line protocol descriptions split into extra rows.
  The Delta tables written by the old hard-coded reader are correct. Live
  read-back confirmed the defect in `enigma.coral` for `ddt_ndarray` rows
  loaded by the September migration as well.
- Scope: 12 enabled tables contain quoted fields (`ddt_ndarray`, `sdt_bin`,
  `sdt_community`, `sdt_enigma`, `sdt_gene`, `sdt_protocol`, `sdt_sample`,
  `sys_oterm`, `sys_process`, and three bricks).
- Fixes: `run_full_import._table_csv_options` now enforces quote `"`, escape
  `"`, multiLine true, and tab delimiter regardless of a stale config;
  `dry_run_tools` emits those options; `verify_full_import` adds a
  `quote_mangled_values` check (any string value both starting and ending
  with a double quote fails verification); the test, SKILL.md, and
  workflow.md record the contract. 25 sync tests pass.
- Regenerated the config, reran selection with the live Iceberg inventory
  (58 live obsolete tables to drop) and a forced reload of the 12 quoted
  tables (30 tables selected), and relaunched the Iceberg-only pipeline
  without `--resume`. Codex installed-skill refresh was skipped because the
  classifier blocks writes into the Codex home; the owner refreshes those
  copies.

## 2026-10-01 sync run: corrected reload, foreign-key gate

- The corrected Iceberg-only run reloaded all 30 selected tables (including
  the 12 quoted-field tables) and dropped the 58 lifecycle-obsolete brick
  tables; Iceberg read-back verification passed, including the new
  quote-mangling check. The Lakehouse `enigma.coral` namespace now holds the
  14 new bricks and corrected static/system tables.
- The scoped foreign-key audit (91 relationships, 27 source tables) failed 4:
  - `ddt_brick0001722` (isolate_sequence_and_quality_arkin_260921): strain
    FHTAMBA carries the literal string `None` for sample and location. The
    predecessor Brick0001618 had the same value. Registered a bounded
    exact-value correction in `prepare_brick_tables.py` (`"None"` → empty for
    those two columns of that brick only), rebuilt and reloaded the brick with
    a one-table driver run; its 26 relationships pass. The CORAL brick should
    carry a null in its next version.
  - `sdt_gene.sdt_genome_name` → `sdt_genome`: 11,965 legacy Gene rows
    (Gene0000001–Gene0011965) reference `FW300-N2A2.genome` and
    `FW300-N2E2.genome`, names that do not exist in CORAL.
  - `sdt_genome.sdt_strain_name` → `sdt_strain`: Genome0000241 references the
    non-existent Strain `MT66-resequenced` (its sibling copies use `MT66`).
- Prepared `coral_import/static_fk_corrections_20261001/` with guarded AQL
  preflight, update, and verify scripts for the two CORAL defects; the gene
  target genomes need the owner's choice.
- The driver refuses to publish schema references while the scoped
  foreign-key list is non-empty, so publication waits for the CORAL fixes,
  a static re-export, and a resumed run.

## 2026-10-05 legacy gene provenance resolved

- The owner confirmed Genome0000241 should reference Strain `MT66`.
- Traced the 11,965 legacy Gene rows (`MEPIHFMG_`, `ODPJKPKL_`). No EDR
  annotation version or CORAL-copied KBase object carries those locus tags,
  and the N2A2 set spans 166 contigs, which no CORAL Genome has. Scanning
  every KBase genome object named for the two strains across all 284
  accessible workspaces found exact matches in the original CORAL development
  narrative (workspace 24918, `psnovichkov:narrative_1506204990338`): objects
  24918/1451 (`FW300-N2A2.genome`, 2018 PROKKA, 166 contigs, 5,797 features,
  6,309,868 bp) and 24918/1414 (`FW300-N2E2.genome`, 2018 PROKKA, 1 contig,
  6,168 features, 6,919,098 bp), both saved by jmc. Feature-id sets are
  identical to the CORAL gene ids and all coordinates, strands, and contig
  indices match; function text matches except for punctuation/encoding on 32
  and 29 genes. The N2E2 object is the same 6,919,098 bp assembly as the
  FEBA `pseudo6_N2E2` genome (`FW300-N2E2.3`) under a different annotation.
- Updated `coral_import/static_fk_corrections_20261001/`: staged
  `static/Genome_legacy_kbase_additions_20261005.tsv` (two Genome records
  named with CORAL's `<workspace>/<object>` convention), set the AQL update
  targets to those names, extended the preflight to confirm the records, and
  rewrote the README with the evidence and the five-step order.

## 2026-10-05 sync-20261001-151414 completed

- After the owner ran the correction package, the fresh static export shows
  Genome0000241 on Strain `MT66`, the two new Genome records
  (`24918/FW300-N2A2.genome` = Genome0007790, `24918/FW300-N2E2.genome` =
  Genome0007791), and zero gene-to-genome or genome-to-strain orphans
  (Genome 7,769 rows).
- Rebuilt the package (dry run clean, 30 tables selected including the 12
  forced quoting reloads) and ran the full Iceberg-only pipeline without
  resume: 30 tables imported, 62 obsolete brick tables confirmed dropped,
  Iceberg read-back verified 30 row counts and 302 column comments with no
  quote-mangled values, the foreign-key audit passed all 91 relationships
  across 27 source tables, and `publish_schema_references.py` regenerated the
  three repository schema files and verified the 8 dependent skill copies.
- Final Lakehouse state: `enigma.coral` holds all 743 enabled tables with the
  14 new bricks and no lifecycle-obsolete tables. `enigma_coral` (Delta) was
  not updated because the cluster rejects Delta writes; it still carries the
  pre-sync tables and lacks the new bricks and the 62 drops.
- Committed the sync workflow fixes and schema references.

## 2026-10-05 schema docs and skills moved to enigma.coral

- The BERDL MCP API now lists `enigma.coral` (743 tables) and reports that
  schema `enigma_coral` no longer exists, so the Delta namespace is gone from
  the query path as well as the write path.
- `generate_schema_markdown.py` is namespace-aware (default: the run's
  `iceberg_namespace`, `enigma.coral`): the database document is titled for
  `enigma.coral`, states the MCP database value and Spark SQL path, and the
  per-table extracts are headed `enigma.coral.<table>`. Same format as before:
  table descriptions, column descriptions, row counts, and 5 sample rows per
  table. Regenerated from run sync-20261001-151414 and verified byte-identical
  copies in `berdl-mcp` and `enigma-berdl-query`. File names are unchanged.
- Updated `berdl-mcp`, `enigma-berdl-query` (including the FEBA examples),
  `enigma-object-relationships` (skill text and `walk_provenance.py` default
  database), `skills/MANIFEST.md`, the sync skill (Delta retired; recommended
  driver flags `--prefer-env-file --skip-delta-compat`), `schema/README.md`,
  the top-level README, `tools/README.md`, and the CLI tools
  (`get_schema.py`, `get_table.py`, the notebook variants, and
  `tools/walk_provenance.py`) to default to `enigma.coral`.
- Smoke-tested the MCP API against `enigma.coral`: table listing, schema,
  sample, count, and a structured select all work; `walk_provenance.py`
  lists tables and resolves the FAMA brick's producing process. 42 tests
  pass.
- Observation: CORAL's brick converter builds BERDL column names from each
  variable's context, including comment text, so the new phenotype bricks
  carry very long column names (up to 325 characters in `ddt_brick0001734`).
  This is existing converter behaviour, not a sync change.

## 2026-10-05 phenotype bricks version 2

- The owner asked for v2 bricks with the long variable comments moved into
  array context, plus Update Data links. Cause: `convert_bricks.py` composes
  BERDL column names from the variable term plus every context entry,
  including full Comment text, and keeps only the context for object and
  ontology references, so the v1 bricks had column names up to 326 (FAMA) and
  551 (BacAnt) characters and a comment-prefixed `sdt_taxon_name`.
- Wrote `tools/build_phenotype_v2_release.py`: per-brick rules keep short
  variable comments (at most 40 characters) verbatim, replace verbose ones
  with a label of at most 32 characters only where same-typed variables must
  stay distinct, or remove them from unique variables; the full original text
  is appended as an array-level Comment prefixed by the variable. Bricks are
  renamed with `_v2`, the comment-stripped document hash is asserted
  unchanged, the production CheckGeneric runs, and one Update Data process
  row per released brick is written (v1 → v2, 2026-10-05, Environmental
  Atlas, no protocol). The owner clarified mid-way that short distinguishing
  comments should stay; after that revision 40 comments moved across nine
  bricks, GapMind needed no v2 (both comments already short), and all nine
  pass the validator. Package: `coral_import/phenotype_predictions_v2_20261005/`
  with README, `validation/comment_relocation_map.tsv`,
  `files_to_import.txt`, and a notebook-paste `import_to_coral.py`.
- Rule-based preview of the resulting BERDL column names: longest per
  released brick now 35 to 83 characters; FAMA's taxon column becomes `sdt_taxon_name`,
  MIBiG becomes `mibig_accession_sys_oterm_id`, BacAnt strand becomes
  `strand_sys_oterm_id`. Exact names will be confirmed by the sync's prepare
  step after the CORAL import.
- Added `tests/test_phenotype_v2_release.py` (5 tests) and updated the design
  changelog and plan. The v1 build tools still emit the long comments; they
  should adopt the array-level placement before any future data rebuild.

## 2026-10-06 sync-20261006-103240: version-2 phenotype bricks published

- After the owner imported the v2 package, exported static tables (Process
  97,271; 762 Update Data rows), reused 1,502 prior bricks and downloaded the
  nine new ones (Brick0001735 to Brick0001743), and converted them. The
  converter produced exactly the previewed column names: longest per v2 brick
  32 to 83 characters (FAMA 32, RGI 53, BacAnt 69, antiSMASH capability 83).
- The dry run classified the nine v1 bricks as superseded from the explicit
  Update Data rows (792 obsolete); GapMind v1 stays current. Selection: 14
  tables to load (nine v2 bricks, `ddt_ndarray`, `sys_ddt_typedef`,
  `sys_process`, `sys_process_input`, `sys_process_output`) and nine live
  obsolete v1 tables to drop.
- First launch failed at the Spark readiness probe right after the hub kernel
  spawned (12 attempts, nothing written); the relaunch with `--resume`
  passed. All 14 tables imported, nine v1 tables dropped, Iceberg read-back
  verified row counts and comments with no quote-mangled values, the
  foreign-key audit passed, and schema references were regenerated and
  copied into the dependent skills.

## 2026-10-07 Google Drive mirror inventoried against CORAL

- Indexed the NFS mirror of the ENIGMA team drive
  (`/mnt/net/dipa.jmcnet/data/backup/google-drive/enigma_team_drive_data_enigma_backup`):
  25,516 files, of which 8,517 are recursive copies produced by a mirrored
  Drive shortcut (`…/Cone Penetrometer Sampling 2020/…`) and a further ~700
  are duplicate second copies of folders; 16,325 files remain. Opened every
  xlsx/xlsm/docx/csv/tsv (1,559 documents) with openpyxl and zip/xml parsing
  to record sheets, headers, sample rows and hyperlinks.
- No links to `niya` exist; Arkin-lab EDR paths occur only as
  `/auto/sahara/namib/...` strings in two isolate workbooks that CORAL already
  covers. Other link hosts: Google Drive/Docs, KBase narrative ws.41372, Box,
  Dropbox, OU protocol server, GNPS, ESS-DIVE, MassIVE.
- Compared every sensor file name (well, zone, log date) against the 283
  troll/HOBO bricks: all SSO VuSitu/HydroVu logs are covered; gaps are
  `DP06_LT400_20190728_20191206`, `EFPW01` and `EFPW05` 2022–23 downloads,
  the 27 April-2024 pump-test TROLL logs (SSO bricks begin 2024-09/10), and
  LevelTROLL downloads after 2026-05-04.
- Wrote `GOOGLE_DRIVE_DATA_INVENTORY.md`: per-folder tables of document,
  data type, in-document versus linked (with host), and CORAL status, plus an
  18-item gap list. Largest gaps: Spring 2019 lab geochemistry (Adams,
  Chakraborty, Elias, Fields, Hazen AODC, Stahl), 2023–2024 SSO lab data
  (Adams metals, Chakraborty IC/TOC, Stahl isotopes, Baliga NH4/NO2, Hazen
  AODC, Northen metabolomics), CPT probe/lithology/resistivity/water-level
  data, 2024 borescope and manual DTW, 2026 tracer logs, bug-trap/PBR/EVO/
  nitrifying-reactor/one-off amplicon sets, RecycNec and SSOM6SED
  enrichments, GeoChip and ITS, and the PPI datasets.

## 2026-10-08 second Drive mirror compared with the team drive

- Listed `my_drive/DataManagement_ENIGMA/ENIGMA Data` (31,263 files) and
  matched every file to the team-drive mirror by relative path, then by
  basename plus size. 22,490 identical; 177 Google-export size drift; 3,673
  identical files under pre-migration folder names; 10 same-path files with
  different content; 4,913 files absent from the team drive.
- Absent from the team drive and flagged for copying: the third 2026
  bromide tracer injection (`M5-VSZ Injection 20260410`, 12 probe logs plus
  injection DTW metadata; M5-SZ2 log is a duplicate of M5-SZ1), the Fall
  2026 time-series planning workbook (`2026_Timeseries/Fall 2026 Gantt
  Chart.xlsx`, template only), the CPT flow-model folders
  (`source_overlapping/` with model-ready CPT csv tables and Revil
  interpolations, `sub_pflotran_initial/` PFLOTRAN ensemble, 54 GB), two
  AGU 2026 abstracts, and a newer `GenomeSamples_metadata.xlsx` with five
  Plasmidsaurus long-read runs (three strains not in CORAL).
- The My Drive one-off metadata is newer than the team copy but its three
  extra samples are already in CORAL. Four files are newer on the team drive.
- Added section 6 and gap items 19 to 21 to `GOOGLE_DRIVE_DATA_INVENTORY.md`.

## 2026-10-09 Aqua TROLL nitrate-basis release prepared

- Raw VuSitu logs report nitrate as nitrate-N; the CORAL troll bricks labelled
  it nitrate, and the field builder's 0 to 500 mg/L cap had nulled about
  31,000 manual readings at U1-SZ2 and U2-SZ2 plus the HydroVu-only U2-SZ1
  spring 2025 window. Details and the sentinel audit are in
  `/scratch/jmc/field_automated_measurements/AGENT_LOG.md` (2026-10-09).
- Built `/scratch/jmc/field_automated_measurements/generated_continuous_monitoring_261009/`:
  154 replacement bricks (nitrate converted x4.4268 with a brick comment,
  40,159 readings restored, sensitivity column removed, legacy 2019 labels
  canonicalised), all passing CheckGeneric, with Update Data processes and a
  notebook-paste `import_to_coral.py`. After the owner imports it, run the
  `sync-coral-to-berdl` workflow; the Update Data rows will retire the 154
  superseded troll tables in `enigma.coral`.

## 2026-10-09 sync-20261009-134304: Aqua TROLL nitrate-basis bricks published

- After the owner imported the 261009 package, exported the 18 static types
  (Process 97,425 rows, 154 new Update Data rows), reused 1,511 prior brick
  CSVs and downloaded the 154 new bricks (Brick0001744 to Brick0001897), and
  converted them (154 array-context location columns expanded). The dry run
  classified all 154 replaced Aqua TROLL bricks as superseded from explicit
  provenance (946 obsolete, 719 current, no lifecycle gate).
- Live inventory through the MCP API showed 743 tables. Selection: 159 tables
  to load (154 bricks plus `ddt_ndarray`, `sys_ddt_typedef`, `sys_process`,
  `sys_process_input`, `sys_process_output`) and 154 live obsolete tables to
  drop. The Iceberg-only pipeline passed first time: import 23.6 min, 154
  obsolete tables dropped, read-back verified 159 row counts and every table
  and column comment with no mismatches, all 205 foreign-key checks passed,
  schema references regenerated and the 8 dependent skill copies verified.
  `enigma.coral` again holds exactly the 743 enabled tables; a sample of
  `ddt_brick0001853` (U1-SZ2 v3) returns nitrate 3,378 mg/L on 2024-10-10,
  the converted value of the restored 763 mg/L as N reading.

## 2026-10-09 2024 SSO geochemistry import package (Chakraborty IC, TOC/TN; Stahl isotopes)

- Built `coral_import/sso_geochemistry_20261009/` with
  `tools/build_sso_geochemistry_2024_coral_import.py` from the Drive mirror
  workbooks: four Chemical Measurement bricks, all passing CheckGeneric:
  `chakraborty_ic_anions_sso_pump_test_2024` [17 samples x 3 anions x 3
  technical replicates], `chakraborty_toc_tn_sso_pump_test_2024` [17 x 3],
  `chakraborty_ic_anions_sso_pilot_time_series_2024` [38 x 3],
  `stahl_nitrate_isotopes_sso_pump_test_2024` [17 x 2 analytical replicates].
  IC concentrations are ppm as the anion (nitrate as NO3-); zero readings are
  null with a `below, relative=detection limit` flag (18 IC cells, the TOC
  zeros likewise). Dimension and value encodings learned: replicate series
  <ME:0000005> int with count unit and `experimental context=technical
  replicate`; boolean arrays and boolean scalar contexts are 0/1 integers in
  the generics classes; `organic` context must be a boolean scalar.
- Sample mapping: pump-test PRE and POST map to the morning `...ICTOC1` /
  `...ISOTOPES1` and afternoon `...2` CORAL samples (verified by sampling
  times); the M5-SZ3 0/100/200 L series maps to the 2024-03-29 samples. The
  field workbook recorded the 15:02 200 L isotope sample as `ISOTOPES100`, so
  `M5-SZ3-20240329-ISOTOPES200` is added as a static Sample with a Sampling
  process. Time-series rows map by timepoint label (T1 = 09-09, T2 = 09-18);
  the workbook Date Sampled column contradicts the label on six rows (L8
  swapped, L9-SZ1 and U2-SZ1 duplicated), recorded in the build summary and
  brick comment.
- Four Assay Geochemistry process rows (Romy Chakraborty for IC and TOC/TN,
  Kristopher Hunt for isotopes; Subsurface Observatory campaign) link the
  samples to the bricks. Spot checks of eight cells against the workbooks
  match. Awaiting owner import, then sync.

## 2026-10-09 Legacy `ENIGMA Data` folder synced into the team drive

- Compared the legacy My Drive `DataManagement_ENIGMA/ENIGMA Data` tree with
  `3. Data_ENIGMA` and found the legacy folder still in active use (new
  `2026_Timeseries` and `M5-VSZ Injection 20260410` folders, a live
  `GenomeSamples_metadata` Sheet, a 2026-03 revision of the IWC metals
  workbook) while the team-drive copies from the 2025-12-04 migration were
  stale for about 16 files.
- With the Google Drive connector: created the two missing team folders,
  copied 27 files server-side (13 tracer logs and metadata, the Gantt
  workbook, 13 replacements, the barcode mapping into three folders), then
  trashed the 14 stale team copies. Google-native originals arrive as live
  Docs/Sheets rather than docx/xlsx exports. The CPT model tree (4,976 files,
  ~54 GB) was left for rclone. Details in
  `GOOGLE_DRIVE_DATA_INVENTORY.md` section 6.

## 2026-10-09 Lab questions re-derived from the source files

- Six parallel reviews of the workbooks (hidden sheets, formulas, Gallery
  calibration blocks, ICP-MS template legend, scanned field sheets, shipping
  records, READMEs, FTP documents) answered 31 of the 35 draft questions.
  Highlights: Baliga `U/l` is µg N/L (the sheet converts with /14 and
  standards named `1000ugNNO2` read 995.65); Fields R1/R7/R8 roles come from
  the scanned Integrated Sampling Plan; the Stahl `Identifier 1` is
  well_MMDDYY_assay.bottle with R-code = assay number; the IWC SSO-1..28
  crosswalk follows the metadata row order; the 2026-03 IWC metals workbook
  is a value-identical Google re-save; earlier Zhou bricks loaded resampled
  tables, not CleanData; SSOM6SED is Nanopore metagenomics with no amplicon
  tables.
- `coral_import/LAB_QUESTIONS_20261009.md` rewritten: 3 real questions
  (2024-10-14 IC and time-series TOC/TN whereabouts, L8 T1/T2 direction,
  missing colloid ASV fasta), 2 optional confirmations, 7 workbook errors to
  report, and the evidence for every resolved item. Loading decisions added
  as an addendum to `coral_import/IMPORT_PLAN_20261009.md`.

## 2026-10-09 SSO batches A and B import package

- Built `coral_import/sso_batch_ab_20261009/` with
  `tools/build_sso_batch_ab_coral_import.py`: 14 bricks passing CheckGeneric.
  Adams ICP-MS metals for the 2024 pump test [17 x 52], 2024 pilot time
  series [38 x 52, the 2025-09 Final workbook joined by tube number], 2023
  initial well characterization [28 x 52] and 2023 sediment cores [37 x 52,
  mg/kg dry weight with dry mass and digest volume as sample variables];
  variables are Sample - Blank concentration, SD, DL, BEC and a
  below-detection flag for the template's auto-zeroed values. Baliga Gallery
  ammonium (high- and low-range methods) and nitrite [57 x 2] in micromolar
  from the undiluted injections (1+4 re-run where over range; error 30 and
  negatives null with the below flag). Hazen AODC processed and raw bricks for
  the 2024 pump test [17] and the 2023 IWC [28]. Hazen IWC field readings
  [28, 18 variables]. Four Northen GNPS feature tables [770/136/303/220
  features x 42 columns x 2 injections] with extraction blanks and QC as
  control columns and best GNPS library match per feature.
- Static: 28 `<well>-<zone>-<YYYYMMDD>-IWC` samples (depth = screen midpoint,
  time = pump end) with Sampling processes; assay processes for geochemistry
  (5), cell counts (2, protocol hazen-2016-aodc), environment (1) and
  metabolites (4).
- Validator constraints learned: in a heterogeneous brick every data variable
  must be a valid dimension variable (rate and time elapsed are not), `time`
  is string-typed (retention time stored as `time series` in minutes), and
  CheckGeneric resolves units only from
  `/h/jmc/data/enigma/clearinghouse/unit_standalone.obo` (no foot; depth to
  water converted to meters). Null object refs with a control-name
  dimension variable validate.
- 2026-10-12: added an array comment to the four Adams metals bricks stating
  that values (concentration, SD, DL, BEC) are on the original undiluted
  sample basis, backed by a cation/anion charge balance of the 2024 pump test
  against the Chakraborty IC data; package rebuilt, all 14 bricks pass
  CheckGeneric.
- 2026-10-12: shortened batch A/B variable names for the Lakehouse. Variable
  and dimension-variable comments moved to array comments; field readings use
  category start/end and string time variables (pump rate and notes live in
  the Sample descriptions); dissolved-state context dropped; metals keep
  concentration, SD, DL and below (BEC not loaded); Baliga uses short method
  labels (high range, low range) without relative contexts; replicate
  dimensions no longer carry the technical-replicate context. Longest
  generated column name is now 76 characters (was over 200); all 14 bricks
  pass CheckGeneric.
- 2026-10-12: restored a short `relative` context on every flag (metals:
  below detection limit; Baliga: below/above calibration range) and renamed
  the field-reading categories to pump start / pump end so names are
  self-explanatory; rebuilt, 14 bricks pass CheckGeneric.
- 2026-10-12: replaced the invented `-IWC` names. Each of the 28 ports now
  has a whole-pump sample `WELL-ZONE-YYYYMMDD` (carries the sonde readings,
  stored once) plus `-METALS` and `-AODC` bottle samples, all outputs of one
  Sampling process per port (the CORAL typedef only allows Location -> Sample
  for Sampling, so bottles cannot be derived from the pump sample by a
  process). 84 Sample rows, all matching `^[A-Z0-9-]+$`; metals and AODC
  bricks reference the bottle samples; the Adams SSO-n numbering is checked
  against the metadata row order at build time. Sample-naming rule (capitals,
  digits and dashes only; never invent identifiers silently) recorded in the
  coral-ndarray-generation skill. Checked the 2024 and 2025 SSO field bricks:
  apart from bottle volume their per-bottle readings are exact duplicates;
  left as is at the owner's request.
- 2026-10-14: 2023 IWC sonde brick: conductivity, dissolved oxygen and
  temperature for U1-SZ1 and U1-SZ2 (2023-07-03) set to null with an array
  comment (near-zero conductivity, air-saturated oxygen, 25-31 C and heavy
  drawdown indicate air in the flow cell; 2024-25 Aqua TROLL medians 706 and
  4,922 uS/cm). Sonde nitrate taken as nitrate ion per the sheet, with the
  TROLL 9500 as-N default and the 2024 IC comparison recorded in the
  comment. Rebuilt; 14 bricks pass CheckGeneric.
- 2026-10-14: 2023 IWC sonde brick now keyed by well Location, like the Aqua
  TROLL bricks: dimension `environmental sample location` with the CORAL
  Location (`SSO-L7`), the port (`L7-SZ2`), screen-midpoint depth and date;
  linked by one Assay Environment process with the nine SSO well Locations
  as inputs. The whole-pump samples were dropped, leaving 56 bottle samples
  (`-METALS`, `-AODC`), two per Sampling process. All brick and process
  sample references resolve; 14 bricks pass CheckGeneric. Package ready for
  owner import.

## 2026-10-16 Lakehouse sync sync-20261016-152847 and Spring 2019 batch C1 package

- After the owner loaded batch A/B, exported CORAL (Sample +57: the 56 IWC
  bottle samples and ISOTOPES200; Process +45) and downloaded the 18 new
  bricks (Brick0001898 to Brick0001915: the 4 SSO geochemistry and 14 batch
  A/B bricks); all staged sample names resolve in CORAL. Selection: 25 tables
  (18 bricks plus ddt_ndarray, sdt_sample, sys_ddt_typedef, sys_oterm,
  sys_process, sys_process_input, sys_process_output), no drops.
- Built `coral_import/spring2019_batch_c1_20261016/`: Adams 2019 metals
  [45 x 52] (concentration, SD, DL in uM; below = conc < DL, 382 cells) on the
  R92 HNO3 bottles; Chakraborty TC/DOC/DIC/TN/DON/nitrate/nitrite/ammonium
  [45] on the assay-13 filtered VOA bottles (R13, R131 in round 5 with R132
  as an extra process input), nitrate and nitrite as the ion (confirmed by
  the lab's own N conversion formulas), NH4-N converted to ammonium ion,
  zeros null with below flags; Hazen AODC processed and raw [45] from the
  complete 07112019 upload on R6. Added the unregistered
  `MLSB5-2019-04-30-UF-R92` sample (the lab reports MLSB5_043019_9.2). The
  C/N sheet's 'GW-823-E' on two dates is a typo for GW-823-D. All 4 bricks
  pass CheckGeneric; spot checks match.
- Sync sync-20261016-152847: import of all 25 tables succeeded and every
  row count and table/column comment verified, but the quote check failed on
  ddt_brick0001912/13/14 (molecule_description): GNPS exported 8 library
  compound names wrapped in literal double quotes and the batch A/B builder
  kept them. Fixed at the source: the builder now strips one wrapping quote
  pair, and the C1 package carries `_v2` replacements for the three bricks
  with Update Data processes. The FK-check and schema-publication stages of
  this run did not run; the next sync (after C1 is loaded) will drop the
  three superseded tables and complete verification.

## 2026-10-16 enigma.continuous_monitoring pipeline built (not yet loaded)

- Added `continuous_monitoring/`, a daily, append-only lakehouse feed of the
  Hazen HydroVu and LI-COR API data plus the LI-COR CSV exports. There is one
  table per location/zone, with brick column names and comments, and two
  bookkeeping tables (`table_metadata`, `ingest_runs`). API data is always
  used, with no manual precedence. See `continuous_monitoring/README.md`.
- `column_map.json` (37 labels) pairs 253 locally generated brick TSVs with
  their `sys_ddt_typedef` rows, so the column names match the bricks exactly.
- Deployed to `dipa:/data/edr/continuous_monitoring`, with a uv venv. The
  `spark_connect_remote` and `berdl_remote` GitHub repositories are no longer
  reachable, so those packages are vendored from the stout BERIL venv.
- Dry-run backfill: 42 tables and 2,092,629 rows. Compared against all 62
  active API-derived CORAL bricks: 377,528/377,528 brick rows present, and
  2,805,329 values compared. The only differences are nitrate (the bricks
  round to 4 decimals) and the WS3 wind/gust zeros, which are nulled here.
- Not loaded yet. The repo `.env` KBase token is expired (401), and the
  fetcher needs HydroVu and LI-COR credentials. Both go in
  `dipa:/data/edr/continuous_monitoring/credentials.env`, which the user
  must create.
- Moved the monthly CORAL cron job from stout to dipa
  (`continuous_monitoring/run_monthly_coral.sh`); crontab backups are in
  `/h/jmc/crontab_backups/`.

## 2026-10-16 Microtype corrections and ontology update ME:0000506-ME:0000512

- Owner rule, recorded in the coral-ndarray-generation skill (SKILL.md and
  references/model.md "Compound microtypes"): a variable's primary term is
  the quantity measured or computed, later contexts only qualify it, and a
  statistic must name what it summarizes. Standard deviations are now
  `standard deviation; measurement = concentration`; AODC CV and mean per
  field are `coefficient of variation` / `average; measurement = count;
  category = cell`.
- Staged `coral_import/ontology_update_20261016/` (owner installs with
  `install_me0000506_0000512.sh`): retention time ME:0000506, mass-to-charge
  ratio ME:0000507 (unit thomson ME:0000512), spectral library compound name
  ME:0000508, spectral library match ID ME:0000509, spectral match score
  ME:0000510, adduct ME:0000511. Validated with a CheckGenericProduction copy
  compiled against a staged ontology directory.
- Metabolomics features now carry m/z (thomson), retention time, CHEBI
  `molecule from list` matched by InChIKey (129 of 221 GNPS-matched features)
  plus InChIKey and formula as the reference compound, and the GNPS name,
  spectrum ID, MQScore and adduct; GNPS `N/A` placeholders are null.
- The batch C1 package now has 14 bricks: the 4 Spring 2019 bricks and `_v2`
  replacements (Update Data processes) for the 4 Adams, 2 processed AODC and
  4 metabolomics batch A/B bricks; the build asserts their measured values,
  sample references and shapes equal v1.
- Correction: CHEBI:326268 (1,4-butanediammonium, putrescine) is not a
  mislabelled ammonium. All its uses in CORAL (131 exported brick CSVs, 66
  current, the HTCP growth-plate bricks) carry the label
  "1,4-butanediammonium" for a plate compound. Ammonium is CHEBI:28938 in
  stahl_corepilot_acetylene, the Baliga 2024 brick and the C1 C/N brick.
- 2026-10-16 review fixes: Spring 2019 Adams SD now `standard deviation;
  measurement = concentration` (it had its own variable code); sediment v2
  dimension variables are `weight; category = dry sediment digested` and
  `volume; category = digest resuspension volume`; DOC, DIC and DON carry
  `physiochemical state = dissolved` before `organic`, as in
  chakraborty_c_n_27ws. GNPS names: 1 of 221 has a curator remark, 8 are
  contaminant library entries and 3 are tagged TENTATIVE, so no comment
  microtype. Every sediment core has two injections (tr1, tr2) in all four
  runs, separately numbered vials run in randomized order. 14 bricks rebuilt
  and validated.
- 2026-10-16: added ENIGMA Campaign = Subsurface Observatory (as on their assay processes) to the 4 Adams and 4 metabolomics v2 bricks; GNPS adduct and names kept as given.
- 2026-10-16: metabolomics v2 replicate dimension now carries experimental context = technical replicate; comment describes tr1/tr2 as separately numbered vials from the single core aliquot.

## 2026-10-16 continuous_monitoring: moved under the EDR tree; cadence and VZ/VSZ timestamp fixes

- At the user's request, moved the work directory to
  `dipa:/data/edr/field_automated_measurements/continuous_monitoring` and
  recreated the uv venv there. `sync_niya.sh` now excludes
  `continuous_monitoring/{credentials.env,.venv/,vendor/}` (backup
  `.bak-20261016`). `credentials.env` was changed from 644 to 600.
- Fetcher tested with the user's credentials: HydroVu and LI-COR are current
  to within about 40 minutes. The loader dry run ran the full unattended
  proxy chain from dipa. The KBase token expires 2026-10-28.
- Found that HydroVu streams at SSO-L8/L9/M6/U3 interpolate hourly readings,
  each instrument reading at its own minute. The bricks' 15-minute per-day
  phase keeps mostly interpolated values. `cm_build.py` now detects each
  instrument's real reading schedule from slope breaks in 6-hour windows:
  - the threshold is computed per window, readings must recur, and the
    saved schedule is kept while it fits;
  - a dated history is kept in `state/reading_schedule.json`;
  - low-signal channels borrow the hourly minute of another instrument in
    the well.
  In a simulation, partial-day rows agree with the full-day pass more than
  99.7% of the time.
- Lag tests against manual VuSitu logs (`continuous_monitoring/analysis/lag_test.py`)
  show HydroVu Level TROLL VZ/VSZ timestamps are 4 h early, like SZ.
  `cm_build.py` now shifts all SSO HydroVu channels.
- The user deferred the CORAL fixes. They are written up in
  `dipa:/data/edr/field_automated_measurements/CORAL_FIXES_PENDING.md`.
- 2026-10-16: ontology update revised after checking PSI-MS 4.2.6: ME:0000512
  is now `MS1 feature area` (PSI-MS MS:1001844; PSI-MS made "peak area"
  obsolete), `thomson` dropped (deprecated by PSI-MS and IUPAC), and
  `mass-to-charge ratio` kept as the name (owner preference) with synonym m/z
  and dimensionless unit. Metabolomics values are `MS1 feature area`
  [dimensionless unit]; the sample dimension adds `control` = negative
  control (ExCtrl_1-4) or positive control (QC-SDM89-SOPv4). Install script
  hashes updated; 14 bricks rebuilt and validated against the staged ontology.
- 2026-10-16: ME:0000507 renamed to m/z (IUPAC, PSI-MS), synonym mass-to-charge ratio RELATED; install hashes updated; 14 bricks rebuilt and validated.
- 2026-10-16: added OBO xrefs to PSI-MS on ME:0000506 (MS:1000894), ME:0000507 m/z (MS:1000040) and ME:0000512 (MS:1001844); CORAL's loader only types Ref:/ORef: xrefs, so these are inert there; install script checks them; 14 bricks rebuilt and validated.

## 2026-10-19 continuous_monitoring: nitrate is nitrate; cron tunnel and BERDL routing failures

- The user determined that the Aqua TROLL nitrate channel reports nitrate,
  not nitrate-N. `cm_build.py` now sets `NITRATE_NO3_PER_N = 1.0` and writes a
  new nitrate note.
- `fix_nitrate_20261019.py` divides the existing lakehouse nitrate values by
  4.4268, only for rows ingested before 2026-10-19, and fixes the notes in
  `table_metadata`. It refuses to run twice (`ingest_runs`
  `nitrate-not-nitrogen-20261019`). `run_daily.sh` runs it with `--if-needed`
  before each load.
- **Not yet applied.** Since 2026-10-19 BERDL routes Spark Connect sessions
  for user jmc to another user's cluster ("This cluster belongs to
  'praba_kbase'"). This happens from both dipa and stout and with both
  metrics. and spark.berdl.kbase.us. It is a BERDL-side problem.
- Daily cron runs on 10-17, 10-18 and 10-19 fetched but failed to open the
  tunnel. Under cron there is no SSH agent, and the bastion only accepts the
  passphrase-protected `~/.ssh/id_rsa`. Nothing has been appended since
  2026-10-17 01:59Z. Unattended loading needs a user decision on a key.
- CORAL item 0 (undo the Oct 9 nitrate conversion) was added to
  `CORAL_FIXES_PENDING.md`; the user will fix CORAL in another session.
- 2026-10-19: Aqua TROLL nitrate conversion undone: 154 replacement bricks in /scratch/jmc/field_automated_measurements/generated_continuous_monitoring_261019 (nitrate as recorded, mg/L NO3-), Update Data from the 261009 versions; see that repo's AGENT_LOG.
- 2026-10-19 (later): the user chose keychain for the cron tunnel. `run_daily.sh`
  sources `~/.keychain/$(hostname)-sh` (the agent that `~/.cshrc` starts on
  interactive logins) when no agent is set. Tested under a cron-like `env -i`:
  fetch, build, tunnel and JupyterHub all pass. The run stops only at Spark
  Connect, where BERDL still routes jmc to the praba_kbase cluster. After a
  dipa reboot, the user must log into dipa once to unlock `id_rsa`.

## 2026-10-19 CORAL sync after the C1 and nitrate loads; Spring 2019 batch C2 packaged

- Sync `sync-20261019-161321` passed (rerun with `--resume` after a first
  Spark readiness timeout): 175 tables imported to `enigma.coral`, 164 reviewed
  obsolete brick tables dropped (154 Aqua TROLL v1/v2 nitrate bricks and ten
  batch A/B bricks superseded by `_v2`), row counts and comments verified, no
  quote-mangled values, 268 of 268 foreign-key checks passed, schema references
  regenerated and copied to the dependent skills.
- Built `coral_import/spring2019_batch_c2_20261019/`
  (`tools/build_spring2019_batch_c2_coral_import.py`): six bricks (Elias
  ferrozine, Fields counts, biomass production and water isotopes, Stahl
  ammonia oxidation and isotopes, Hazen field readings), four new 2019-03-11
  Fields samples with Sampling processes, and assay processes. All pass the
  staged CheckGeneric; 13 value spot checks match the source cells.
- New ontology update `coral_import/ontology_update_20261019` (ME:0000513
  nanogram per milliliter per day, ME:0000514 biomass production rate) with
  install script; it must be installed before the C2 bricks are loaded.
- Source errors handled: 2019-06-03 delta 18O standard deviations (negative)
  nulled; 2018-03-21 analysis date read as 2019; count date 07.03.18 read as
  2019-07-03; malformed registry IDs (R161-168) ignored by using the WELL
  column; NA field readings for 2019-05-01 Area 3 and round 5 omitted.

## 2026-10-20 continuous_monitoring: BERDL routing fixed; nitrate corrected; caught up

- BERDL fixed the Spark Connect routing bug (jmc → praba_kbase); the report is
  `continuous_monitoring/analysis/berdl_spark_routing_report_20261019.md`.
- Daily run `20261020T002326Z` (cron-like env, keychain tunnel) applied
  `nitrate-not-nitrogen-20261019`: 18 Aqua TROLL tables were divided by
  4.4268, sum checks were OK, and 18 `table_metadata` notes were replaced.
  It then appended 6,338 rows to 34 tables to fill 2026-10-17..10-20.
- Checked against fresh builds from the fixed code: 11,841 pre-fix and 3,295
  newly appended nitrate values all match. No duplicate timestamps.
- `cm_common.load_env_file` now lets `credentials.env` override inherited env:
  the dipa login shell exports an old expired `KBASE_AUTH_TOKEN`.
- 2026-10-20: C2 review changes. Biomass production is now [46 samples x 2] with a
  new `time since sample collection` dimension (ME:0000515, 24 and 48 h,
  category incubation start), carbon is `elemental carbon` (every carbon
  variable in current CORAL bricks uses CHEBI:33415), and Spring 2019 DO carries
  state = dissolved. Added `hazen_field_sso_initial_well_characterization_2023_v2`
  (DO state dissolved; depth-to-water top = top of casing, bottom = water surface;
  port depth top = ground surface, bottom = screen midpoint (confirmed by the SSO Cheat Sheet, screen depths BGS); values identical to
  v1) with an Update Data process. Ontology update is now ME:0000513-ME:0000515
  (`install_me0000513_0000515.sh`, new post-install hashes). 7 bricks pass the
  staged CheckGeneric.
- 2026-10-20: added `pumptest_2025_field_measurements_v2` and
  `oneoff_260609_sample_metadata_v2` (supersede Brick0001603 and Brick0001605,
  Update Data processes) to the C2 package, rebuilt from the loaded brick CSVs
  with values checked identical. Dissolved oxygen = dioxygen + state dissolved,
  nitrate = molecule nitrate, the uninformative "source column" comments
  removed, and the two 2025 pH variables carry instrument = pH meter / Aqua TROLL
  (the sheet's merged header "AquaTROLL Measurements at End" covers columns I-N).
  The 2023 sonde v2 port depth is top = ground surface, bottom = screen midpoint,
  confirmed by the SSO Cheat Sheet (screen depths BGS).
- 2026-10-20: dropped the Stahl 2019 N2O 'concentration' (sheet formula =area/1000, no volume or calibration); the brick keeps N2O delta 15N and delta 18O.
- 2026-10-20: replaced my term 'registry' with '2019 Spring Master Spreadsheet' in all C2 brick comments and sample descriptions.
- 2026-10-20: sonde v2 restructured to [28 ports x 2] with a time series dimension (category pump start / pump end); 8 variables instead of 16, values checked equal to v1 after interleaving; time is a 2-D string variable.

## 2026-10-20 CORAL sync after the Spring 2019 batch C2 load

- Sync `sync-20261020-124617` passed: 16 tables imported (9 new bricks
  Brick0002084-0002092 plus ddt_ndarray, sdt_sample, sys_ddt_typedef, sys_oterm,
  sys_process, sys_process_input, sys_process_output), 3 superseded brick tables
  dropped (ddt_brick0001603, 0001605, 0001902), verification and foreign-key
  checks passed, schema references republished. ME:0000513-0000515 present in
  the exported ontology (hash 2a254f15...).

## 2026-10-20 SSO hydrology package (manual DTW 2024, 2026 bromide tracer tests)

- Built `coral_import/sso_hydrology_20261020/` with
  `tools/build_sso_hydrology_coral_import.py`: `hazen_manual_dtw_sso_2024`
  [37 ports x 6 dates], `hazen_manual_dtw_sso_pump_test_2024` [790 readings]
  and 35 `hazen_temphion_*` probe bricks (tests 1-3), with one Assay
  Environment process per brick. All 37 pass the staged CheckGeneric.
- Not loaded: the raw 2024 pump-test TROLL logs (readme: do not use raw;
  pressure corrections never posted; probes out of water during pumping), the
  two undated PSI pressure logs, and the test-3 "M5-SZ2" file, which is a copy
  of the M5-SZ1 log.
- Repairs: test-1 duplicated DST hour (360 records per probe moved back 1 h);
  test-3 M5-VSZ seconds rebuilt from record numbers (spreadsheet-resaved file).
- Corrected the inventory: the 2024 DTW workbook has 6 surveys, the pump-test
  sheet 790 readings.
- 2026-10-20: withdrew lab question 3 (colloid fasta): SSO.DM.16S.Resamp.Seq.fasta has been on the Drive since 2024-10-08; only the tree file is missing.
- 2026-10-20: sync `sync-20261020-150557` after the SSO hydrology load passed:
  43 tables imported (37 new bricks Brick0002093-0002129 plus 6 system tables),
  no drops, verification and foreign-key checks passed, schema references
  republished.

## 2026-10-20 Tracer clock check; SSO one-off 16S package (D1-D3)

- Probe clock time zones checked: the M5-VSZ Level TROLL (verified clock) shows
  the test-3 injection at 09:40-10:00 EDT as the field log says, and the M5-VSZ
  probe reads a flat 12.4 ppm until 09:17 on its own clock, so the probe was on
  EDT (in EST it would have read flat during the injection). Drive file-save
  gaps (probe last record to save time) are about 64 min for test 2, 77 min for
  test 3 and 131 min for test 1, which places test 2 with test 3 and test 1 one
  hour earlier. The loaded EST/EDT assignments stand.
- Built `coral_import/sso_oneoff_16s_20261020/`
  (`tools/build_sso_oneoff_16s_coral_import.py`): colloids, FTP6 and FTP7 ASV
  16S/count/taxonomy bricks (9, all pass the staged CheckGeneric), 24 Samples,
  Communities and Reads, 1,956 OTUs, 40 Taxa, and Sampling, 16S Sequencing and
  Classify OTUs processes. Colloid "Unclassified" treated as NA; mangled names
  fixed as in the July taxonomy v2 bricks.
- 2026-10-20: corrected the one-off taxonomy method to the ReadMe's "RDP naive
  Bayesian classifier in DADA2, confidence 0.5, SILVA v138.1
  (silva_nr99_v138.1_train_set)" and dropped protocol ning-lui-2021-qiime2 from
  the Classify OTUs rows (that protocol describes the QIIME2 sklearn classifier,
  Silva 138, confidence 0.7). Recorded the user's data-type rule (abundance vs
  assignment, majority wins) and the method-source rule in the
  coral-ndarray-generation skill.
- 2026-10-20: added Protocol `li-ning-2024-dada2-silva138.1` to the one-off 16S
  package (Protocol_additions_20261020.tsv, loaded first) with the ReadMes'
  data-processing text, the amplicon method and a link to the FTP6 ReadMe; the
  24 Classify OTUs rows now cite it. The pump-test ReadMe describes the same
  pipeline with truncation 252/203, so its loaded processes would need their own
  protocol if corrected.
- 2026-10-26: confirmed all 24 one-off filter sample names appear verbatim in SSO_Metadata_One Off Sampling.xlsx (rows 107-148); skill now says to use field-sheet names verbatim when they meet ^[A-Z0-9-]+$ and documents the two SSO naming conventions.
- 2026-10-26: colloid taxonomy brick no longer carries an all-null confidence variable (or the data-variables marker); FTP6/FTP7 keep confidence.
- 2026-10-26: one-off bricks now carry a method only where they differ from the protocol (count bricks: resampling depth); 16S and taxonomy bricks have none. Skill records the rule.
- 2026-10-26: removed Zhou Lab internal sample IDs from the one-off count-brick comments and sample descriptions (user: don't refer to lab internal IDs); skill updated.
- 2026-10-26: relaxed the skill rule: ask before recording lab-internal IDs in CORAL (default leave out).
- 2026-10-27: with the user's OK, staged the one-off 16S package on the CORAL hub:
  scp of all 18 files in `coral_import/sso_oneoff_16s_20261020/files_to_import.txt`
  (6 static TSVs, 3 process TSVs, 9 brick JSONs) to
  `coral-enigma.jmcnet:/home/coral/prod/data_import/data/`; none existed there
  beforehand, and all 18 sha256 checksums match the local files. Not imported yet.
- 2026-10-27: with the user's OK, loaded the one-off 16S package into CORAL by
  running its 19 import cells in a separate session kernel on the hub
  (log: `coral_import/sso_oneoff_16s_20261020/reports/hub_import_log.txt`). No
  errors ("Can not create a collection for type ..." is the loader's normal
  message). A fresh static export confirms 1 Protocol, 40 Taxa, 1,956 OTUs, 24
  Samples, 24 Communities, 24 Reads and 72 new processes; the Classify OTUs rows
  cite li-ning-2024-dada2-silva138.1. `upload_new_data.ipynb` was not edited.

## 2026-10-27 Zhou Lab 16S protocol fix package

- Built `coral_import/zhou_16s_protocol_fix_20261027/`
  (`tools/build_zhou_16s_protocol_fix.py`, template
  `tools/zhou_16s_protocol_patch_template.js`): two new Protocols from the
  pump-test (v20240722) and sediment (v20230726b) ReadMes; 40 16S Sequencing and
  40 Classify OTUs processes for the 2024 pilot time series, whose Reads had no
  processes; and an arangosh script that patches the protocol of 14 pump-test and
  37 sediment Classify OTUs processes from ning-lui-2021-qiime2. Not staged or
  loaded yet.
- 2026-10-27: with the user's OK, staged the three protocol-fix files on the hub
  (checksums verified) and ran its three import cells in a session kernel (log:
  `coral_import/zhou_16s_protocol_fix_20261027/reports/hub_import_log.txt`). A
  fresh export confirms both new Protocols and the 40 + 40 pilot time-series
  processes (Classify OTUs -> Brick0000477/478/479, protocol
  li-ning-2024-dada2-silva138.1); Process rows 97,758 -> 97,838. The 51
  pump-test/sediment processes still cite ning-lui-2021-qiime2 until the user
  runs the arangosh patch.
- 2026-10-27: at the user's request, ran `patch_classify_otus_protocols.js` with
  arangosh on coral-enigma.jmcnet (ENIGMA_PROD, root; password from .env
  ARAGOSH_PASSWORD via a 0600 config in a private temp dir, deleted afterwards).
  Dry run 51/51/0, then --apply: 14 pump-test processes now cite
  li-ning-2024-pump-test-dada2-silva138.1 and 37 sediment processes
  fan-ning-2023-dada2-silva138.1; recheck shows 0 pending. Backup:
  `coral_import/zhou_16s_protocol_fix_20261027/reports/classify_otus_protocol_patch_backup_2026-10-27T20-44-53-610Z.json`.
- 2026-10-27: per the user, created `upload_new_data_claude.ipynb` on the CORAL hub
  (/home/coral/prod/notebooks) as the single record of Claude's hub actions: today's
  two imports (cells with their outputs) and the arangosh protocol patch note. Future
  imports append to it automatically (runner `hub_tools/run_import.py`).
- 2026-10-27: sync-20261027-134534 completed (status passed, 21:12–21:24 UTC) with the refreshed
  KBase token. 808 live tables before; 21 reloaded: Brick0002130–0002138 (SSO one-off 16S) plus
  ddt_ndarray, sdt_asv, sdt_community, sdt_protocol, sdt_reads, sdt_sample, sdt_taxon,
  sys_ddt_typedef, sys_oterm, sys_process, sys_process_input, sys_process_output. No obsolete
  drops. Verification: 817 enabled tables present, 0 row-count or comment mismatches, 1113
  obsolete absent; foreign keys 98/98 passed; schema references regenerated.
- 2026-10-27: started D4 (RecycNec, `Enrichments/RecycNec/`). Findings before building: parent
  `20251210_L7-SZ2_Isolations` has no CORAL sample (only 20251208-L7-SZ1/SZ2-UF-R1/R2 geochem
  bottles; no Drive field record for 2025-12-10 L7, though TROLL downloads show crew at L8/L9 that
  day). Run Bri_1-2 (192 libraries, 1,466 ASVs, sequenced 2026-02-13/03-25) mixes RecycNec (167)
  and Hasan's Ground-Water-Cell-Wall-Enrichments (25). Defects: duplicate ID
  cntrl-pyruva-7Ana-2-T4 (IT061/F1 and IT065/F5; F5 is probably the missing 7Aer-2-T4),
  cntrl-pyruva-7Aer-1-T3 filed under the cell-wall campaign, Recyc-Arthro-7Ana-1-T4 has no reads,
  15 names with "/" or spaces, one Location_1 typo (L7-SZ). Two taxonomies: SINA SILVA 138.2 (Jen,
  used for SSOSTOR) and sintax RDP v18 (Morgan). Awaiting user decisions.
- 2026-10-27: started D6 (27-well bug traps). Sources: Zhou `V210507ASV` (55 libraries = 54 traps +
  starting-material control; resampled 13,313 reads/trap, ~2,400 ASVs; QIIME2 2019.7, DADA2,
  silva-132-99-515-806 nb classifier, no matching CORAL protocol), field log and sample log "Bug
  Traps" sheets (EU05, GW-835, FW106 x 6 deployment weeks x 4/6/8-week deployments; the IDs' "Rep" is
  deployment length, not a replicate), and Adams ICP-MS bug-trap sediment metals (mg/kg, 54 traps +
  control, 3 technical replicates). No bug-trap Sample/Community objects exist in CORAL. The plan's
  "284 samples" was the metadata sheet's row count. FW106 6.3 material partly went to the MSU PBR
  experiment (D7).
- 2026-10-27: D6 scope expanded per user to D6 + Adams bug-trap metals + D7 (Fields PBR). Findings:
  trap fill = "local", dried, sieved, autoclaved FRC sediment (FTP, Walker bug-trap manuscript
  draft, 2025 poster); its collection site is not documented anywhere found (question for Katie
  Walker). Trap depth estimate: the AT600 sondes sat 15.5/15.4 ft (EU05), 20.5/20.9 ft (GW-835)
  and 40.5 ft (FW106) below top of casing (TROLL bricks 1931/1932/1936/1937/1934, sensor depth +
  DTW); minus stickup (2.58/1.32/0.41 ft) = 12.9, 19.2-19.5, 40.1 ft BGS; well bottoms 20.22,
  20.78, 45.0 ft BGS. D7: reactors 1-3 inoculated from traps 1.6.3/2.6.3/3.6.3 (retrieved
  2019-12-02), run at MSU Jan-Apr 2020; 51 effluent + 3 filtered effluent + 9 endpoint sediment
  libraries (58 amplified), QIIME2 2019.7 / SILVA 132, raw table only.
- 2026-10-27: RecycNec parent samples found. FTP_One-Off Sampling.docx request 16 (Bri Finley,
  Aim 2.1.1, fresh vs recycled necromass enrichments) and SSO_Metadata_One Off Sampling.xlsx
  (request 16 rows): 20251208-L7-SZ1-UF-R1/R2 and 20251208-L7-SZ2-UF-R1/R2, 250 mL each,
  "Enrichments", Bri Finley, shipped 2025-12-08. All four are already in CORAL (Sample0004571-4574),
  so the "20251210_L7-SZ2_Isolations" inoculum label is not a separate sampling. Answers RecycNec
  email questions 1-2 except which of the four samples fed which bottles.
- 2026-10-27: built `coral_import/27ws_bug_traps_20261027/` (D6 + D7 + Adams bug-trap metals) with
  `tools/build_27ws_bug_trap_coral_import.py`: 7 bricks (all CheckGenericStaged OK), 54 Samples,
  112 Communities, 54 Reads, 3 Conditions, 173 OTUs, 38 Taxa, 1 Protocol; headers match the
  typedef and every FK/process/brick reference resolves against the 2026-10-27 export plus staged
  names. Starting-sediment control kept as an ID-less column/row (SSOSTOR style). Choices: clean
  (not resampled) bug-trap counts because the lab's resample came from the raw table and dropped
  the control; SILVA 132 ranks D_0-D_5 as in Brick0000012; trap duration as "time since
  inoculation" (time elapsed is not a valid dimension variable). Awaiting brick review.
- 2026-10-28: per the user, made `time elapsed` (ME:0000122) a valid dimension/dimension variable
  in COMO (`coral_import/ontology_update_20261028/`; .obo +2 property lines, .txt `*` marker) and
  installed it on stout (hashes 75f9ed58…, 193ff72d… verified). Bug-trap count brick now uses
  time elapsed (weeks) for deployment length; sample descriptions carry the Hazen trap ID
  (e.g. "Hazen Lab trap 1.1.1"). Package rebuilt, 7/7 CheckGeneric OK against the patched COMO.
  Pending: copy COMO to coral-enigma and reload there.
- 2026-10-28: COMO patch copied to coral-enigma (hashes verified) and reloaded with
  `toolx.upload_ontologies()` via the hub record notebook; OTerm confirms ME:0000122 is now a
  dimension/dimension variable. Three benign aro/UBERON duplicate-index errors (terms exist from envo).
- 2026-10-28: added COMO term ME:0000516 `baseline control` (child of control; package
  `coral_import/ontology_update_20261028_baseline_control/`), installed on stout and coral-enigma,
  reloaded on the hub and verified in OTerm. Bug-trap count and metals bricks now mark the starting
  sediment as baseline control; the `description` dimension variable was dropped (one value only).
  Package rebuilt, 7/7 CheckGeneric OK.
- 2026-10-28: bug-trap metals brick now carries the per-element method detection limit (ppm in the
  digest, unconverted, from the FINAL sheet's "DL (final) (ppm)" row) as a molecule-dimension
  variable; Te's workbook value is 0.0 although 6 Te results are <DL, so it is null with a note.
  Taxonomy source comment corrected (clean file shows SILVA order 11-24 as '24-Nov' in 7 ASVs).
- 2026-10-29: per the user, removed long variable contexts from the bug-trap package (detection
  limit 229 chars, ASV confidence 50 chars; deployment contexts shortened to "deployment", reactor
  date to "sampling"); the explanations moved to brick-level comments. Added the rule (contexts
  become Lakehouse column names; keep them to a word or two) to the coral-ndarray-generation skill
  guardrails. Rebuilt, 7/7 CheckGeneric OK.
- 2026-10-29: per the user, reactor count brick remodeled as [634 ASV x 30 community x 3 replicate]
  (replicate series, context technical replicate, as in Brick0000464): 30 reactor Communities
  (24 effluent PBR<n>-<date>, 3 -FILTERED, 3 -SED) instead of 58; 32 empty cells are null (incl. the
  2 failed libraries). Filtered effluent now has its own sample type. Spot checks against
  V012522.esv.table.txt match; 7/7 CheckGeneric OK.
- 2026-10-29: loaded `coral_import/27ws_bug_traps_20261027` into CORAL from the hub record notebook
  (static files renamed `*_additions_27ws_bug_traps_20261027.tsv` to avoid clobbering the protocol-fix
  `Protocol_additions_20261027.tsv` already in data_import/data; 19 files scp'd, hashes verified). All
  20 cells ran clean. Fresh export verifies 1 protocol, 38 taxa, 173 OTUs, 3 conditions, 54 samples,
  84 communities, 54 reads, and 223 processes (54 Sampling, 30 Enrichment, 84 16S Sequencing,
  54 Classify OTUs, 1 Assay Geochemistry) linking Brick0002139-0002145.
- 2026-10-29: sync-20261029-174321 passed: 20 tables loaded (Brick0002139-0002145 plus ddt_ndarray,
  sdt_asv/community/condition/protocol/reads/sample/taxon, sys_ddt_typedef, sys_oterm, sys_process and
  its input/output tables), no obsolete drops; row counts and comments verified, foreign keys checked,
  schema references regenerated. D6/D7 and the two COMO changes are now in enigma.coral.
- 2026-10-30: refreshed GOOGLE_DRIVE_DATA_INVENTORY.md (status column on the section 5 gap table;
  stale per-section cells now point at the loaded packages). Started CPT batch: Hazen AODC on 32 CPT
  sediments (the "894 rows" in the inventory was wrong; the sheet's "Cells/ml" is cells per gram by
  its formula) and Chakraborty water-extractable DOC on 30 sediments (Northen extraction, ppm in
  extract). All map to existing CORAL CPT samples; DOC has two depth typos (CPT10 C 605 for 305,
  CPT63 B 387.35 for 382.35).
- 2026-10-30: CPT depth review (no CORAL change). CORAL's CPT sample names and depths both came
  from CPT_SED_full_data_05032021.xlsx, whose Depth(decimal ft) column is misaligned for 7 rows
  (CPT15<->CPT59 crossed, CPT21-A and CPT56C copied from neighbours). Names (tube labels, Oct 2020)
  and Putt's metadata/dissertation agree for CPT15 A/B, CPT21 A, CPT59 A/B. CPT56C: CORAL 0.91 m
  is wrong, true value 549 (name) or ~510 (Putt). CPT47 B/C: CORAL 11.49/13.53 m and the labels
  are impossible (refusal 10.76-11.2 m, one 45 cm core at 883-945 cm per Putt, Fig. 5.2). Written
  up in coral_import/CPT_DEPTH_REVIEW_20261030.md with a recommendation to confirm with Putt/Walker
  before editing. Sources copied to scratchpad cpt/depth/ (cross_tab.txt).
- 2026-10-30: CPT depth review extended with an independent texture test (dissertation Table 5.2
  particle size vs Fugro SBT at each candidate depth; Jinwoo Im's notebooks only re-use Putt's
  metadata). Supports the names in every testable case, never the compilation-sheet depths, and
  549 over 505 for CPT56C. Review doc now carries a proposed depth-only correction table for the 7
  samples; awaiting the user's decision.
- 2026-11-02: CPT depth review revised. The five CPT15/21/59 sheet depths are the five label
  depths sorted and misattached (Putt-independent); CPT56C's 91 cm belongs to CPT56DSED-ZV-D91.
  CPT47 B/C correction withdrawn: labels and the sheet (typed in feet) agree on 37.7/44.4 ft,
  wells within 5 m are bored to 47-51 ft, only Putt says 883-945 cm; CORAL keeps its values pending
  confirmation. User to email Jinwoo Im (plain-text draft with Drive links).
- 2026-11-02: user emailed Jinwoo Im about CPT47; all CPT depth corrections (6 known + CPT47 B/C)
  deferred until his reply so they are patched together. Pending list recorded in memory
  (coral-fixes-pending) and in coral_import/CPT_DEPTH_REVIEW_20261030.md. Continuing with the
  CPT AODC/DOC package (joins on names, not depths) and the EDR images folder.
- 2026-11-02: scanned the Drive mirror for image data (1,170 files, 13.8 GB) and wrote
  coral_import/IMAGE_COLLECTION_PLAN_20261102.md: proposed `edr/images/<lab>_<subject>_<technique>/`
  with a manifest driving the Lakehouse link rewrite; existing sets (95 Walian isolate EM, 70 Hazen
  AODC micrographs incl. 4 CPT, 57 core photos) plus pending sets (173 Walian groundwater EM, 45
  Spring 2019 AODC, 11 CPT sediment TEM + 1 thin-section dm4, micro-CT 10 slices + 405-slice stack,
  101 CPT field photos). Awaiting the user's review before touching the EDR.
- 2026-11-02: built dipa:/data/edr/images/ (walian_isolate_em 95, hazen_aodc_micrograph 70 incl.
  the 4 pending CPT files, hazen_core_photo 57; manifest.tsv, README, scripts/), verified every
  file's size against CORAL's Image records, retired isolate_images/ (one staging duplicate
  checked and removed), updated index.html. Added `image_repository_link` to coral_metadata.py:
  sdt_image.link now comes from the manifest and the build fails on an unmapped Image. Started
  sync_berdl.sh to mirror the EDR to MinIO (log in scratchpad sync_berdl_images.log).
- 2026-11-02: loaded the CPT package into CORAL (Brick0002157-0002159, Image0000219-0000222, 2 assay
  processes) and, per the user, 4 Image processes (Sample -> Image) for the micrographs; notebook
  now 91 cells. The export also contained the user's 2026-10-30 isolate update (Brick0002146-2156
  superseding 11 bricks, +58 strains, +26 genomes, +40 reads, +9 conditions). Lakehouse sync
  sync-20261102-154352: 25 tables loaded; the first verify failed only because the 11 superseded
  tables were still present (drop run blocked by the permission classifier, then a relative-path
  bug); re-running with drops. User rule recorded: always drop obsolete tables (memory
  lakehouse-drop-obsolete). run_sync_pipeline.py now resolves a relative --drop-table-file
  against the run directory.
- 2026-11-02: sync-20261102-154352 passed on the third run: 25 tables (CPT bricks 2157-2159, the
  user's isolate update bricks 2146-2156, sdt_image with EDR links, sdt_strain/genome/reads/
  condition, sys_* tables), 11 superseded isolate brick tables dropped, foreign keys clean after a
  bounded capitalization correction for Brick0002146 (one FW305-130 condition name; same defect as
  its predecessor Brick0000510, should be fixed in the isolate-update builder), schema references
  regenerated. Image provenance processes for the 4 CPT micrographs loaded (next sync picks them up).
- 2026-11-02: EDR mirror pass1 finished (10.8 GiB transferred, incl. images/). Verified in MinIO:
  all 222 manifest files present with matching sizes, no extras, and all 222 sdt_image links in
  the synced Lakehouse table resolve to a MinIO object (scratchpad minio_images.tsv).
- 2026-11-03: EDR mirror (sync_berdl.sh, started 2026-11-02 15:30) finished all three passes at
  23:57; MinIO now holds the full `images/` tree (228 objects: 222 image files, manifest, README,
  4 scripts). Correction to the 2026-11-02 note: sync_berdl.sh only runs `rclone copy` and has no
  delete stage, so the retired `isolate_images/` prefix (99 objects: the same 95 TIFFs now under
  `images/walian_isolate_em/`, plus manifest.tsv and 3 script files now under `images/scripts/`)
  is still in the bucket. Nothing in the Lakehouse references it (all 222 sdt_image links resolve
  under `images/`); removal left for the user's OK.
- 2026-11-03: per the user, added a fourth stage `pass3-delete-removed-files` to
  dipa:/data/edr/sync_berdl.sh: a Python walk of the source with the mirror's exclusions (shared
  with the symlink-stage builder as `walk_source`) is compared with `rclone lsf` of the bucket;
  objects absent from the source are deleted with `rclone delete --files-from-raw`. Guards: empty
  source or remote listing aborts; more than MAX_DELETE (default 2000) objects refuses and leaves
  LOG_DIR/edr_delete_removed_files.txt for review; `--delete-dry-run`, `--no-delete`,
  `--start-at pass3`. Dry run against the live bucket (2,456,967 source files, 2,473,504 objects,
  2h10m, mostly the listing through the SOCKS tunnel): 16,598 objects to delete, all old paths of
  genomes since moved to genome_processing_withdrawn (12 GW821-FHT05* genomes, FW101-FHT13B04,
  and the superseded FW106-PBR-LB-2-11.1 assembly), whose withdrawn copies are already mirrored.
  Correction to 2026-11-02: `isolate_images/` was never removed from the EDR (99 files; the TIFFs
  and scripts are byte-identical to the images/ copies), so it is still mirrored. Deletion of
  the 16.6k objects and removal of isolate_images/ await the user's OK (MAX_DELETE must be raised
  for the one-off cleanup).
- 2026-11-03: Lakehouse sync sync-20261103-153558 passed: 4 tables reloaded (sys_process +4 rows:
  the CPT Image processes Process0223181-0223184 and the user's edited Isolation processes
  Process0154916/0154922; sys_process_input/output; sdt_strain with two strains flagged
  "obsolete; renamed to GW822-..."), no new obsolete bricks, 45/45 foreign keys, schema references
  republished. 827 live tables before; all 1,927 bricks reused from the prior run.
- 2026-11-03: bucket cleanup run finished 16:51: 16,699 objects deleted (16,598 withdrawn-genome
  duplicates, 99 isolate_images/, 2 stale sso_staging __pycache__ files), no rclone errors.
- 2026-11-03: compared niya's EDR master (/auto/sahara/namib/home/gtl/enigma-data-repository; all
  other niya paths are symlinks to it) with dipa:/data/edr via a full `rsync -avn --itemize-changes`
  dry run in copy.sh's direction plus a script-file inventory. Dipa-side changes a plain copy.sh
  would overwrite: sync_berdl.sh and index.html (both mine), and 45 live continuous-monitoring
  files (fetch/hydrovu + licor JSON for 2026-10-28, state/*.json, hydrovu combined CSVs for
  2026-08 and 2026-10) whose niya copies are stale snapshots. Only on dipa: images/ collection and
  sso_staging/code/. Only on niya: isolate_images/ (99 files) and 4,315 new genome_processing
  files (17 genomes) plus run_antismash-8.0.pl edited today. Recommended copy.sh with -u and
  --exclude /isolate_images/; dry-run output in scratchpad niya/rsync_dryrun.txt.
- 2026-11-04: per the user, copied dipa-only files to niya's EDR master: sync_berdl.sh, index.html,
  images/ (228 files) and field_automated_measurements/sso_staging/code/ (18 files, __pycache__
  excluded; only credentials.env.example, no secrets). User is deleting isolate_images/ on niya
  and will run copy.sh (recommended with -u).
- 2026-11-04 (later): added `toc_tn_anions` to enigma.sso_staging (144 rows, Chakraborty TOC/TN +
  IC anions on the ANIONS samples; commit b37a0e5), then source-header column comments + drift-as-alert
  in both namespaces (commit 77aa204; 64 sso + 220 cm comments synced once by hand). Deployed to
  dipa code/ and rsynced the same code dirs to niya's EDR master (sso_staging/code: 7 files,
  continuous_monitoring/code: cm_load.py + README.md; md5 verified) so copy.sh will not revert them.
- 2026-11-04 (evening): remodeled `picarro_gas` for TWO Picarro G2508 analyzers (A ORNL-EA-031620,
  B ORNL-EA-007299; Kris's README updated 10-28, confirmed by Katie/Kris) after my one-instrument
  reading proved wrong: new `instrument` column (serial), dedup key (epoch_time, instrument), port
  assignment kept as code and published as `instrument_port` (24 rows), build cross-checks signature
  vs assignment (conflicts HELD + email ACTION), per-analyzer last-reading line, ddt_brick notes
  (NH3_dry = A only, O2_% = B only). Live migration: `sso_load.py --add-columns` (new deliberate
  flag; the daily run no longer ALTERs tables silently), `sso_migrate_instrument.py` backfilled all
  945,384 rows (659,190 A / 286,194 B, 0 null, keys unique), 8 comments synced, zero drift after.
  Deployed to dipa and niya.
- 2026-11-05: naming review of enigma.sso_staging with the user, applied live: `location` ->
  `well_port` in all four data tables (CORAL's "location" is sdt_location), `well` dropped,
  `instrument` -> `picarro_serial`, new `reference_channel` (Std/N2/Drierite; well_port NULL on
  those 213,301 rows), `channel_type` dropped; `instrument_port` dropped (assignment stays in
  sso_schema); `ddt_brick` replaced by `column_typedef`, a mirror of sys_ddt_typedef (51 rows:
  variables + dimension variables with COMO terms, FK, CORAL dump string, + molecule/context/note;
  sample_registry excluded). Loader now refuses a reused ingest_run_id. `sso_migrate_20261105_names.py`
  (dry run, apply, VERIFY OK), 10 comments synced, zero drift. Deployed to dipa and niya.
- 2026-11-05 (evening): datetime review across continuous_monitoring + sso_staging. All three stores
  (cm, CORAL bricks, picarro_gas) already use ISO 8601 + Eastern offset strings; the problems were
  format drift and zone-less columns. Applied live (`sso_migrate_20261105_datetimes.py`, VERIFY OK):
  picarro_gas.time_series_datetime normalized to the 29-char millisecond form (was 25/32 chars from
  Python isoformat), firesting_datetime given the row's offset in the same form, sample_date ->
  YYYY-MM-DD in field/registry/toc (CORAL `date` form), new field_metadata.pump_on_datetime /
  pump_off_datetime (sample_date + clock time, America/New_York; COMO datetime in column_typedef,
  now 53 rows), loader takes first/last on the parsed instant (min_by/max_by) instead of string
  min/max (mis-sorts in the fall-back hour). 7 comments synced, zero drift. Source check: the CSV's
  TIME equals EPOCH_TIME in Eastern on all 945,384 rows; Firesting DateTime is a separate clock
  within +/-30 s. Deployed to dipa and niya. Note: hazen_aquatroll600_sso_u2_sz1 has only a few
  readings/day since 2026-10-02 (cm side, not touched).
- 2026-11-06: join/redundancy review of enigma.sso_staging with the user, applied live
  (`sso_migrate_20261106_links.py`, VERIFY OK; 11 comments synced; load 20261106T213736Z-links OK).
  New `field_draw_id` (YYYYMMDD-<well-port>-HHMM of the pump start, e.g. 20261006-L7-SZ1-0832):
  primary key of field_metadata, FK in sample_registry (matched by date + well-port; several draws
  -> NULL + SAMPLE DRAW AMBIGUOUS email ACTION + state/draw_overrides.json) and in result tables.
  Dropped as derivable/constant: field sample_date, pump_time_on/off; registry assay_token,
  source_sample_id; toc source_sample_id, storage_condition, timepoint, sample_date, well_port, zone;
  provenance everywhere (always label + source_file; toc source_file now carries the sheet name).
  Kept deliberately: well_port (CORAL's SSO bricks carry it as a dimension variable) and timepoint
  (survives a schedule slip) in registry + field. Result tables = keys + measurements. Oct 6
  overrides written with the user's OK (no need to ask Kris/Katie): U1-SZ1 all 11 samples -> 0831
  draw (second row 0.4 L "No samples collected"); M4-SZ1 F01/F8 -> 0941 recollection (5 L filter
  draw), other 9 -> 0841. Live: 2,783 of 8,090 samples linked (the rest are future slots or
  unlogged draws), 0 orphans, 144/144 toc rows linked, column_typedef 46 rows, zero drift. One
  failed run row (20261106T213637Z-links, table_metadata asked toc for sample_date) left in
  ingest_runs. Deployed to dipa and niya.
- 2026-11-11: continuous_monitoring L9-SZ2 depth correction (Shekhar's Mission Control follow-up). Data
  check from the staging TSVs (BERDL down): U2-SZ2 / U3-SZ1 last readings 2026-09-24 10:00 / 09:53,
  L8-SZ1 nothing real since 10/10 (stray rows 10/23, 10/28, 11/06-07 with 57-59 C and >3000 uS/cm are
  junk), L9: both sondes off 09/23, afterwards SZ2 depth-to-water 4.07 ft shallower than SZ1 (pre: SZ1-SZ2
  -0.15 ft n=5430; post 09/24-11/06: +3.92 ft n=893; residual 0.17 ft = normal zone spread). Implemented
  corrections.json `offset_ranges` (+4.07 ft on L9-SZ2 depth from 2026-09-24, open-ended) in cm_build
  (value + offset, stats, table_metadata note), `fix_offset_20261111.py` (one-off UPDATE of rows ingested
  before deployment, ingest_runs-recorded, --if-needed), step added to cm and combined run_daily.sh,
  README. Deployed (cutoff 2026-11-11 23:26 UTC) and applied live once BERDL returned: 954 values +4.07,
  sum check ok, post-fix hour-aligned SZ1-SZ2 = -0.15 ft (= pre-service), 0 uncorrected rows, recorded as
  ingest_runs l9-sz2-depth-offset-20261111. Flagged: L9-SZ1 dropped 1.7 ft at 2026-11-07 10:00
  (T17 sampling day) and is sparse since; not a reference after that.
- 2026-11-11 (later): L8-SZ1 cleanup. The 20 stray rows since 10/11 (56-60 C, 3,000-4,800 uS/cm) passed the
  builder's generic filters (temperature < 60 C, conductivity has no upper bound). A global conductivity cap
  is NOT viable: M4-SZ2 legitimately reads up to 25,500 uS/cm (p99.9 24,800), U1-SZ2 7,300. Done instead:
  corrections.json null_ranges entry l8-sz1-dead-sonde-20261111 (all six channels from 2026-10-11,
  open-ended); fix_offset_20261111.py generalized to offset AND null entries with `--all --if-needed`
  (both run_daily.sh); applied live: 20 rows x 5 channels nulled (pH already NULL), 28,170 pre-10/11 rows
  untouched; cm_build skips all-NULL rows, so no further L8-SZ1 junk is appended. Noted, not acted on:
  M5-SZ1 Sep 2026 has 54 readings > 30 C (max 58 C, service period) and M4-SZ2 Jun 2026 227 readings
  > 30 C (max 32.6) -- candidates for review with Shekhar.
- 2026-11-11 (later still): user confirmed those are out-of-water periods. Survey (temperature > 25 C,
  groundwater p99 <= 22.6 C) found four episodes: M4-SZ1 2025-10-23..11-03 (1,070 rows, sonde lifted),
  M4-SZ2 2026-06-06..15 (578), M5-SZ1 2026-09-22..30 (68, intermittent between real readings), M5-SZ2
  2024-10-12 (1). Implemented a generic rule instead of entries: corrections.json `air_readings`
  (id air-readings-20261111, table prefix hazen_aquatroll600_, max_water_temperature_c 25): cm_build
  drops the whole row (stats air_readings_dropped, standing note per table); the fixer's kind "air"
  nulled every measurement column on those 1,717 live rows (recorded in ingest_runs). README updated.
- 2026-11-12: field sheet gained `In-field Cond (uS/cm)` (email NEW COLUMN; empty so far). Added
  `field_metadata.conductivity_microsiemen_per_centimeter` after ph_ph (COMO conductivity ME:0000124,
  uS/cm ME:0000295 -- same name as the Aqua TROLL tables; no instrument token in the name, note says
  in-field meter), source header in FIELD_KNOWN_SOURCE, typedef 47 rows. Live via `--add-columns`
  then a normal load (run 20261112T155422Z-cond); zero drift. Commit bf50c81, deployed to dipa/niya.
- 2026-11-13: Kris's 2026_11_12 gas export (1.68M rows to Nov 9; today's run appended 729,350, table
  1,674,734) adds a `Picarro` column: "System A (2561-JFAADS2075)" / "System B (3699-JFAADS2191)"
  (label, multiplexer unit, Picarro analyzer id -- JFAADS = G2508 model code; nothing in our records
  contradicted it, so Kris was not asked). Agrees with the NH3_dry/O2_% signature on 100% of rows. No new
  lakehouse column (same fact as picarro_serial): the export column is now the primary attribution
  (prefix match on "System A"/"System B"), the port assignment and signature remain cross-checks (disagreement
  -> held, GAS PORT MOVED? now says what the export claims), an unknown prefix -> held + new ACTION
  GAS UNKNOWN ANALYZER; older exports use the old rules unchanged (verified identical on the 10/28 file).
  GAS_INSTRUMENTS carries export_prefix/picarro_id/multiplexer_id; picarro_serial comment synced.
- 2026-11-17: morning ACTIONs. (1) HELD 140 toc rows: the lab's 2026-11-12 workbook update (144 -> 284
  rows) writes Date Sampled as MMDDYYYY from the 10/22 rows on (MMDDYY before); the id/date cross-check
  mangled it. Fixed (sheet_date_yyyymmdd accepts both), 270 rows stage, 126 new results loaded (run
  20261117T192226Z-tocdates; toc now 270 rows, 15 dates x 18 well-ports, all linked to draws). Still held,
  legitimately: EFPW02/EFPW03 anion results on 10/06, 10/14, 10/20, 10/26, 11/01 (the manifest lists EFPW
  only for NitrateIso/Nitrite/WaterIso/pH, every 6 days from 10/08 -- no Anions assay, and 10/06 is not even
  a manifest EFPW date), plus Rain-101026/110126 and 'PL Runoff'-101026/110126 (non-well samples). Needs
  Katie: add those samples to the manifest (or model rain/runoff separately). (2) KBase token: the user's
  new token went into the repo .env but the pipeline reads dipa's credentials.env; the old token was
  revoked when the new one was made (Spark auth failed). The auto-mode gate blocks me from touching
  credentials.env; the user's `!` commands in bash syntax silently fail (login shell is tcsh) -- a bash
  script path run via `!` works (scratchpad copy_token.sh). New token valid to 2026-12-17.
- 2026-11-18: sonde data quality, continuous_monitoring. (1) U2-SZ1 pH question: around Nov 1 pH is 4.6-4.7
  (not 0/NULL); real 0.0 values start Nov 6 inside a fault state (temp pinned 19.8-20.1 C, cond 11-99,
  NO3 19-46 vs water 18.0-18.4 C / cond >= 1,631 / NO3 >= 184), one sonde, same HydroVu parameter stream
  (no duplicates, no SZ2 params). Also U2-SZ1 since its 10/14 return reads like SZ2's water (pH 4.5,
  cond ~1,900) while U2-SZ2 is silent since 9/24 -> swap/move question for Kris; sonde pH disagrees with
  the field meter by >1 unit. (2) corrections.json gained `sentinels` (per-entry ids; equals/below) and
  `null_rows` (per-instrument row filter); fixer handles both. Applied live: pH=0 -> NULL (347 values,
  6 tables); U2-SZ1 rows with cond<100 from 10/14 dropped (55); conductivity<1 uS/cm -> NULL (45,298
  values, 14 tables; M4-SZ1 cell dead since 9/24, 20,280); ORP<-10000 -> NULL (2). (3) Sentinel scan of
  every column since Oct 1: open questions -- DO exactly 0.00 (L9-SZ2 100%, U1-SZ2 100%, M5/M6 >80%:
  anoxic or dead RDO cap?), WS3 soil water content negative (1,057 rows), L9-SZ1 nitrate 0.0 on 55%.
  Meeting outcomes: 'PL' = parking lot; rain + runoff samples to be added to the manifest. Commits
  d9cb6aa, 9f8a338; deployed dipa+niya.
- 2026-11-04: CPT physical data survey started. CORAL has 110 CPT locations (the inventory said 40;
  corrected). CPT_full_data.xlsx Location sheet (108 bores, `CPT-01`/`CPT10SED` style) matches
  102 of them exactly by coordinate after name normalization; the five `CPT{26,59,63,69,73}SED`
  rows are CORAL's `CPT26BS/59CS/63AS/69AS/73AS` (same coordinates), and `CPT-65` (8.68 m probe
  bore with a ProbeData profile) has no CORAL location (only `CPT65S`). ProbeData: 50,035 rows,
  94 bores (Borehole, Depth_M, Friction, Piezo, Ratio, SBT, Tip).
- 2026-11-05: CPT physical package loaded. Designed with the user: Fugro raw CSVs (94 bores, 28,589
  readings) as source; compound microtypes (pressure/method=CPT tip resistance, pressure/method=CPT
  sleeve friction, water pressure/method=CPT piezocone u2/relative=atmospheric pressure); soil behavior
  type as oterm_ref values from the new robertson_soil_behavior_type.obo (SBT, 27 terms, registered in
  the hub upload_config, CheckGenericProduction and the sync prefix map); COMO ME:0000518 ton per square
  foot; friction ratio dropped (derived, clipped at 10); per-bore brick with datetime (ISO, -04:00),
  instrument/category=serial number, depth to end of sounding, ground elevation; water levels from the
  AREA 3 field master with Putt's renames, 7 of 81 rows excluded (5 undefined "TG" datum, 2 FW114 phantom
  ports), elevations left to Brick0001698 (Putt's TOC elevations agree with it to 0.05 ft; the 2 ft
  discrepancies were against the older FvN workbook). Ontologies installed on stout and coral-enigma and
  reloaded (notebook now 103 cells); Brick0002160-0002162, Location0000598-0000605, Protocol0000070-71,
  Process0223185-86 verified by AQL. tools/build_cpt_physical_coral_import.py; Lakehouse sync started.
- 2026-11-05: sync-20261105-153237 export named every soil-behavior-type value `null <SBT:...>`: the CORAL
  web service resolves term names from an in-memory ontology index built at startup, so a newly registered
  ontology file is invisible to it until the service restarts (a new term inside an existing ontology,
  ME:0000516, exported fine). Patched /h/jmc/src/CORAL/convert/spark-minio/convert_bricks.py
  (`extract_values` takes the OBO term map and replaces an empty/"null" exported name with the OBO name;
  three call sites pass `term_map`), reconverted Brick0002160-0002162 and re-ran the dry run and table
  selection (11 changed tables, no obsolete drops). The coral-enigma CORAL service still needs a restart
  before the CORAL UI shows the SBT names.
- 2026-11-05: Lakehouse sync sync-20261105-153237 passed: 11 tables (ddt_brick0002160 28,589 rows,
  ddt_brick0002161 94, ddt_brick0002162 72, ddt_ndarray 1,930, sdt_location 604, sdt_protocol 71,
  sys_ddt_typedef, sys_oterm 7,241 incl. the 27 SBT terms and ME:0000518, sys_process and links),
  66/66 foreign keys, no obsolete drops, schema references republished. ddt_brick0002162 has 72 of the
  brick's 74 readings: CORAL's CSV export omits all-null data cells (FW-101-50 and FW-102-20, 'NW') and
  convert_bricks.py emits only exported data rows, so dimension entries whose every value is null vanish
  from every Lakehouse brick table (long-standing behaviour, raised with the user).
- 2026-11-05: converter fix for all-null dimension entries (per the user): convert_bricks.py now emits a
  row for every dimension entry missing from CORAL's data block (dims 2..N for heterogeneous bricks, all
  dims otherwise; `_dmeta_only_row`), capped by MAX_NULL_FILL_ROWS = 1,000,000 so the four giant sparse
  ASV count tables (Brick0000014/451/464/476, 145M absent cells) stay sparse with a warning. Regression:
  Brick0000077/0002157/0000053 unchanged, Brick0002162 72 -> 74, Brick0002093 (2024 SSO DTW) 136 -> 222.
  Scan of the 806 current brick tables: 51 are short of their brick's shape; 47 rebuild candidates
  (719k rows to add) listed in sync-20261105-153237/ingest/null_fill_rebuild_candidates.txt.
- 2026-11-06: sync-20261105-153237 re-run after the converter fix: ddt_brick0002162 now 74 rows (the two
  'NW' readings present with null depth), 66/66 foreign keys; the other ten tables reloaded unchanged.
- 2026-11-06: investigated the "sparse" ASV count tables with the user: zeros are stored and exported
  (Brick0000476: 79.6M zero cells; the normalized v3 writes 0.0); the absent cells are the replicate-2/3
  slices of communities run once, written as explicit null by DumpOTUJSON6.java by design. Decision:
  the converter fills every absent dimension entry with an all-null row except entries explained by an
  empty (other dimension, replicate series) index pair; the 1M-row cap is gone. Rule implemented in
  convert_bricks.py (`_replicate_dims`, `_absent_entries`), documented in the sync skill; 46 brick tables
  to rebuild (giants unchanged by construction).
- 2026-11-06: replicate rule verified (10-brick regression incl. Brick0000014: unchanged, 12.4M
  replicate slots left out, 84 s); prepare_brick_tables.py gained --force-convert-file; the 47
  short bricks reconverted (37 gain rows: 34 existing tables + the 3 CPT bricks already loaded; 10 had
  only replicate gaps and are unchanged); pipeline started for 45 tables.
- 2026-11-06: rebuild sync fixes on the way: (1) run_sync_pipeline.py Spark readiness probe timeout
  45 s -> 180 s (a cold BERDL session took 109 s to answer SELECT 1; two runs died there without
  writing); (2) the reload of ddt_brick0000081 (hazen_field_100ws) failed with CAST_INVALID_INPUT: three
  "tracking number" comment columns hold 12-digit values in columns inferred as int (the original load
  predates ANSI casts); convert_bricks.infer_scalar_type now returns "long" when any integer exceeds
  int32 (declared int -> inferred long counts as compatible), giving LongType/BIGINT; only that brick is
  affected among the 45 changed tables.
- 2026-11-06: rebuild sync passed (sync-20261105-153237, run 6): 45 tables (37 brick tables now at
  the brick's full shape minus never-run replicate slots, e.g. ddt_brick0001670 670,980,
  ddt_brick0002093 222, ddt_brick0000081 209 with three BIGINT tracking-number columns; plus the 8
  static/system tables), 168/168 foreign keys, schema references republished.
- 2026-11-06: image tranche. Findings: the full pilot-core micro-CT data (14 ALS 8.3.2 reconstructions,
  2,160 slices each, 742 GB, tomopy scripts) are in ~/data/enigma/walian/microCT (Peter Walian's HDD,
  Dec 2019; /h is 100% full) - being moved to dipa:/data/edr/images/walian_sediment_microct/ by an ssh
  pull on dipa (ipa's uplink caps at ~7-9 MB/s, ~1 day); "Gregs messing around" copies deleted per the
  user. The dm4 is a 2024 Tecnai low-mag image of "E16A2 grid A6" (unknown sample; not loaded). Spring
  2019 groundwater EM = Walian/Hazen R11 bottles; Peter's 2020-04-17 "GW imaging stats.xlsx" (from the
  mailbox) became Brick0002163. The 36 numbered AODC images = sample numbers of the upload workbook
  (user agreed). Package coral_import/walian_images_20261106 loaded: Samples MLSB5-2019-04-16/04-30/
  05-14-UF-R11 (Sample0004848-50), Protocol0000072-74, Image0000223-0000353 (131), Brick0002163,
  Image processes (11 TEM, 24 micro-CT, 51 groundwater, 45 AODC) + Assay Cell Counts; notebook 114
  cells. EDR: 152 files copied on dipa, 131 manifest rows (in_coral), 14 stack folders pre-created;
  README updated. coral_metadata.load_images_manifest accepts directories.
- 2026-11-06: sync-20261106-140801 for the image package: first run failed on sdt_image because the
  micro-CT stack sizes (5.7e10 bytes) overflow INT; coral_metadata.schema_type now maps CORAL `int` to
  BIGINT for static/system tables (seven sdt_* tables with int columns reload once with the new type).
  The manifest check also needed the ten selected slices placed in the EDR stack folders ahead of the
  rsync (identical files; rsync skips them).
- 2026-11-06: sync-20261106-140801 loaded all 15 tables but failed the FK gate on a pre-existing CORAL
  defect: SDT_Assembly Assembly0000241 (MT66-resequenced.contigs) -> Strain "MT66-resequenced" (does
  not exist; twin of the Genome0000241 fix of 2026-10-01). With the user's OK applied the guarded
  one-row AQL update (strain -> MT66) via a hub session kernel, verified 0 orphans, recorded it in the
  notebook; coral_import/static_fk_corrections_20261106. Re-exporting for a fresh sync run.
- 2026-11-06: sync-20261106-145216 after the Assembly correction: sdt_assembly reloaded (3,427 rows),
  1/1 foreign key, schema references republished (the image package's tables went in with
  sync-20261106-140801: ddt_brick0002163 60 rows, sdt_image 353 incl. 14 stack links to EDR folders,
  sdt_sample 4,731, sdt_protocol 74, process tables; seven static tables now BIGINT-typed). Micro-CT
  copy to dipa at ~18 MB/s; verification, local deletion, niya replica and the EDR->MinIO mirror follow.
- 2026-11-07: 2024 SSO colloidal borescope. COMO patch (velocity ME:0000519, azimuth ME:0000520, micrometer
  per second ME:0000521; wind speed under velocity, wind direction under azimuth; median/minimum/maximum gain
  is_valid_dimension_variable because a heterogeneous brick's data variables validate as a dimension) installed
  on stout and coral-enigma and reloaded with toolx.upload_ontologies (the three benign UBERON errors only).
  Package coral_import/sso_borescope_20261107 loaded: Brick0002164 (39 flow vectors), Brick0002165 (52,036
  particle tracks), Protocol0000075, Process0223319; notebook 125 cells. Design per the user: no Samples, key =
  Location + port + depth BGS + date (no description join), BGS only with casing height kept, statistics from the
  36 software summaries (workbook 02-26 rows hold averages; M4-SZ2-24 mislabelled), nine logs have 1-4 more lines
  than the summary's data points (M5-SZ2-26 02-26: 5,588 vs a 4,096 cap).
- 2026-11-07: micro-CT move completed. The dipa copy (/data/edr/images/walian_sediment_microct, 14 RECON
  folders, 30,268 files, 792.7 GB) verified against the home copy by per-folder counts/bytes and spot
  checksums; the whole EDR images/ tree replicated dipa -> niya
  (/auto/sahara/namib/home/gtl/enigma-data-repository/images, 4 h at ~50 MB/s) and verified per folder;
  then ~/data/enigma/walian/microCT deleted (ipa /h now 97%, 769 GB free). EDR->MinIO mirror
  (sync_berdl.sh) started on dipa afterwards.
- 2026-11-10: Brick0000450 zhou_lab_27_well_survey_ASV_16S found to be a row-identical duplicate of Brick0000015
  zhou_27ws_ESV_16S (re-dumped Sept 2024 for the combined OTU list and uploaded in hub notebook cell 23 despite
  the log's "don't upload again"); withdrawn with the user's OK (coral_import/withdraw_duplicate_brick0000450_20261110,
  notebook 128 cells). The next sync drops ddt_brick0000450. Sync change staged for that sync: campaign and
  personnel array context no longer materialized as columns (sync-coral-to-berdl/CONTEXT_COLUMNS_PLAN_20261110.md).
- 2026-11-10: 2017 Pilot Core ITS + GeoChip loaded. Ontology update ontology_update_20261107_corepilot installed on
  stout and coral-enigma (COMO ME:0000522 microarray probe name, ME:0000523 gene symbol, hybridization intensity
  flags; PROCESS:0000054 Microarray Hybridization; new GEOCHIP ontology, 254 terms incl. 55 ChEBI xrefs, registered
  in the hub upload_config.json as `geochip`); reloaded. Note: the scratchpad validator dir had symlinks into
  stout's ontology dir, so the process ontology reached stout early on 2026-11-06 (harmless, now replaced by a copy).
  Package corepilot_its_geochip_20261107 loaded: Brick0002166-0002170, Protocol0000076-77, 53 Reads, 10,820 Taxa,
  1,330 OTUs, ITS Sequencing / Classify OTUs (53 each) / Microarray Hybridization processes; notebook 145 cells.
- 2026-11-10: sync-20261110-162303: 116 tables reloaded (5 new bricks incl. the 5.15M-row GeoChip table; 101 brick
  tables without the campaign/personnel context columns; sdt_taxon, sdt_asv, sdt_reads, sdt_protocol, sys tables),
  ddt_brick0000450 dropped, 213/213 foreign keys after disabling Spark broadcast joins in check_foreign_keys.py
  (the first FK run failed with "Not enough memory to build and broadcast the table"). Only Brick0002146 keeps
  campaign/personnel columns (real variables); 329 current bricks keep sdt_location_name.
- 2026-11-11: FEBa/fitprivate update to the 2026-10-21 release (work driven from
  /scratch/jmc/fitprivate-rbtnseq, which also refreshed `enigma.fitprivate` to all 150 organisms).
  New `tools/build_feba_update_coral_import.py` stages only changed organisms; package and record in
  `coral_import/feba_20261111/` (README there). Loaded to production CORAL in three verified stages:
  Genome0007818 `GW456-12-10-14-TSB1.4` (Sphingo3, new), 4,967 Genes, 334 Conditions,
  TnSeq_Library0000070, Brick0002171-0002177 (five `_v3` fitness bricks, the Sphingo3 brick, and
  `feba_tnseq_condition_metadata_20261111`), Assay Fitness Process0223428, Update Data
  Process0223429-0223434. New genome files and one manifest row published to niya's EDR master by
  the user's instruction; dipa, local EDR copy and MinIO mirror not updated. CORAL-to-BERDL sync
  not run yet.
- 2026-11-11: sync-20261111-183230 (run from the fitprivate session with a copy of sync_prep.sh, PREV sync-20261110-162303):
  16 tables imported (ddt_brick0002171-0002177, sdt_condition, sdt_gene, sdt_genome, sdt_tnseq_library, ddt_ndarray,
  sys_ddt_typedef, sys_process and its input/output tables), six superseded FEBa brick tables dropped
  (ddt_brick0001674, 1699, 1704-1707), 81/81 foreign keys, schema references republished. The exported FEBa bricks
  have full [genes x conditions] shape and match the fitprivate source; all 4,179 metadata-brick conditions resolve
  in enigma.fitprivate.experiment.
- 2026-11-11: EVO injection (Memory campaign), FWB-306 sediment chemistry and the Brick0000007 replacement
  (`coral_import/evo_memory_brick7_20261111`, builder `tools/build_evo_memory_brick7_coral_import.py`, decisions in
  `coral_import/EVO_MEMORY_PLAN_20261111.md`). Loaded on the hub: Brick0002178 hazen_field_post100ws_v2 (supersedes
  Brick0000007: correct ChEBI terms, full-precision values from the Drive workbook, scientific-notation bug fixed,
  January 2015 metals and floor values left out, EVO rows moved out), Brick0002179/2180 FWB-306 sediment extractable
  analytes and soil properties (UGA soil report), Brick0002181 EVO geochemistry (58 samples; published Table S1 with
  day -6 metals halved and the day-15 FW215/FW216 swap corrected, plus log-derived temperature, redox, Cl, PO4 and
  injection wells), Brick0002182-2184 zOTU sequences/counts/taxonomy (10,216 x 136). Static: 76 Samples, 136
  Communities, 169 Reads, 2,086 OTUs, 58 Taxa, 2 Protocols; processes 76 Sampling, 136 Filter, 169 16S Sequencing,
  Classify OTUs, 2 Assay Geochemistry, Update Data. COMO: ME:0000524-0000527 (lime buffer capacity, cation exchange
  capacity, meq/100 g, ppm CaCO3 per pH unit; `coral_import/ontology_update_20261111_sediment`). Sample moves by
  guarded AQL: 14 samples GP01-30/GP03-29 -> GP01-18/GP03-19, twelve renamed; the first import stopped at 18 Filter
  processes because SYS_ObjectTypeID still held the old names (fixed, remainder loaded). sync-20261111-195223 (PREV
  sync-20261111-183230): 19 tables imported, ddt_brick0000007 dropped, 258/258 foreign keys, comments and row counts
  verified. Open: the Lakehouse table of Brick0002179 has 232 of 320 rows (the converter skips blank
  analyte-replicate pairs as "replicate not run"); user to choose between a superseding brick with a below-limit
  flag, a converter change, or leaving it. The Drive log workbook used for precision
  (`evo_memory_2017_source/ORNL_Field_Sampling_Requirements_Responses.xlsx`) is not committed (requesters' contact
  details); copy it from the team Drive `FRC Sample Request Logs/` to rebuild.
- 2026-11-12: Brick0002185 hazen_sediment_extractable_fwb306_2015_v2 supersedes Brick0002179 (same measurements plus a
  below-detection-limit variable, so the Lakehouse table keeps all 320 rows; the converter drops blank
  analyte-replicate pairs of a one-variable brick as "replicate not run"). sync-20261112-152215: ddt_brick0002185
  imported (320 rows), ddt_brick0002179 dropped, verification and foreign keys passed. ChEBI review of all bricks:
  `coral_import/CHEBI_MIXUP_REVIEW_20261112.md`; replacement bricks for the 160 affected current bricks built and
  validated by `tools/build_chebi_term_fix_coral_import.py` (not loaded yet).
- 2026-11-13: ChEBI term corrections loaded: 160 replacement bricks Brick0002186-0002345 (`coral_import/chebi_term_fix_20261112`),
  each the hub's stored brick with only the wrong or imprecise molecule terms replaced, one Update Data process per
  brick; all 160 verified on the hub (same shape, linked once). Group A: Brick0000059/62 (XRF), 72/73 (Adams core
  pilot), 81 (100WS field; "butyryl group" confirmed as bromide against the survey's Br values). Group B: phosphorus(.),
  uranium(0), L-valine/L-asparagine/L-histidine/glycine residue. sync-20261113-102740: 166 tables imported, 160
  superseded tables dropped, row counts and comments verified. Adams element table in
  `tools/build_sso_batch_ab_coral_import.py` now uses phosphorus atom.
- 2026-11-13: FW305 sediment core (2013) and FWB-306 Chakraborty Lab sediment properties loaded
  (`coral_import/fw305_core_20261113`, builder `tools/build_fw305_core_coral_import.py`, sources in
  `coral_import/fw305_core_2013_source`). 54 Samples FW305-01-00 … FW305-08-00 at FW-305 (depth = bottom of each core
  section, date 2013-05-29 = well completion; Sampling processes Elias Lab, Natural and Synthetic Ecologies).
  Brick0002346 elias_sediment_anions_iron_fw305_core_2013 (54 x 33: moisture, Fe2+/Fe3+, 15 anions and organic acids
  in µM with a below flag each; empty cells are non-detects), Brick0002347 adams_metals_fw305_core_2013 (54 samples x
  64 isotopes x 3 instrument runs, mg/kg, below flag; isotope mass as molecular weight, gas mode as presence of
  helium as in the core pilot bricks), Brick0002348 chakraborty_sediment_properties_fwb306_2015 (8 x 8: pH and
  nitrate mean/SD, organic carbon, freeze-dry moisture replicates). sync-20261113-162127 (PREV sync-20261113-102740):
  3 brick tables and 7 system tables imported, no drops, 59/59 foreign keys, verification passed. Found on the way:
  the two "bioreactor" samples at FW-305 (Sample0002965/2966) come from Fields Lab laboratory glass-bead biofilm
  reactors fed FW-305 groundwater (MicroParticle campaign; reactors sacrificed the week of 2014-06-09), not from
  sediment; their material, depth and descriptions are left as they are for now at the user's request.
- 2026-11-18 (evening): Terry: the 25 C air rule only works in summer. Investigated year-round signals on the
  full history (daily aggregates of all 20 Aqua TROLL tables + raw archive). Findings: oxygen jumping to
  saturation, conductivity halving and 4-10 ft water-level swings are NOT lift-out signals here -- every big
  storm (2024-11-14, 2025-10-28, the L7/M4 winter events) does all three in several fracture-fed wells at
  once, and the L7-SZ1 "winter exposures" I suspected are cold storm recharge (DTW 10.4 -> 3.9 ft in a day,
  12 C, cond 150, recovering over a week). The M4-SZ1 Oct-2025 "lift-out" signature on those channels is the
  2025-10-28 storm seen in every neighbour; only its >25 C temperature was unique (sonde indoors). What IS a
  clean year-round signal: a flat zero on the pressure channel (depth 0.00: M4-SZ2 Jan 10-16 and Feb 13-Mar
  13 2025 with no DO/cond; L7-SZ1 and M6-SZ2 2025-08-20..21 lying in the shade at 17-24 C, which the 25 C
  rule missed). Implemented corrections.json `out_of_water` (id out-of-water-20261119) applied by NEW
  cm_out_of_water.py to the LIVE tables after each load (the decision needs whole days; the loader appends
  partial days), re-evaluating the last 21 local days, idempotent, only ever nulls more: depth <= 0.1 ft ->
  depth NULL (storm peaks never came within 0.33 ft of the surface); temperature outside 8-25 C -> temperature
  NULL (water is 14-21 C, 10.6 after winter storms); a sonde-day with >= 50% of readings outside the band, or
  >= 50% with zero depth AND a temperature swing > 2 C, is an air day -> every channel of those readings
  nulled, ACTION "CM OUT OF WATER" in the daily email (cm_report section + combined_report item), recorded in
  ingest_runs (<run>-out-of-water). Days with < 3 readings are not judged. cm_build no longer drops hot rows
  (air_readings removed from corrections.json, fixer kind "air" removed); the build writes the rule into the
  table notes. Step added to BOTH run_daily.sh after the load (non-fatal). Live: restore_air_rows_20261119.py
  rebuilt the 4 blanked tables' days from the raw archive and restored the non-temperature channels of 89 of
  the 1,717 rows the 25 C rule had blanked (M5-SZ1 Sep 2026: temperature spikes to 150 C between normal
  readings, depth steady 11.2-12.0 ft, DO 0 -- a sensor fault; M4-SZ2 2026-06-06/07 first 20 hot readings;
  one row each M5-SZ1/M5-SZ2 2024-10-12); the real lift-outs (M4-SZ1 10/23-11/03, M4-SZ2 6/09-6/15) stay
  blank (recorded restore-air-rows-20261119). History pass (--since 2024-01-01, recorded out-of-water-
  20261119): M6-SZ2 2025-08-20/21 26 readings and L8-SZ1 2024-10-03 3 readings (0.4 C) nulled on every
  channel; 3,084 zero depths nulled (3,050 = M4-SZ2 Jan-Mar 2025, temperature kept: it tracks the storm
  cooling seen at M4-SZ1 so the sonde was probably in the well with a dead pressure sensor and no DO/cond
  -- ask Shekhar), 1 cold temperature (L7-SZ1 2024-12-20, 6.4 C). No storm day flagged. Dry runs reviewed
  before applying; second pass nulls nothing. Not detectable from a sonde's own channels (documented): a
  sonde in a bucket at room temperature, or hanging dry inside the casing in winter -> null_ranges when the
  field team reports it. Deployed to dipa and niya.
- 2026-11-19: Monitoring update loaded (`coral_import/monitoring_update_20261117`, builder
  `tools/build_monitoring_update_coral_import.py`; 134 bricks Brick0002349-0002482). New: DP06 Level TROLL 2019, 2025 pump
  log (COMO ME:0000528 flow rate, `coral_import/ontology_update_20261117_flow_rate`), WS3 2022-05..2024-05 (rain-only brick
  + full brick), WS2 2019-06..07, EFPW01 HydroVu export (3 bricks; nitrate drift noted), EFPW05 direct download (clock
  Eastern, not the export's Central). Replacements (Update Data each): 5 HydroVu Level TROLL bricks +4 h (two with the depth
  relabelled), 3 WS3 bricks with wind speed/gust blank after 2025-03-26 18:30, 109 Aqua TROLL bricks with total dissolved
  solids in parts per thousand (was parts per trillion), conductivity and derived values blanked where the sensor reports
  its floor (<0.1 uS/cm; 25,662 readings in 23 bricks, 6 of them not otherwise replaced), 2 weather bricks 2018-19 with the
  mislabelled mmHg pressure set to inHg. sync-20261119-211840 (PREV sync-20261113-162127): 140 tables imported, 125
  superseded brick tables dropped, row counts and comments verified, 186/186 foreign keys. WITHDRAWN: item 2 of the EDR
  `CORAL_FIXES_PENDING.md` (the API minute series at L8/L9/M6/U3 is not interpolated; compared with the L8-SZ2 manual log
  and scanned over all raw files) - the EDR file now carries a status table. Open for the continuous-monitoring feed (not
  changed): hourly thinning at those four wells, floor conductivity readings, the "parts per trillion" column name. Open for
  the next manual bricks: builder corrections (item 3), deployment depths that are below top of casing. The first ontology
  reload lost its websocket after 10 minutes and was cut off (term collection checked intact); reloads now go through
  scratchpad `hub_tools/run_long.py` (kernel thread + polling).
- 2026-11-24: Monitoring update 2 loaded (`coral_import/monitoring_update_20261124`, builder
  `tools/build_monitoring_update2_coral_import.py`): Brick0002483-0002487. New: EFPW03 direct download 2023-04-01 to 05-09
  (5,434 readings, clock Central as labelled, confirmed against the HydroVu brick) and EFPW06 direct download 2023-01-18 to
  05-09 (15,970 readings, clock Eastern as labelled, not checkable); both add nitrate. Replacements (Update Data each):
  Brick0001232 (EFPW03 HydroVu) ending where the download begins; Brick0002351 and Brick0002352 (WS3, Area 3 LI-COR export)
  with the clock corrected - the export is on Eastern Standard Time all year and had been read as local time, so 47,245
  daylight-saving readings were one hour early (my error in the 2026-11-19 load; found by comparing the export with the API
  data of late May 2024). sync-20261124-131101 (PREV sync-20261119-211840): 10 tables imported, 3 superseded brick tables
  dropped, row counts and comments verified, 56/56 foreign keys. The first two sync attempts stopped at login because the
  KBase SOCKS tunnel (port 1338) was down; the user restarted it. `continuous_monitoring/RELAY_NOTE_20261124.md` lists five
  findings for the continuous-monitoring feed (same WS3 clock error, hourly thinning at L8/L9/M6/U3, floor conductivity,
  "parts per trillion", smaller items); the user relayed it to that session.
- 2026-11-25: Taxon spelling cleanup, in place at the user's direction (`coral_import/taxon_spelling_20261125`): four Taxon
  records renamed by guarded AQL to lower-case "incertae sedis"; nineteen taxonomy brick files overwritten in
  `coral-enigma:/home/coral/prod/data_store` with only taxon names replaced (252 retired spellings -> the kept, space-spelled
  record); originals in `/home/coral/prod/data_store_backup_taxon_spelling_20261125`; verified through CORAL. No Update Data
  processes (IDs unchanged). sync-20261125-104240 (PREV sync-20261124-131101) with forced re-download/reload of the 19 brick
  tables plus sdt_taxon: 20 tables imported, 70/70 foreign keys. `sync_prep.sh` in the scratchpad now takes FORCE_BRICKS /
  FORCE_TABLES for in-place edits. Not yet done: deleting the 252 retired Taxon records (23 superseded bricks still use them).
- 2026-11-25 (later): Taxon spelling cleanup part 2 (`coral_import/taxon_spelling_20261125/part2`), in place: 121 Taxon records
  renamed (spaces for underscores that stand for a space, NCBI capitalisation: lower-case "incertae sedis", `Candidatus Genus`),
  6 NCBI ids copied to kept twins, 25 brick files edited in data_store (19 current, 6 withdrawn; 76,052 cells), 252 retired Taxon
  records deleted (16,201 left, no spelling duplicates). Underscores that are part of an identifier (619 names) kept. Checked the
  Taxon table and the 19 bricks as re-downloaded from CORAL against the plan cell by cell (also round 1 retroactively: 69,978
  cells, no unexpected change). sync-20261125-121532 (PREV sync-20261125-104240): 20 tables reloaded, 108/108 foreign keys.
  Note: brick downloads write object references as `name <name>`.
- 2026-11-25 (afternoon): Bioreactor samples Sample0002965/2966: descriptions only, updated in place by guarded AQL with the
  reactor provenance from Kothari et al. 2021 (`coral_import/bioreactor_sample_descriptions_20261125`); depth, date, material
  and package left as recorded at the user's decision. sync-20261125-134831 (PREV sync-20261125-121532): sdt_sample reloaded,
  download differs in those two descriptions only, 3/3 foreign keys. Cleanup round finished (Taxon duplicates done; no builder
  in the repo writes "residue" terms).

## 2026-12-11 Backfill note (entries from here to 2026-12-11)

- The sections below were written on 2026-12-11 in one pass, at the user's request, from git history, the package
  READMEs under `coral_import/`, `GOOGLE_DRIVE_DATA_INVENTORY.md`, `data_catalog/`, the sync run directories, the
  memory notes and the user's messages in the session transcript. They were not written at the time of the work.
  Transcript times are UTC; dates here are Pacific time.
- What the log already held: the last *heading* is "2026-10-27 Zhou Lab 16S protocol fix package", but dated bullets
  under it continue to 2026-11-25 (bioreactor sample descriptions). Two sessions appended there (the CORAL import
  thread and the continuous_monitoring / sso_staging thread), so those bullets are not in strict date order: the
  2026-11-11 to 2026-11-18 lakehouse bullets sit before the 2026-11-04 CPT bullets. Nothing above was edited or moved.
- What the backfill adds: (1) an index of the bullets already logged for 2026-10-27 to 2026-11-25, so they can be
  found by topic; (2) items from that period that sources show but no bullet records; (3) everything from
  2026-12-01 to 2026-12-11, which had no entry at all. No work is recorded between 2026-11-25 (afternoon) and
  2026-12-01 in any source.
- Each statement rests on a commit, a README, a sync run directory or a memory note. Where only the transcript
  supports something, the entry says so. "Drafted" means built and validated locally, not on the hub.

## 2026-10-27 to 2026-11-25 index of the bullets already logged under the previous heading

No new facts here; this only points at the bullets above.

- 2026-10-27: Zhou 16S protocol fix loaded and patched; hub record notebook created; sync-20261027-134534; RecycNec
  (D4) findings and parent samples; 27-well bug traps (D6) and Fields packed-bed reactors (D7) package built.
- 2026-10-28 to 2026-10-29: `time elapsed` as a dimension variable; `baseline control` ME:0000516; bug-trap package
  reworked, loaded (Brick0002139-0002145) and synced (sync-20261029-174321).
- 2026-10-30 to 2026-11-03: inventory refresh; CPT AODC/DOC package (Brick0002157-0002159, loaded 2026-11-02); CPT
  depth review (corrections held for Jinwoo Im); EDR `images/` collection; sync-20261102-154352 and
  sync-20261103-153558; MinIO mirror delete stage and cleanup; niya/dipa EDR comparison.
- 2026-11-04 to 2026-11-06: sso_staging `toc_tn_anions`, source-header comments, two-analyzer gas model, naming,
  datetime and `field_draw_id` reviews; CPT physical data (Brick0002160-0002162, SBT ontology, ME:0000518);
  sync-20261105-153237 with the converter's all-null-row and replicate rules and the 45-table rebuild; Walian image
  sets and micro-CT move (Brick0002163; sync-20261106-140801, sync-20261106-145216).
- 2026-11-07 to 2026-11-10: 2024 SSO borescope (Brick0002164-0002165); duplicate Brick0000450 withdrawn; 2017 Pilot
  Core ITS and GeoChip (Brick0002166-0002170, GEOCHIP ontology); sync-20261110-162303 without campaign/personnel
  context columns.
- 2026-11-11 to 2026-11-13: FEBa update to fitprivate 2026-10-21 (Brick0002171-0002177, sync-20261111-183230); EVO
  injection, FWB-306 sediment chemistry and the Brick0000007 replacement (Brick0002178-0002184,
  sync-20261111-195223); Brick0002185 (sync-20261112-152215); ChEBI term fix, 160 replacement bricks
  Brick0002186-0002345 (sync-20261113-102740); FW305 core geochemistry (Brick0002346-0002348, sync-20261113-162127);
  continuous_monitoring corrections (L9-SZ2 offset, L8-SZ1, air readings); sso_staging conductivity column and the
  gas export's Picarro column.
- 2026-11-17 to 2026-11-19: sso_staging date-format fix and token renewal; continuous_monitoring sentinels and the
  year-round out-of-water rule; monitoring update, 134 bricks Brick0002349-0002482 (sync-20261119-211840).
- 2026-11-24 to 2026-11-25: monitoring update 2 with the WS3 clock correction (Brick0002483-0002487,
  sync-20261124-131101); Taxon spelling fixes in place, parts 1 and 2 (sync-20261125-104240,
  sync-20261125-121532); bioreactor sample descriptions (sync-20261125-134831).

## 2026-10-28 continuous_monitoring: only newly silent instruments raise an alert (backfilled)

- Commit 846c287. The morning report listed every table past its staleness threshold, so instruments dead for
  months (efpw02/03/06, ws1/ws2) came back in the ALERT section daily. `cm_report.py` gained `stale_diff()` over a
  `--state` file: only tables absent from the last report are "newly silent", tables that drop out are "resumed",
  and a missing state file seeds the current set without alerting. `run_daily.sh` passes
  `state/stale_reported.json` with `--commit` on weekdays only, so the state advances when a message goes out.
- The dipa state file was seeded from that day's `load_result.json`, baselining the nine long-dead instruments
  (per the commit message; not re-checked on dipa for this backfill).

## 2026-10-30 enigma.sso_staging created; COMO liter per minute; sync-20261030-180047 (backfilled)

- User decision (2026-10-28 to 2026-10-30, memory note sso-sampling-mission-control): the fall-2026 SSO sampling
  campaign lands in a new namespace `enigma.sso_staging`, in CORAL-brick style, to be converted to real CORAL bricks
  when the campaign ends (December 2026). This supersedes the 2026-10-26 plan of splitting it between
  continuous_monitoring and CORAL. The sondes and level loggers stay in continuous_monitoring.
- Commits af59228, 791ac8c: the pipeline (daily fetch, build, load, email on dipa) with three tables: `picarro_gas`
  (append, dedup on epoch_time), `field_metadata` (full refresh, shrink-guarded), `sample_registry` (upsert on
  sdt_sample_name). Sample ids must be CORAL-legal; illegal or duplicate ids are held and reported, never rewritten.
  `combined_report.py` and a combined `run_daily.sh` send one daily email for continuous_monitoring and sso_staging,
  replacing the standalone continuous_monitoring cron entry. Runtime directories resolve under
  `<FAM_ROOT>/sso_staging`.
- COMO `ME:0000517 liter per minute` (`coral_import/ontology_update_20261030_liter_per_minute/`, commits 497cec0,
  cea8146): the one term minted for the namespace (pump flow rate). Installed on stout and coral-enigma and reloaded
  with `toolx.upload_ontologies()`; verified live; recorded in `upload_new_data_claude.ipynb`.
- Sync change (commit 1d600b3): `sys_oterm` was built only from terms that enigma.coral data references, so a term
  minted for a sibling namespace never appeared. The small ENIGMA-authored and unit ontologies (context_measurement,
  uo, enigma_specific, data_type, process) are now included in full (`FULL_INCLUDE_ONTOLOGIES`); the large external
  ones stay reference-filtered.
- sync-20261030-180047 (PREV sync-20261029-174321; status passed, 2026-10-30 18:44-18:45 PDT): one table, `sys_oterm`,
  6,444 -> 7,212 rows, 1/1 foreign key, no drops; schema references republished (commit e6c7895).
- Commit 193d423 the same day gathered the October builders, the COMO update packages, the import plan and the
  lab-question drafts into the repository.

## 2026-11-02 to 2026-11-03 sso_staging: first load, Drive mirror refresh, daily email redesign (backfilled)

- 2026-11-02 (commit 5dcc10c): the first load could not succeed because fixed 20,000-row chunks of the 28-column gas
  table exceeded the Spark Connect gateway's request size (HTTP 413). Chunks are now sized by bytes (400 kB target),
  as in `cm_load`. First live load: picarro_gas 945,384 rows, field_metadata 210, sample_registry 8,090.
- 2026-11-02 (commit 60bcc6f): the combined `run_daily.sh` refreshes the Google Drive mirror with an additive rclone
  copy of the team drive's data tree before the fetch (non-fatal; falls back to the existing mirror).
- 2026-11-03 (commits 3ae49de, 4c623a7): the daily email is organised around what needs a person. Subject
  `[enigma lakehouse] <date> OK|ACTION (n)|FAILED`; a STATUS block of ACTION items first, then sso_staging, then the
  continuous_monitoring table list. ACTION = failed or missing load, a data file in the campaign folder that the
  pipeline does not ingest, a new or missing source column, held sample ids, a newly silent instrument, a KBase token
  within 14 days of expiry. "No new sso data" is never an action. `state/ignored_sources.json` entries may be pinned
  to a file's mtime, so an ignored file resurfaces when it changes.

## 2026-11-06 sync-20261106-160159: borescope bricks published (backfilled)

- The borescope bullet above (dated 2026-11-07, like its package `sso_borescope_20261107`) does not name its sync.
  Run directory and commit fe7e964 show it: sync-20261106-160159 (PREV sync-20261106-145216), status passed,
  2026-11-06 16:18-16:21 PST; 9 tables (two new: ddt_brick0002164, ddt_brick0002165), 58/58 foreign keys, row counts
  and comments verified, no drops.
- Date note: the commit and the sync are dated 2026-11-06; the package name and the earlier bullet say 2026-11-07.
  The run directory is the firmer evidence, so the load and sync were most likely on 2026-11-06.

## 2026-11-10 Drive inventory re-review (backfilled)

- Commit dad97a7: `GOOGLE_DRIVE_DATA_INVENTORY.md` section 5 gained "Re-review 2026-11-10" (status of every gap after
  the October and early-November loads). Commit de6e3b0 (2026-11-13) marked the EVO 16S and FW305/FW306 core
  geochemistry as loaded.

## 2026-11-19 to 2026-11-20 BERDL Data API check; SSO dashboard mirror design (backfilled)

- `SSO_DASHBOARD_DATA_MIRROR.md` (repo root, still untracked on 2026-12-11): a design for a daily local copy of
  `enigma.continuous_monitoring` and `enigma.sso_staging` for a dashboard on an Arkin Lab server. Recommendation: the
  BERDL Data API, not Spark Connect; a full daily re-pull of every table except `picarro_gas`, which is pulled
  incrementally each day and in full weekly; one Parquet file per table plus a manifest; DuckDB for queries.
- Verified 2026-11-20 from stout (memory note berdl-data-api): the Data API at hub.berdl.kbase.us answers with only a
  KBase token and no tunnel; raw SQL works through the async endpoint; 5,000-row pages. The line in
  `skills/berdl-mcp/SKILL.md` saying SQL is not supported is stale (not corrected). spark.berdl, metrics.berdl and
  minio.berdl still need the tunnel.
- Which session wrote the design is not recorded in the sources read; the memory note carries no session id.

## 2026-11-23 Nitrifier Discovery Project: survey and decisions; import on hold

- The user asked for the next bricks to import; `2022_Discovery_Nitrifying_Community` was surveyed (16S+18S and
  archaeal and bacterial amoA; two fluidized-bed reactors, planktonic and sediment fractions, 100 time points,
  2023-01-06 to 2023-07-24; nitrate spike 2023-04-16 to 04-25).
- User decisions: each discovery project gets its own campaign, added to the ontology only when its data is loaded;
  the name is "Nitrifier Discovery Project"; the inoculum (groundwater from MLSD and MLSF, 2019-06-17) is a Sample;
  reactor material need not be Samples (Community may fit); the location of a lab reactor does not matter; the
  sequence data must be modelled so that the chemistry can be linked to it later.
- ON HOLD, waiting on Kris Hunt: the user emailed him on 2026-11-23 for the reactor chemistry (pH, DO, ammonia,
  nitrite, nitrate), DNA yields, inoculum ports and spike dates, to go in a `Reactor_Chemistry` subfolder of the
  shared-drive folder. Not chosen yet: time-point Communities with fraction Communities below them, or phase as a
  brick dimension; whether to create about 1,600 Reads objects. Nothing was built. Source: memory note
  nitrifier-discovery-project and the user's messages.
- Also that day (user): telemetry questions go to the continuous_monitoring thread, not this one.

## 2026-11-24 continuous_monitoring: relay-note items applied (backfilled)

- The relay note of the previous bullets (`continuous_monitoring/RELAY_NOTE_20261124.md`) was acted on in the other
  session (commit ed29362; user: "do 1, 4, 5"; items 2-3, the hourly thinning at L8/L9/M6/U3 and floor
  conductivity, deferred to the cadence meeting).
- WS3: `cm_build.py` reads a LI-COR export time without an offset as fixed UTC-5 (`EXPORT_NAIVE_OFFSET`);
  `fix_ws3_export_20261124.py` rebuilt the export rows of `hazen_hobo_ws3` (71,441 deleted, 71,445 appended; ingest
  run ws3-export-est-20261124). Anemometer null range now starts 2025-03-26T18:45:00 (id ws3-anemometer-20261124).
- `column_map.json`: total dissolved solids is parts per thousand (UO:0000168). `table_metadata.deployment_depth_m`
  is described as depth below the top of the well casing (values unchanged). `--sync-comments` also covers
  table_metadata and ingest_runs. New `run_daily.sh --exec SCRIPT ARGS` maintenance mode.

## 2026-12-01 Status review; what to work on while waiting

- No work between 2026-11-25 (afternoon) and 2026-12-01. On 2026-12-01 the user asked for a two-week summary, then
  for Drive datasets not blocked on anyone, then for how CORAL models metagenomes today.
- Finding from that check, filled in over the following days: CORAL holds Torben Nielsen's 2019 groundwater metagenomes as
  Sample -> Community -> Reads (raw, cleaned) -> Assembly -> Bin, and 134 Arkin-lab metagenome Reads (KBase
  workspace 48549) that no process links to a sample or community.
- Waiting list at that date: Kris Hunt (nitrifier reactor chemistry), Mingfei Chen (RecycNec), Chakraborty lab (2024
  pilot TOC/TN and one IC run), Jinwoo Im (CPT47 depths).

## 2026-12-02 enigma.fitprivate.scaffold_genome_accession (new derived Lakehouse table)

- User question: is there a list of genome accessions for the private fitness data. There was not: 80 of the 150
  fitprivate organisms use NCBI scaffold names, but no table held an assembly accession, and the user wanted the
  exact versioned genome id (".1", ".2").
- Built in the fitprivate working tree, outside this repository:
  `/scratch/jmc/fitprivate-rbtnseq/scripts/build_scaffold_genome_accession.py` writes
  `config/scaffold_genome_accession_20261022.tsv` (1,715 rows, one per scaffold, all 150 organisms; columns orgId,
  scaffoldId, sequence_accession, assembly_accession, paired_assembly_accession, ncbi_taxid, match_basis,
  sequence_md5, length_bp, checked_date). Versions were established by comparing sequences, not by trusting NCBI's
  current record.
- User decisions: include the ENIGMA isolates; the column is `match_basis`, not "match"; "local name" becomes "local
  scaffold name not deposited to NCBI"; add a "same organism, different assembly" category and record those cases;
  record the three reference strains (hand-supplied candidates: Keio U00096.2, DvH NC_002937.3 / NC_005863.1, Miya
  NC_011769.1) and anything matchable by other means.
- match_basis counts: identical sequence 413; identical sequence found by content in an NCBI assembly of the strain
  409; in the isolate's GenBank assembly 55; in an NCBI record supplied by hand 4; identical circular sequence with
  a different start position 4; same organism, different assembly 61; local scaffold name not deposited to NCBI 769.
- Loaded with the user's OK: `enigma.fitprivate.scaffold_genome_accession` is live with 1,715 rows and table and
  column comments; stored length and MD5 agree with `scaffoldseq` for every row. The update-fitprivate skill gained
  step 7a. Source for the load: the transcript and its 2026-12-08 summary; there is no commit in this repository
  (the work lives in the fitprivate tree) and the table was not re-queried for this backfill.
- Noted: the KBase token in the fitprivate tree's `.env` was rejected; the load used this repository's `.env`. The
  user is to replace the stale one.

## 2026-12-03 EnCom (SSOM6SED) planning; read counts in the EDR

- "Let's get back to EnCom." Survey of `2025_EnCom_SSO_sediment_M6_pilot`: Chakraborty and Baliga lab enrichments
  (Zac Cooper) from SSO M6 core section C2; 288 enrichment wells (96 in NLDM medium, 192 in synthetic groundwater,
  gradients of pH, nitrate and carbon source), 288 quality-trimmed Nanopore read files (163 GB), three assemblies,
  bins, and gene and contig coverage tables.
- Inventory correction: "SSOM6SED enrichment 16S, blocked for lack of a count table" was wrong. `SSOM6SED_metadata.xlsx`
  is the metadata sheet of these 288 metagenome samples (fixed in the inventory, commit 9ba7e90).
- Inoculum: the README says only "M6 C2". CORAL has `SSO-M6-C2-00` (0.95 m) and `SSO-M6-C2-16` (1.33 m). The
  Chakraborty lab isolated 137 strains from `SSO-M6-C2-00` in November 2023 and nothing links `-16` to any lab, so
  `-00` is the probable inoculum. This is inference, not a record. KBase narrative 262281 (found 2026-12-09) names
  four paired-end sets for cores C3, C5, C7 and C10, which has not been reconciled with it.
- User decisions: create the 288 Reads records; count reads on dipa over ssh, not over the network mount; store the
  reads in the EDR; new EDR data is written on dipa and then synced to niya without overwriting files changed on
  niya (dry run first). The user agreed to the five-step plan (reads under `enrichments/SSOM6SED/reads/nanopore/`,
  gzipped, 288 manifest rows; Community, Reads, Assembly and Bin records; two bricks). Bins are not registered as
  Genomes, following Torben's precedent.
- Done on dipa: a `count_reads.pl` that works for any EDR area was installed at `/data/edr/enrichments/scripts/` and
  `/data/edr/shotgun_metagenomics/scripts/` (modelled on `genome_processing/scripts/count_reads.pl`, which niya's
  hourly cron runs) and started; the enrichments area (1,190 files) finished, shotgun_metagenomics (338 files) was
  still running when last checked. Whether it finished is not recorded.
- Not done: the niya sync of those two areas, scheduling on niya (`run_all.sh` and the crontab are the user's
  files), and any EnCom file or record. Everything else is on hold with the naming question below.

## 2026-12-03 to 2026-12-04 Assembly and bin naming; email to Lauren Lui and Alexey Kazakov (on hold)

- The user wants Torben Nielsen's 2019 assemblies and bins moved from `~/data/enigma/metagenomics` on ipa into the
  EDR with the CORAL links fixed (the 16 Assembly and 16 Reads links are already stale), and both Torben's and
  Lauren Lui's bin sets kept in CORAL and the EDR, as the template for other metagenomes.
- Established: Lauren's April 2019 FW106 bins (`metagenomics/from_lauren/FW106_bins.tgz`) are a re-binning of
  Torben's exact MetaSPAdes contigs at >= 1,000 bp (Torben: MetaBAT2, >= 2,500 bp), so a new bin set, not a new
  assembly. A third FW106 set exists: University of Oklahoma IDBA-UD MAGs (NCBI PRJNA514088), held in
  `enigma.genome_depot_enigma`, Alexey Kazakov's genome depot backend in the Lakehouse (33 tables; 3,110 genomes, of
  which 185 are MAGs from 21 samples, named `<sample code>_bin.<n>`).
- User requirements: names consistent across sets and systematic like the assemblies; no arbitrary codes such as
  `AA_WF_A-C-Q` for co-assemblies; bin numbers are reused by tools, so the name must carry the set.
- Proposal at that date: Assembly `<source>.a<n>`, bin set `<assembly>.b<m>`, bin `<bin set>.<k>`, with `<source>` the
  CORAL sample, or what a co-assembly's reads share. Superseded by the convention agreed on 2026-12-11 (below).
- 2026-12-04: the user sent the email (short version, FW106 as the example) to Lauren Lui and Alexey Kazakov asking
  for feedback on the scheme, and asking Lauren for read access to Torben's metagenome directory on the Arkin
  server, which the user cannot read. EnCom, the EDR move, the KBase 2017 pilot assemblies and the Oklahoma and
  Wu 2023 MAGs all wait on this (memory note metagenome-assembly-bin-naming).

## 2026-12-04 Catalog of sources beyond the Drive; publications, first pass

- While waiting, the user asked for a catalog of datasets not yet considered: published ENIGMA papers with data in
  their supplements, `~/data/enigma` on ipa (reached by ssh, not NFS), and KBase (the main ENIGMA narrative's links
  and every narrative in the ENIGMA organization). Instruction: add the sources to the existing inventory; prioritize
  only after the publication survey. Nothing was imported or changed.
- Commit 9ba7e90: inventory section 7 and `data_catalog/`. 7a KBase: 115 organization narratives plus linked ones
  (`kbase_enigma_narratives.tsv`); 77 are the isolate pipeline and in CORAL; gaps include Dylan Chivian's 15 "MG
  Assembly" narratives of the 2017 core pilot, the EB271 narrative, 22 single-cell genomes, plasmid and plasmidome
  narratives. 7b ipa (`ipa_data_enigma_folders.tsv`, 1.9 TB outside `metagenomics/`): `mercury/` (291 GB, plasmid
  work), `spatiotemporal/`, legacy FRC database exports in `field/`. 7c the genome depot tables. 7d candidates 22-31.
- Commit 67811c3: section 8, first pass over https://enigma.lbl.gov/publications/ (run by a subagent): 385 entries,
  about 375 unique papers; `enigma_publications.tsv` (DOI, PMID, PMCID) and `enigma_publications_with_data.tsv` (219
  papers with data; 186 read from full text, 33 from the abstract only). Limits recorded in the section: no
  supplementary file opened, no accession checked, about 156 papers set aside from the title or abstract.
- The pasted KBase main narrative contained shared logins for internal sites. They were not used and not copied.

## 2026-12-07 Publications second and third pass; comparison with CORAL; priority list

- Second pass (commit 940e63a), after the user approved a better method: supplementary files opened, working area
  `/scratch/jmc/enigma_si_survey` (not in the repository). Europe PMC archives for 268 of 273 papers with PMC full
  text, figshare for 28, Elsevier's file server for 8, Springer Nature for 2. 1,010 structured tables from 106 papers
  scored for Oak Ridge well codes and CORAL strain and sample names. New tables: `enigma_publications_si_tables.tsv`,
  `enigma_publications_repository_links.tsv`, `enigma_publications_osti.tsv`,
  `enigma_publications_browser_notes.tsv`.
- Rules the user set for this: requests one at a time, not in parallel (Europe PMC publishes 10 requests/s or 500/min
  per IP); the user's work address may be used for Unpaywall only; no CAPTCHA solving by the agent (the user solved
  one); the user set up the browser extension in Chromium and allowed automatic downloads per publisher themselves.
- Third pass (commits 0c7c7a2, f1d276e, 5a25c53), through the user's browser session: Wiley files for 11 papers (20
  files), bioRxiv for 6 preprints, 4 more Elsevier and 9 Nature/Springer papers, the necromass preprint's files; all
  rescored. No field-site table beyond those already listed. Not visited: two Science papers, Metallomics,
  Microbiology, FEMS Microbiology Ecology, about 30 reviews, chapters and protocols (the user: skip those).
- Putt 2022 (CPT effects on shallow hydrogeology) rests on Level TROLL logs of October-November 2020 that are not on
  the Drive, in the EDR or in CORAL. User: do not ask for the logs. User: necromass enrichments are in scope.
- Comparison with CORAL (commit 58efc64, `enigma_publications_vs_coral.tsv`, against sync-20261125-134831, 834 current
  bricks, by name and description, values not compared): new = Carlson 2018 Tables S5 and S6, the Chakraborty 2026
  necromass preprint; derivable or derived = Carlson 2018 Table S1, Ning 2024; Hunt 2024 flux values are in figures
  only.
- Commit dc9088a: inventory section 9, the import priority list across the Drive, the My Drive copy, ipa, KBase and
  published data. A (ready to build): A1 Carlson 2018 isolate inhibition and IC50s; A2 link the 134 Arkin-lab
  metagenome Reads; A3 mercury resistance (Kothari 2019); A4 tailocin sensitivity (Carim 2021); A5 defined-media
  growth; A6-A8 small items, legacy FRC exports, the 2009 EVO injection check. B (needs a modelling decision):
  necromass, carbon-source enrichments, plasmids, spatiotemporal filters, PPI and single-cell genomes. C (waiting on
  people) and D (published but not obtainable from supplements) as listed there.

## 2026-12-07 to 2026-12-08 sso_staging: gas feed stalled since 2026-12-02, fixed and reloaded (backfilled)

- From the continuous_monitoring / sso_staging thread (commit 6f5e5e5, memory note sso-staging-namespace). On
  2026-12-02 the 2026_11_30 gas export (733,810 new rows) died mid-append on a BERDL MinIO connect timeout after
  98,176 rows, but the combined `run_daily.sh` moved the pending state files into place whatever the load's exit code,
  so the watermark jumped to the file's end and every run to 2026-12-07 saw nothing new.
- Fix: state files of both namespaces advance only when the load exits 0; `run_daily.sh --exec cm|sso SCRIPT ARGS`;
  `sso_load.py --tables` so an old staging directory can be re-run for one table (a stale field_metadata, registry or
  toc file must never be re-applied).
- Reload: run 20261202T143001Z-gasreload appended 601,325 rows in about 10 h before the hub pod's Spark server went
  away; 20261202T143001Z-gasreload2 (trimmed staging) appended the last 34,306. All 733,810 staged rows accounted
  for, no duplicates (memory note, 2026-12-08). Open: analyzer B's data ends 2026-11-26 in that export (ask Kris);
  the KBase token in the pipeline's credentials file expires 2026-12-17 and the user must replace it.

## 2026-12-08 Carlson et al. 2018: draft package and four growth-inhibition terms

- Priority A1. Source: the paper's supplementary tables (doi:10.1038/s41396-018-0328-1), copied to
  `coral_import/carlson_2018_ion_sensitivity_source/`. Builder `tools/build_carlson_2018_ion_sensitivity_coral_import.py`,
  package `coral_import/carlson_2018_ion_sensitivity_20261208/` (commit 2774c72). DRAFT: validated locally, not loaded.
- Bricks: `carlson_isolate_ion_sensitivity_2018` (Table S6; 194 rows for 193 isolates, FW305-37 twice and kept as
  two replicates, x 17 treatments; relative growth in percent of no-stress controls and the growth inhibition call;
  1,925 of 3,298 cells inhibited) and `carlson_inorganic_ion_ic50_2018` (Tables S5 and S3; 80 compounds x 11
  strain/medium conditions for FW104-10B01 and FW300-N2E2; IC50 in M with lower and upper 95% bounds). Protocol
  `carlson-2018-inorganic-ion-sensitivity`.
- Ontology, decided with the user term by term: the user agreed to an IC50 term, asked whether the others could be
  composed from existing terms, then chose a dedicated "confidence interval bound" over the composition and asked
  for "relative growth" to be fitted among the growth terms; the yes/no call needed a fourth. Result,
  `coral_import/ontology_update_20261208_inhibition/`: ME:0000529 relative growth (under growth parameter),
  ME:0000530 growth inhibition (under binary), ME:0000531 half maximal inhibitory concentration (under
  concentration), ME:0000532 confidence interval bound (under statistic; context names the estimate, the bound and
  the level).
- Modelling choices in the draft: censored IC50s (more than half the cells are `>x` or `<x`) are a blank value plus
  the existing above/below flags and an extra variable holding the tested limit; a plain treatment dimension for the
  isolate screen (name, pH, dose) and no Condition records; selectivity indices, Table S1 and the strain metadata
  columns left out. Found in the source: the table title says "% inhibition" but the values are growth relative to
  control; seven CAS numbers damaged by the spreadsheet were restored and pass the check digit (listed in the
  README); chromium doses are blank.
- User correction (commit f0b3f15): Hans Carlson is in the Deutschbauer Lab (CORAL's own ontology already files him
  there), so the bricks' personnel is the Deutschbauer Lab. Campaign "ENIGMA Microbial Isolation Characterization"
  confirmed by the user on 2026-12-09. Process dates blank (the paper gives none).

## 2026-12-08 Growth curve database: Carlson 2018 plates located; offline inventory

- The user asked for the growth curves behind the paper. They are in the Arkin and Deutschbauer lab growth curve
  database (Morgan Price's plate browser), the source of CORAL's existing high-throughput growth bricks. The agent
  does not enter its login; the user signed in in Chromium and the agent browsed through that session (memory note
  growth-curve-database, which also lists the pages).
- Searching by a compound unique to the 80-inorganic-ion array finds every run of it, in sets of six plates. 102
  plates were downloaded first (files in `/scratch/jmc/enigma_si_survey/growth_plates/`), and an IC50 re-estimated
  from the curves by simple interpolation was compared with each Table S5 column. This is a rough check, not the
  paper's fit.
- At the user's suggestion a complete plate inventory was downloaded for offline search:
  `/scratch/jmc/enigma_si_survey/growth_plates/inventory/` (`plates.tsv`, 3,649 plates with ids 1-4516;
  `plate_strains.tsv`; `plate_conditions.tsv`). 1,235 plates have no date; organism labels are free text with typos.
- What the inventory settled: the paper's FW104-10B01 runs are filed as `rhododanobacter_10B1` (plates 1786-1791 and
  1822-1827 R2A aerobic, 1828-1833 R2A + nitrate). Plates 1792-1797, labelled "Rhodanobacter sp. MT042", really are
  MT42, a separate run. MT42 and FW104-10B01 are different isolates from the same sample: their Sanger 16S differ
  at nine positions over 1,255 bp (99.2% identical), with separate genome assemblies.
- Not found: the raw readings of the Table S6 isolate screen. The only many-strain plates are 24 dose plates of
  aluminum, calcium and manganese in LB (a different experiment).

## 2026-12-09 Inhibition terms installed; 72 growth-plate bricks and compound terms drafted; put on hold

- User: import the related growth data as part of the paper's import; do the ontology update, but review every
  brick and static object before anything is loaded.
- DONE on the hubs (commit 4e113ed): `ontology_update_20261208_inhibition` installed on stout and coral-enigma (both
  matched the baseline first; previous files kept as `*.pre_inhibition_20261209`), reloaded with
  `toolx.upload_ontologies()`; ME:0000529-0000532 verified in the OTerm collection; only the three known UBERON
  indexing errors.
- Growth package, first draft (commit e155ba4): 60 plates, one brick each, in the format of the existing growth
  bricks, with the exporter that built those saved as `tools/growth_export/`. Review round with the user changed it:
  - compounds: the user wants ChEBI wherever mappable, and every compound without a ChEBI term as a COMO term under
    `ME:0000365 molecules not in ChEBI`, not as Condition records, so all compounds are handled alike. Hydrates and
    metal-NTA complexes also get COMO terms, with links for searchability: hydrates to the anhydrous ChEBI term;
    metal-NTA complexes to the metal (the ChEBI atom terms the metals bricks use) and to nitrilotriacetic acid;
  - the user asked to check that the Lakehouse keeps such links: it does, the sync copies a term's `xref` lines
    into `sys_oterm_links` (precedent: the GeoChip terms' ChEBI xrefs). A linked term has its own `sys_oterm` row
    only if some data references it, so each hydrate also carries the anhydrous name as a synonym;
  - provenance: the IC50 brick is derived from the growth bricks by a Computation process (published values kept;
    the re-estimates are checks only);
  - names: `IonArray`, not upper case, e.g. `20171009_FW104-10B01_IonArray_1786`;
  - the two missing Table S5 columns: the user suggested looking near the same upload dates and plate ids. Plates
    1442-1447 (glucose) and 1448-1453 (lactate) fit weakly on their own, but with them the table's column order
    matches the upload dates exactly, which also assigns the two LB runs. They are labelled "probable".
- Result (commit c34a90a), DRAFT, validated against a staged ontology, NOT loaded:
  - `coral_import/carlson_2018_growth_plates_20261209/` (builder
    `tools/build_carlson_2018_growth_plates_coral_import.py`, source in
    `coral_import/carlson_2018_growth_plates_source/`): 72 bricks `<upload date>_<strain>_IonArray_<plate>`, each
    [time points x 384 wells] of optical density; 82 compounds, 58 as ChEBI and 24 as COMO
    (`reports/compound_mapping.tsv`); one Assay Growth process per brick. The README table gives each plate set's
    Table S5 column and how firm the pairing is (LB/nitrate and 10B01 R2A/nitrate are not confirmed by the curves).
  - `coral_import/ontology_update_20261209_compounds/`: 24 terms ME:0000533-0000556 (eight metal-NTA complexes, four
    hydrates, twelve compounds ChEBI lacks; list in `tools/carlson_2018_compounds.py`). NOT INSTALLED.
  - the ion-sensitivity package rebuilt: an ontology term on all 80 compounds of the IC50 brick, identical to the
    growth bricks' terms; a Computation process from 66 growth bricks to the IC50 brick (the six November 10B01
    repeat plates are loaded but are not inputs); one script, `import_all_to_coral.py`, loads both packages in order.
    Static objects: 1 Protocol, 0 Conditions, 74 processes (72 + 1 Assay Growth, 1 Computation).
- Left out of the packages: the Table S6 raw readings (not in the database), array runs in media the paper does not
  tabulate, the 2016 pilot runs, the MT42 run and the arrayed-isolate dose plates.
- ON HOLD by the user (2026-12-09 afternoon): "let's put this on hold for now". To resume: install the compound-term
  update on both hosts, then load both packages with the user's OK, then sync. Questions for Hans Carlson, not yet
  asked as far as the sources show: whether `RCH2_defined_YE` is the lactate medium and what "YE" means (the paper's
  recipe has no yeast extract); where the Table S6 raw readings are.

## 2026-12-09 Metagenome checks; FW602_bin_15 provenance error; KBase narratives; T_water

- Three checks that did not need Lauren's reply (commit e2b2b95, inventory section 7c-2):
  - Lauren's co-assembly codes decoded with `shotgun_reads_mapping_table.tsv` on ipa (library code -> CORAL Reads
    name). All three are FW106 groundwater of 2017-04-05: `AA_WF_A-C-Q` = 0.2 um filter, Fields-lab extraction;
    `AA_WF_B-O` = F01 filter, Fields-lab extraction; `AA_WF_D-U` = 0.2 um filter, Arkin-lab extraction. `HL1G`-`HL1N`
    are the eight EB271 sediment libraries of the 2018-06-05 test run, so `HL1H_bin_57` and `HL1M-N_bin_14` come from
    EB271-03-01 and EB271-02-03;
  - raw reads on ipa against the EDR (660 files, 843 GB, by file size): 582 have a same-size copy; the rest are
    undetermined-barcode files, test-run libraries HL1A-HL1F, controls and blanks, and `AA-S-9-T`. No ENIGMA sample's
    reads are missing from the EDR;
  - Dylan Chivian's KBase assembly of the `AA_WF_D-U` reads (narrative 106666) is a different assembly from Lauren's
    (185 of 5,255 binned contigs identical).
- State of Torben's bins in CORAL (read-only): 623 bins from 15 of the 16 assemblies (FW301 has none); a Bin is a name,
  its assembly and a contig list. 622 bins have no consumer. One continues: Bin `FW602_bin_15` -> Refine Bin
  (Process0011430) -> Assembly `FW602_bin_15_finished.fasta_assembly` -> Genome `FW602_bin_15_finished_annot`. Three
  other "finished" assemblies have no producing process. The 16 assembly links still point into the user's home
  directory.
- PROVENANCE ERROR FOUND, NOT FIXED: the finished FW602 genome (1 contig, 791,997 bp) shares no sequence with the
  330 contigs of CORAL's `FW602_bin_15`. It matches `FW602_contig_5` (792,096 bp), the sole member of `FW602_bin_55`.
  So the Refine Bin process has the wrong input, and it is credited to Torben although the finishing was Lauren's.
  The "15" is probably a number from Lauren's own bin set for FW602, which we do not hold (not confirmed). Not yet
  checked: whether ipa's `bin.15.fa` matches CORAL's contig list. User: "ignore that for now". Nothing was changed
  on the hub.
- KBase narratives (`data_catalog/kbase_enigma_narratives.tsv`, now 143 rows): commit eba58be added 54709 (EB271 MG
  assemblies and MAGs, Dylan Chivian; same counts as 105972), 25901 (Lauren Lui's FW306 assemblies and MaxBin2 bin
  sets) and 262281 (the EnCom M6 study: 288 Nanopore read sets, 41 bin assemblies). Commit 652facb added 24 more
  from a scan of all 284 workspaces the user's account can read. The ones that matter: 54707 and 54706 (Dylan's "DEV"
  narratives with whole assemblies under Lauren's codes: `FW115-24_AA_WF_E-F-T`, `FW115-24_AA_WF_G-H-W`,
  `EB271-03-01_HL1H`, `EB271-02-03_HL1M-N`, contigs >= 2,000 bp; not verified against her files), 47363 (Lauren's
  Patescibacteria genomes, the source of the finished assemblies), 90581 (168 groundwater MAGs of Tian et al. 2020,
  the Oklahoma set). None of the 24 has been compared with CORAL by object name.
- User decision: ignore everything `T_water`. It is a co-assembly of all the water samples that proved too
  contaminated to be useful. Do not register, move or ask about `T_water_*`. CORAL holds one such record,
  `T_water_bin_312_finished`; it was left in place (withdrawal was offered; the user has not answered).
- What is still wanted from Lauren, after these finds: the contigs of the three FW106 co-assemblies; her bin sets for
  the 2019 groundwater samples (at least FW602); whether she assembled GW271.

## 2026-12-11 MAG and bin naming convention agreed; skills to be refactored

- The user discussed naming with Alexey Kazakov and Lauren Lui and gave the agent a photo of the whiteboard. After
  six questions, the agreed convention (the user's answers of 2026-12-11; a written document is still to be
  drafted):
  - chain: Location -> Sample -> Community -> Reads (raw -> processed) -> Assembly (contigs) -> Bin (one or more of
    that assembly's contigs, no sequence of its own) -> refine or promote -> Assembly (the MAG) -> Genome (assembly
    plus gene calls);
  - Location through Reads are already modelled in the EDR and do not change; the convention covers the rest;
  - bin `{source}.a1.bset1.bin11`; assembly `{source}.a1`; bin set `{source}.a1.bset1` (CORAL has no bin-set type
    today, so it is a name component and an EDR folder); MAG assembly `{source}.mag1`; genome `{source}.mag1.1`,
    versioned the same way as isolate genomes in the EDR;
  - `{source}` is compact, with no spaces, and will usually be the sample name, not the community name. For pooled
    communities it is a name that stands for a meaningful combination: if X-F02 was pooled with X-F10 the pool is
    X. It must read like a sample name, never a library code such as A_B_C_E;
  - MAGs are numbered per source in order of promotion; the bin they came from is recorded in the process;
  - a bin becomes a MAG by "refine bin" (assumed to change the contigs) or by "promote bin" (does not). Not every
    bin is promoted, and an unpromoted bin is not called a MAG in this project, whatever the convention elsewhere;
  - no `T_water`.
  This supersedes the `<source>.a<n>` / `.b<m>` / `.<k>` proposal of 2026-12-04. Noted by the agent: CORAL's process
  ontology has "Refine Bin" but no "Promote Bin", so one new process term is needed.
- Skills, decided by the user: everything worked out in this session becomes a modelling skill named
  `coral-data-modeling` ("model data in a CORAL-like paradigm"), replacing `coral-ndarray-generation`. It covers
  ndarrays and static objects, processes, the philosophy of building complex contextons from individual microtypes,
  and how bricks are represented in BERDL. It is separate from a skill for updating CORAL (hub procedure; working
  name `update-coral`, not confirmed by the user) and from the existing `sync-coral-to-berdl`. Further instructions:
  - it must also serve modelling projects that are not ENIGMA and do not use COMO
    (`/scratch/jmc/bioepic-benchmark-datasets/`, `/scratch/jmc/chess/`);
  - the philosophy is to be derived from the CORAL paper, which is to be downloaded into this repository with a
    markdown conversion; the skill must not contain the paper's full text;
  - Lakehouse column names: no hard length limit; write down the user's detailed rules on when part of a name is
    dropped and when it is kept;
  - the Codex copies of the skills may be redone;
  - the metagenome convention is to be a domain reference of the modelling skill, with a copy or link in the
    repository for Lauren and Alexey.
- Logging: the user asked that future actions be logged in `AGENT_LOG.md` again and that the gap be backfilled;
  this backfill is that request.
- State at the time of writing: the working tree shows a staged, uncommitted rename of
  `skills/coral-ndarray-generation/` to `skills/coral-data-modeling/` (`model.md` -> `ndarrays.md`,
  `static-imports.md` -> `static-objects.md`). Nothing else of the refactor, the convention document or the CORAL
  paper download is evidenced yet.

## 2026-12-11 Open items at the end of the backfill

Drafted, not loaded:
- Carlson 2018: `carlson_2018_ion_sensitivity_20261208` (2 bricks) and `carlson_2018_growth_plates_20261209` (72
  bricks); COMO compound terms ME:0000533-0000556 (`ontology_update_20261209_compounds`) not installed. On hold by
  the user since 2026-12-09. The inhibition terms ME:0000529-0000532 are installed but no loaded brick uses them yet.

On hold, waiting on people:
- Metagenomes (EnCom SSOM6SED reads and records; Torben's and Lauren's assemblies and bin sets into the EDR; KBase
  2017 pilot assemblies; Oklahoma and Wu 2023 MAGs): the naming convention is now agreed and needs writing up; still
  needed from Lauren Lui: the FW106 co-assembly contigs, her 2019 bin sets, whether GW271 was assembled, and access
  to Torben's directory.
- Nitrifier Discovery Project: Kris Hunt (reactor chemistry), asked 2026-11-23.
- RecycNec enrichment 16S: Mingfei Chen. 2024 pilot TOC/TN and one IC run: Chakraborty lab.
- CPT sediment depth corrections (six known plus CPT47 B/C): Jinwoo Im, asked 2026-11-02.
- Manual monitoring bricks after May 2026 and the builder corrections (item 3 of the EDR `CORAL_FIXES_PENDING.md`):
  after the fall 2026 campaign downloads.
- sso_staging: EFPW anion, rain and parking-lot runoff results held until the manifest lists those samples; whether
  analyzer B stopped on 2026-11-26 (Kris).

Found, not fixed:
- Refine Bin Process0011430 takes `FW602_bin_15` as input; the sequence says `FW602_bin_55`. Three finished
  assemblies have no producing process. The 134 Arkin-lab metagenome Reads have no process (priority A2).
- The 16 Assembly and 16 Reads links of Torben's metagenomes point at stale paths in the user's home directory.
- `skills/berdl-mcp/SKILL.md` still says SQL is not supported by the Data API.
- Growth-plate and isolate-update builders must use the plain amino-acid ChEBI terms before their next run (noted
  2026-11-13; the 2026-11-25 check found no builder in this repository writing "residue" terms).

Housekeeping:
- EDR: `count_reads.pl` results on dipa for `enrichments` and `shotgun_metagenomics` not confirmed complete, not
  synced to niya, not scheduled.
- Taxon spelling backups on coral-enigma (`data_store_backup_taxon_spelling_20261125` and `..._part2`) remain until
  the user says to remove them.
- KBase tokens: the daily pipeline's token expires 2026-12-17; the fitprivate tree's `.env` token is stale.
- Uncommitted in the working tree and not explained by any source read for this backfill: changes under
  `benchmarks/` (deleted query and answer files, new registries and runners) and `SSO_DASHBOARD_DATA_MIRROR.md`.

## 2026-12-11 skills refactored: coral-data-modeling, update-coral; MAG naming convention written

Decisions (user, 2026-12-11): modelling knowledge goes in one skill named `coral-data-modeling`, separate from the
skill that updates CORAL and from `sync-coral-to-berdl`; it covers the philosophy from the CORAL paper (paper kept
in the repository with a markdown conversion, not copied into the skill), how contextons are built from microtypes,
ndarrays, static objects, the Lakehouse column rules (written guidance on what to keep and drop, no hard length
limit), and the non-ENIGMA BERVO projects (`/scratch/jmc/bioepic-benchmark-datasets`, `/scratch/jmc/chess`). Keep
logging in this file from now on; the gap since late November was backfilled today (sections above). Codex copies of
the skills are to be redone by the user.

Done:
- `skills/coral-ndarray-generation` renamed to `skills/coral-data-modeling`. New `SKILL.md` (three layers: model,
  update CORAL, sync) and references: `philosophy.md`, `microtypes-and-contextons.md`, `ndarrays.md` (was `model.md`,
  plus the user's review rules), `static-objects.md` (was `static-imports.md`, plus naming and name-only
  corrections), `processes.md`, `ontology-terms.md`, `berdl-representation.md`, `review-checklist.md`,
  `bervo-tabular.md`, `domains/metagenomes.md`.
- New `skills/update-coral` (procedure for loading packages and in-place corrections) with the hub scripts
  `run_import.py`, `run_long.py`, `coral_kernel.py`, `hub_notebook.py`, copied from the session scratchpad so they
  no longer live only there.
- `sync-coral-to-berdl/SKILL.md` points at the modelling skill for design rules. `skills/MANIFEST.md`,
  `skills/README.md`, `sso_staging/NAMING.md` updated. Links in `~/.claude/skills` repointed
  (`coral-data-modeling`, `update-coral`; the old `coral-ndarray-generation` link removed).
- CORAL paper: Europe PMC full-text XML and a markdown conversion in `docs/coral_paper/` (giac089, CC BY 4.0). The
  PDF could not be fetched by script (every source returned a browser check page).
- Metagenome naming convention written as `skills/coral-data-modeling/references/domains/metagenomes.md`, linked
  from `docs/metagenome_naming_convention.md`. Names and object chain are as agreed with Lauren Lui and Alexey
  Kazakov (whiteboard photo `mag_conventions.webp`): `<source>.a<n>`, `.bset<m>`, `.bin<k>`, `<source>.mag<j>`,
  `<source>.mag<j>.<v>`; source is a compact sample-like name; a pooled source is named for what the pool
  represents; MAGs are numbered in order of promotion; Refine Bin changes contigs, Promote Bin does not; not every
  bin is a MAG; `T_water` excluded. The EDR layout, manifest rows and CORAL process table in that file are my
  proposal, not yet agreed.
- Survey of the two BERVO projects (read-only) found inconsistencies recorded in `bervo-tabular.md`: stale BERVO
  identifiers and two unmapped LAI columns in CHESS, a mislabelled UO term, and different meanings of two
  `sys_ddt_typedef` columns between the projects. Nothing in those projects was changed.

Not done / open:
- The column-name guidance in `berdl-representation.md` is assembled from the user's review comments of
  2026-11-05 to 2026-11-10; the user has not yet reviewed it as written.
- Shared builder helpers still live in `tools/build_sso_batch_ab_coral_import.py`; `sync_prep.sh` is still in the
  scratchpad.
- "Promote Bin" process term not yet proposed in an ontology update.
- Carlson 2018 packages and the compound-term ontology update remain on hold (not loaded).

## 2026-12-11 CORAL paper PDF added; BERVO reference made project-independent

- The article and its supplementary information were downloaded from the user's publications page into
  `docs/coral_paper/` (`chandonia-2022-gigascience-coral.pdf`, `...supinfo.pdf`), with a README listing all four files.
- User decisions: the defects found in the two BERVO projects are not to be fixed (they were proof of concept); the
  skill should state the conventions and rules themselves, not describe those projects; BERVO is a good alternative
  to COMO, and at some point the BERVO updates should be merged back into COMO and CORAL moved from the internal
  `ME:` ontology to the released COMO.
- `skills/coral-data-modeling/references/bervo-tabular.md` rewritten as conventions for CORAL-style tables without
  a CORAL instance (table set, typedef columns, term writing, column names, values, comments), aligned with what
  the CORAL sync produces for `enigma.coral`; where the two projects had differed I chose one convention. The
  COMO/BERVO direction is recorded there and in `ontology-terms.md`.
- Open: the user and I are reviewing the column-name guidance in `berdl-representation.md` together.

## 2026-12-11 column-name rules reviewed; comment conventions formalized; supplement converted

- Checked the article PDF against the markdown conversion: the article has no tables and the conversion holds the
  full text and figure captions; only the figures themselves and the reference list are absent. The supplement had
  not been converted; `docs/coral_paper/supinfo.md` now holds its text (ENIGMA ontologies and core types, other
  domains, interface and API). `philosophy.md` points at both.
- Column-name rules in `skills/coral-data-modeling/references/berdl-representation.md` reviewed with the user:
  same column name in different bricks with different methods is acceptable (the protocol states the method); the
  unit is always in the name; a name still needing about three or more qualifiers, or otherwise long, is flagged
  for discussion; foreign-key columns are kept as they are; further rules are added only after discussion. The
  BERVO conventions I had chosen were confirmed.
- Added formal conventions for table and column comments to the same file (content of each, JSON keys, the rule
  that a brick column's description is its contexton, where longer explanation goes, how comments are applied and
  changed), taken from what the sync produces and the existing comment contract.

## 2026-12-07 sso_staging: gas feed frozen since 12-02; reload; runner fix

- Diagnosis (user asked why the latest Picarro data was not imported): the 2026_11_30 gas export reached the Drive
  mirror on 12-02; the combined run staged 733,810 rows but the load died mid-append on a BERDL-side MinIO connect
  timeout after 98,176 rows. `run_daily.sh` then moved the gas watermark into place regardless of the load's exit
  code, so every later run saw "nothing new".
- Fix (commit 6f5e5e5): the combined runner advances cm/sso state files only when the load exited 0; new
  `run_daily.sh --exec cm|sso SCRIPT ARGS` maintenance mode; `sso_load.py --tables` to re-run one table of an old
  staging directory. Reload of the 12-02 staging as `20261202T143001Z-gasreload` ran 10 h and appended 601,325 rows
  before the hub pod's Spark Connect server went away; `20261202T143001Z-gasreload2` (trimmed to the remaining
  analyzer B rows) appended 34,306 on 12-08. All 733,810 rows accounted for, 0 duplicates. Analyzer B's data ends
  2026-11-26 17:22Z in the export itself; A's 2026-11-30.

## 2026-12-11 sso_staging: token, raw-data folder ignored, lab-sheet ids, reference_gas column

- Token: both importers' credential file held a token KBase had revoked (the user made a new one). The user ran my
  script to copy the new token from the repo `.env` into `continuous_monitoring/credentials.env` (valid to
  2027-01-10); the sso loader reads the same file through the combined runner.
- Kris Hunt's new Drive folder `Gas_Data/12_09_2026_raw_data/` (raw Picarro DataLog .dat, Eosense logs, Firesting
  backups, DataCompiler.ipynb, intermediate exports) produced 3,410 NEW SOURCE FILE items in the daily email. User
  decision: ignore the folder. `sso_build.inventory_sources` now accepts folder entries (path ending in "/") in
  `state/ignored_sources.json`; the folder is listed there with its reason. Nothing in it needs ingesting: the
  compiled CSV is the product. Noted for Kris: the current notebook keeps well rows only after 600 s of dwell, the
  loaded exports kept rows from 240 s.
- User answers (after talking with Katy): Katy will add the EFPW, rain and runoff Assay Metadata rows herself in one
  batch (we must not add them piecemeal); rain samples are from the WS3 collector; the runoff is a pipe at the
  S-3 lot corner, lat/long to come from Katy; the EFPW03-101426 outlier goes to Mingfei; the campaign runs to the
  end of December; sonde cadence and faulty-sonde questions wait until it ends.
- At the user's request I edited the shared lab sheet `SSO_timeseries_102626` (team drive): SampleID
  `EFPW02-100626` -> `EFPW02-100826`, `EFPW03-100626` -> `EFPW03-100826` (Date Sampled was already 10/08). My first
  write was one row high (ORDER = row - 1) and briefly overwrote `L9-SZ2-110326`; restored in the same minute and
  verified by re-reading rows 269-275.
- New column `picarro_gas.reference_gas` (user approved): what a reference port actually delivered at the time,
  from the campaign event log in the raw folder's Firesting README (port 10 HighSTD -> LowSTD/MidSTD 2026-10-30 ->
  LowSTD 11-17 13:58; port 12 Air (Drierite) -> UHPN2 11-05 -> Air (no drierite) 11-06; ports 11/12 swapped 11-18
  10:00 to 11-20 09:30). Dated table `sso_schema.GAS_REFERENCE_GAS`, applied at stage time in `sso_build.read_gas`;
  `reference_channel` keeps the compiled export's port label, its comment now says so. Live: `sso_load.py
  --add-columns` (column added after reference_channel), `--sync-comments --comments-only` (1 comment),
  `fix_reference_gas_20261211.py` backfilled 756,138 reference rows (ingest run `reference-gas-20261211`; 0 reference
  rows unlabelled, 0 well rows labelled; the HighSTD/MidSTD/LowSTD means are 19.2/1.0/516, 3.2/29.2/3075,
  2.0/10.0/1217 ppm N2O/CH4/CO2). Data anomalies noted, not acted on (user: lower priority): port 12 read well-like
  gas 10-22..10-29; port 11 reads like air whenever it has rows; all reference ports read well-like gas on 11-26.
- Open: `Water_Isotopes_UTK/` appeared on Drive (analysis request form only); a result table will be needed when
  data arrive. The 14 held anion rows load once Katy's batch is in; the "PL Runoff" ids will then need the parser to
  accept that name and the new Locations.
- Code changes of 12-11 (sso_build.py, sso_schema.py, fix_reference_gas_20261211.py, README, examples) are deployed
  to dipa and not yet committed.

## 2026-12-11 metagenome convention: EDR layout, manifest, scripts; EnCom and co-assemblies worked through

Discussion with the user; no data changed. `skills/coral-data-modeling/references/domains/metagenomes.md` rewritten
with the outcome.

- Decisions: folder name `assembliesAndAnnotations` as for isolates; a folder and contigs file per bin (as raw
  bins are stored by MetaBAT2 and anvi'o, and as the genome scripts expect), with a generated `bins.tsv` index;
  no BAM files; CheckM and GTDB-Tk rerun on bins as for genomes, originator's results kept under `original/`;
  an assembly may be made from assemblies; non-numeric bin labels are numbered in listing order; KBase extracted
  bins are bins unless the owner selected them (HQ = MAG, MQ = not a MAG); whole-assembly gene calls stay as
  files; the assembly name includes the filter fraction whenever one fraction was used, and is the bare sample
  name only when fractions were pooled.
- Found: `-F01` = 0.1 um filter and `-F02` = 0.2 um (stated in KBase narrative 48549). The 2017 Fields-lab and
  Arkin-lab extractions are different CORAL samples (`...-17-11`, `...-17-2`), not one community. Lauren Lui's five
  water co-assemblies and `HL1M-N` each pool replicate libraries of a single community. EnCom has exactly three
  Flye assemblies (NLDM, SGW, and a combined one made from the other two in subassembly mode) and one anvi'o bin
  set of 41 bins, all whole contigs (1,653 of 1,666 contigs binned), none promoted. KBase narrative 262281 also
  has four unexplained paired-end sets (`SSO_M6_C3/C5/C7/C10`).
- Confirmed: the 134 Arkin-lab metagenome Reads in CORAL are neither the output nor the input of any process, and
  the 2017 water filters have no Community records.

## 2026-12-11 skills reviewed critically and fixed

The user asked for a critical review of `coral-data-modeling` and `update-coral` before checking them in. Two
reviews: my own checks, and an independent read by an agent with no session context. Findings (accepted by the
user, who said to fix them): the import runner missed loader failures and exited 0; no procedure for a load that
stops halfway; an unrecorded write path (`coral_kernel.py`); two wrong statements about the Lakehouse (comments as
columns; obsolete-table drops); no brick JSON specification; validator not runnable from the text; package layout
undefined; no way to find or verify terms; environment unstated and paths hard-coded; ENIGMA specifics and project
state mixed into general files; gaps and one contradiction in the metagenome convention.

Fixed (commit 3f82ce9):
- `coral-data-modeling/scripts/`: `check_generic.sh` + `CheckGenericDir.java` (CORAL's validator against any
  ontology directory; tested on the Carlson IC50 brick against staged and installed ontologies),
  `stage_ontologies.sh`, `find_term.py`, `coral_build_lib.py` (tested by building and validating a small
  two-dimensional brick and its process file).
- New references `brick-format.md` (annotated example from that test brick), `packages.md`, `domains/enigma.md`
  (sample names, depths, campaign and people, taxon names, worked term decisions, data-family index; lifted out of
  the general files). `berdl-representation.md`: brick-to-table rules, the dimension-type prefix in column names,
  corrected statements on comment columns and obsolete tables. `ontology-terms.md`: finding and verifying terms.
  `ndarrays.md`: dropped guardrails restored (short context, method in protocol, null not `none`, data-type
  choice). `bervo-tabular.md`: worked example, `sys_typedef` columns, publishing checks.
- Metagenome convention split: rules stay in the skill; status, the mapping of existing data and open points moved
  to `docs/metagenome_modeling_status.md`. HQ/MQ wording reconciled with deliberate promotion; fraction codes are
  the lab's filter codes (F01, F02, F8, F10); manifest lineage claim corrected; undecided cases listed.
- `update-coral/scripts/`: shared `hubconf.py` (no hard-coded repository path); failure pattern covers the loaders'
  printed errors (checked against 11 past logs, about 380 clean cells, no false stops); non-zero exit on stop;
  `run_long.py` accepts multi-line code and reports timeouts; `coral_kernel.py` refuses code that looks like a
  change. A read-only probe was run through the relocated script to confirm it works. SKILL.md gained
  Environment, staging commands and "When a step stops".
- `sync-coral-to-berdl`: `sync_prep.sh` and `list_live_tables.py` moved in from the scratchpad (previous run is now
  an argument; syntax-checked, not yet run end to end); obsolete-drop wording matches the user's standing
  instruction.

Not verified: whether re-running `upload_brick` or `upload_process` duplicates (the skill tells the agent to
assume so); `sync_prep.sh` from its new location. A cold-start trial of the modelling skill by a fresh agent was
started on Kothari 2019 Tables S1-S3 (scratchpad only, nothing loaded).

## 2026-12-11 cold-start trial of coral-data-modeling, and fixes from it

A fresh agent, given only the skill, built a draft package from Kothari et al. 2019 (mSystems, Tables S1-S3:
mercury resistance of isolates) in the scratchpad. Nothing was loaded or written to the repository. It produced
three bricks that passed the validator on the second run and a list of 32 problems with the skill
(scratchpad `skill_trial/SKILL_FEEDBACK.md`; the draft itself is not a reviewed package and is not kept).

Fixed from that list:
- `find_term.py`: separates accepted units from a unit class whose children are accepted (the one validator
  failure in the trial); unit names from the file the validator reads; `--list <ontology>`; higher hit cap.
- `coral_build_lib.py`: a failed build no longer blocks the rerun (finished packages stay protected);
  `write_static` checks headers and required values against the typedef; `coral_names()` reads object and brick
  names from the newest export; `files_to_import.txt` in load order; settings read from the repository `.env`.
- `stage_ontologies.sh`: leaves out NCBI Taxonomy and GO (691 MB down to 250 MB), copies the `.txt` outlines.
- References: term stanza template and outline marker table (read from `txt2ont3.pl`); load order and the static
  `toolx.update_core` call; what to do with source names that are not in CORAL and with unresolvable source
  defects (hold out, list, ask); Protocol headers; one copy of the multi-variable marker.

Left for the user, because they are modelling rules: unit for a ratio to control; dose series and where a constant
compound goes; raw versus published derived values; yes/no calls; non-ENIGMA organisms and controls; when the
generic `Assay` process is right; data-type choice; campaign choice; lab versus person; year in a brick name;
units for pure numbers; whether a normalised series keeps its control point.

## 2026-12-11 coral-data-modeling: interactive use stated

The user said the skills need not yield a fully automated process; a new session should reach the level of this
one, where modelling questions are discussed and acted on as they arise. `SKILL.md` gained "How this skill is
meant to be used": stop at an uncovered choice, show options with an example from the data and a recommendation,
ask early, record the answer in the references. The questions the trial agent had to guess at are listed there as
ones to expect to raise, not as rules to be written in advance.

## 2026-12-11 metagenome questions for Lauren Lui narrowed

The user asked for the list of metagenome datasets still not found, then set two rules: do not ask a lab member
anything answerable from KBase or other sources we can reach (check first, e.g. Dylan Chivian's narratives), and
KBase-released metagenomes going into CORAL matters more than the old "finished" bin genomes. Test sequencing runs
are not wanted. Checked `AA-S-9-T` (reads on ipa, absent from the library mapping table): Lauren's Drive sheet
lists it as `ET163`, an isolate of Kelly Wetmore's that shared the lane, so it is not ENIGMA metagenome data;
noted in the inventory (section 7c-2). Remaining candidates for Lauren, pending a check of the KBase narratives:
contigs of the three FW106 2017 co-assemblies, and her bin sets for the 2019 samples other than FW106.

## 2026-12-11 KBase checked for the metagenome items before asking Lauren Lui

Listed sequence objects in all 284 KBase workspaces the user can reach (47,049 objects; scratchpad `mg2/`), and
searched by name. Results: (1) no KBase assembly of the FW106 2017-04-05 Fields-lab reads (Lauren's `AA_WF_A-C-Q`,
`AA_WF_B-O`); narrative 106666 assembled only the Arkin-lab 0.2 um reads (her `AA_WF_D-U` reads, a different
assembly, as found before). (2) Lauren's FW115-24 assemblies `AA_WF_E-F-T` and `AA_WF_G-H-W` are in narrative
54707 with 92 and 105 bins, so nothing is needed for them. (3) No KBase bin sets or whole assemblies for Torben
Nielsen's DP16D, FW021, FW104, FW215, FW300, FW301, FW301-02, FW301-10, FW303, FW305, FW602, GW199, GW715, GW928;
narrative 90581 (Tian et al. 2020) holds trimmed reads for eleven of those samples, 154 GenBank MAGs and 14
strain-resolved genomes from `FW106-02`/`FW106-10` bins. Lauren's archive README lists only the six FW106
assemblies, so there is no evidence she re-binned the others.

## 2026-12-11 provenance of FW106_bins.tgz

The user asked where `metagenomics/from_lauren/FW106_bins.tgz` on ipa came from. Archive metadata: all files owned
by `lmlui`, dated 2025-02-05; on ipa since 2025-02-06 11:17. Drive search found the context: the KBase CDM
hackathon's FW106 pilot (sheet "EB/FW106 data"; doc "Goals for CDM Hackathons", whose 2025-02-07 notes list
`shared/alexey_enigma_drop - 106 bins - GTDB output, .fna` as the environmental contig sets to load). So Lauren
packaged the bins and they were delivered through Alexey Kazakov's drop directory for that pilot. Noted in the
inventory. No email or Slack record was available to me.

## 2026-12-11 metagenomes: CORAL provenance assumed wrong

Read the README in Lauren Lui's `FW106_bins.tgz` for the user (a six-row table of assembly, campaign, filter and
where filtered; the FW106-10 row lacks a tab). It gives plain `FW106` as 0.2 um, while CORAL records that sample's
reads as sequenced from both the 0.2 and 10 um filter communities. The user decided: assume the provenance in
CORAL is wrong for these datasets; existing CORAL objects are deprecated or updated in place later, in one pass,
after a significant amount of the data has been processed. Recorded in `docs/metagenome_modeling_status.md` (open
point 1, with the two disagreements found so far).

## 2026-12-15 daily email shortened

- The 2026-12-15 combined email ran to about 3,500 lines because `sso_report.body_section` listed every ignored
  source file (3,424 in Kris's raw-data archive) and `cm_report.body` listed all 31 updated tables. User asked for
  only the most useful information.
- `sso_report.body_section` rewritten: one line per table (rows, change since the last report, source file status
  or the last gas reading per analyzer), a one-line source summary with counts (ignored files are counted, never
  listed; files NOT INGESTED still listed as ACTION), held ids grouped by reason with up to six ids each.
  `cm_report.body(..., compact=True)` (used by the combined email): one summary line, then only lagging tables
  (latest reading more than 6 h behind the run's latest, or fewer than a quarter of the median rows), resumed and
  still-silent counts, out-of-water lines; the full table list remains in the standalone cm email.
  `combined_report.py` prints the KBase token expiry once, after the STATUS items. Today's email re-rendered with
  the new code is 20 lines. Deployed to dipa; not yet committed.

## 2026-12-15 metagenome bins: inventory of what can be imported now

The user asked to start importing every bin set with complete data. Checked the ipa holdings bin by bin
(scratchpad `mg2/inv_ipa.py`, output `inv_ipa.tsv`): for 15 of Torben Nielsen's assemblies (623 bins, MetaBAT2
2.12.1, contigs >= 2,500 bp) and Lauren Lui's re-binning of FW106, FW106-02 and FW106-10 (66 bins, >= 1,500 bp,
GTDB-Tk log dated 2019-04-03), every binned contig is in its assembly with the same length and no contig is in two
bins. Raw reads for all 16 libraries are already in the EDR (`shotgun_metagenomics/`, from KBase 26837). Her three
2017 co-assembly bin sets (87 bins) lack their assemblies; FW301 and FW303 have no bins; HL1M-N is a test run.
CORAL already holds the 623 bins under old names. KBase narratives hold about 25 more assemblies, each with
CONCOCT, MetaBAT2, MaxBin2 and DAS Tool bin sets and an HQ list. Nothing written to the EDR or CORAL; batch 1
(the ipa sets) proposed to the user with open choices (filter fraction for the 2013-14 samples, whether cleaned
reads are stored, scope of the KBase batch).

## 2026-12-15 metagenome batch 1: fraction, cleaned reads, and how to handle the old CORAL records

Checked for the user: (1) Tian et al. 2020 (Microbiome, PMC7137472) methods say the 12 wells chosen for shotgun
sequencing were filtered (6-10 L) "with 0.2-um filters from May to August 2014"; the 12 non-"deep" Zhou-lab
libraries are those 12, so `-F02` stands. Four of their sample names carry 2012-13 dates (FW104, GW199, GW715,
GW928), which does not match the paper's stated period. (2) Torben Nielsen's cleaned reads are the input to his
SPAdes assemblies and to the read mapping whose coverage both his and Lauren Lui's binning used; the cleaning
pipeline is an undocumented placeholder protocol in CORAL. (3) In CORAL the old records are 16 cleaned Reads, 16
Assemblies and 623 Bins, linked only by 16 Reads Processing, 16 Metagenome Assembly, 15 Binning and 1 Refine Bin
process; processes hold object ids, not names; no brick refers to them and no benchmark uses their names.
Recommended renaming in place over withdrawing; awaiting the user's decision.

## 2026-12-15 metagenome bins batch 1: package built for review

User decisions: filter fraction confirmed from Tian 2020 (0.2 um); cleaned reads are stored; FW301 registered as an
assembly without bins; old CORAL records are renamed in place (ids kept), not withdrawn.
Built `coral_import/metagenome_bins_batch1_20261215/` with `tools/build_metagenome_bins_batch1.py` from listings
exported from ipa (kept under `source/`): 16 assemblies, 18 bin sets, 689 bins (623 Torben Nielsen, 66 Lauren Lui);
`names.tsv`; EDR plan (17,790 files, 350 GB, of which 313 GB cleaned reads) and 721 manifest rows; in-place rename
map for 655 CORAL records (16 Reads, 16 Assemblies, 623 Bins); three protocol descriptions to replace; new records
for Lauren Lui's 66 bins with three Binning processes and one protocol. The builder asserts that each of the 623
existing CORAL bins has exactly the contigs of the file it is renamed from and that assembly contig counts match.
Left out of the copy: BAMs, BWA indexes, per-position coverage (32 GB) and Prodigal's candidate-start list (23 GB).
`tools/register_nielsen_2019_assemblies.py` (to run on dipa; dry run by default) was run in dry-run mode against
the live EDR: nothing in place, no conflicts. Nothing written to the EDR or CORAL.

## 2026-12-15 metagenome EDR layout: one folder per sample

The user did not want a `<sample>-F02/` folder beside the existing `<sample>/` folder. Changed the convention
(`domains/metagenomes.md`, sections 3 and 4) and the batch 1 builder: assemblies go in the sample's existing folder
(`<sample>/assembliesAndAnnotations/<source>.a<n>/`), the fraction stays in the assembly name only, and the
manifest ID is the sample. Package rebuilt (14 sample folders, no new top-level folders); dry run against the EDR
still shows no conflicts.

## 2026-12-15 metagenome layout and the isolate-to-metagenome mapping

The user asked how one folder per sample interacts with the isolate mapping, given that a filter fraction is a
Sample in some campaigns (2024: `20240529-EFP01-F01`) and a Community of a Sample in others (`FW106-061015`).
Read `genome_processing/local_apps/find_environmental/map_shotgun_reads_to_indices.py` and its job files: the
mapping takes manifest rows of Data Type "Reads" per Sample ID and uses only the first complete R1/R2 pair, so for
a sample with several libraries one library is mapped and the rest ignored (FW106-061015: the 0.2 um library only;
FW106-04-05-17-11: one of five; EB106-02-01: one of four). The planned Assembly and Bin rows are ignored by it, and
a `_clean.fastq.gz` Reads row does not change which pair is chosen. Convention clarified: a fraction that is itself
a Sample is its own source, with no suffix added. Recommended to the user: keep one folder per sample, and make the
mapping unit the source (fraction), pooling that source's libraries; no pipeline change made.

## 2026-12-15 EDR metagenome layout: two proposals reviewed

Proposed (A) one folder per sample with a manifest Source column and bins as siblings of the assembly, and (B) one
folder per source. Reviewing them against the isolate scripts showed my claim that those scripts walk
`assembliesAndAnnotations/*/` was wrong: they are manifest-driven (rows of Data Type Genome; folder from the third
path component of File Name; file prefix = the manifest ID). Consequences recorded for the user: under A the bin
files would need the sample as prefix or the scripts changed; under B the ID is the source and the isolate
conventions carry over. No change made; decision pending.

## 2026-12-15 EDR metagenome layout: sample folder with source folders; coverage brick checked

User direction: one folder per sample, a folder per source beneath it only where the sample has fractions (no
doubled names for sediment), bin sets nested under assemblies, a pool-specific folder for pooled assemblies, the
2024 filter samples regrouped under their parent sample, genome scripts forked for this area. Checked the coverage
brick: `isolate_environment_map_261030.hndarray` (Brick0002156, 61 samples x 1,346 genomes, three variables) links
its sample dimension to CORAL Samples by the EDR folder name and is built by the isolate update
(`update_genome_bricks.sh`, clearinghouse repository). Five sample folders hold two fractions (FW106-061015,
FW301-061015, FW106-04-05-17-11, GW271-03-29-17-5, FW115-24-04-05-17-11); 33 folders hold more than one library.
Implications reported to the user; no files changed.

## 2026-12-15 EDR metagenome restructure planned (dry run); communities checked

User decisions: single-fraction water samples are nested under a source folder; the isolate coverage brick links to
Communities. Checked CORAL: none of the 130 Communities on the EDR metagenome samples covers more than one filter
size. Twelve Reads (the Tian 2020 libraries) are recorded as sequenced from both the 0.2 and 10 um communities,
which the paper contradicts; the 2017 water samples have no fraction-level Community (theirs are per library and
not attached to the sample); sediment has one Community named for the sample; the 2024 fractions each have one.
Convention section 3 rewritten to the agreed layout. `tools/plan_edr_metagenome_restructure.py` (read-only) wrote
`edr_changes/metagenome_restructure_20261215/`: 64 folders become 60 sample folders with 69 sources (36 without
fraction, 20 F02, 7 F01, 4 F8, 2 F10); 212 files move (92 read files, 92 count files, 28 coverage files), 492
stay; 92 of 338 manifest rows are rewritten. Nothing moved.

## 2026-12-15 correction: 2017 water samples have no Communities in CORAL

Traced the FW106 2017-04-05 records for the user. Correction to the previous entry: CORAL has no Community at all
for the 2017 water samples (FW106, FW115-24, GW271); what I took for per-library communities were read file names.
CORAL holds eleven Samples per well and date (aliquots `-17`, `-17-2` ... `-17-11`, each from its own Sampling
process on the Location) and 22 Reads for the three wells with no producing or consuming process. The only link
from those reads to a sample is outside CORAL: the EDR file
`raw_sequencing_archive_files/scripts/metadata_arkin_2018.tsv`, which assigns Fields-lab libraries to aliquot
`-11` ("16S/18S RNA") and Arkin-lab libraries to aliquot `-2` ("MG, E, II").

## 2026-12-15 2017 water aliquots: campaign records found

The user confirmed the aliquot assignment (Fields-lab libraries from `-11`, Arkin-lab from `-2`) and pointed to
the field test plan. Found on Drive the draft plan ("Sediment Nitrate Sulfate Campaign Phase I Field Test Plan",
2016-11) and its measurement list ("2_2017_0112_ENIGMA_List of Measurements"): 5 L onto a 0.2 um filter with the
flow-through captured on a 0.1 um filter for Zhou/Fields DNA; 2 L unfiltered for Arkin metagenomics, enrichments
and interspecific interactions (the aliquot described "MG, E, II"). The numbered aliquot list itself was not found
in those two documents. Recorded in `docs/metagenome_modeling_status.md`.

## 2026-12-15 EDR metagenome layout settled; plans regenerated

User decisions: every top-level folder is a CORAL Sample name; the 2024 filter-sample folders stay as they are
(in CORAL `20240529-L8-SZ2` is a sibling imaging sample, not the parent of the `-F01`/`-F8` Samples, so regrouping
was withdrawn); the 20 older water samples (15 with one fraction, 5 with two) are nested under source folders; no
manifest columns are added. Regenerated `edr_changes/metagenome_restructure_20261215/`: 172 files move (76 read
files, 76 count files, 20 coverage files), 76 manifest rows get a new File Name and nothing else changes. Wrote
`tools/apply_edr_metagenome_restructure.py` (dry run by default; checks sources, destinations, manifest drift and
single filesystem) and dry-ran it against the live area: all 172 moves possible, manifest as expected. Convention
updated; batch 1 package rebuilt on the nested paths with cleaned reads named `_clean_paired.fastq.gz`. Nothing
moved or copied.

## 2026-12-15 EDR metagenome restructure applied on dipa

With the user's go-ahead, ran `apply_edr_metagenome_restructure.py --apply` in `/data/edr/shotgun_metagenomics` on
dipa: 172 files renamed into source folders (20 water samples), the manifest replaced (old one kept as
`manifest-261215-before-restructure.tsv`). Verified: a second run reports all 172 moves done; the installed
manifest is byte-identical to the planned one; all 338 manifest files exist; 338 read files present; 2024 and
sediment folders untouched. NOT done on niya. `/data/edr/copy.sh` shows the niya-to-dipa sync is
`rsync -ave ssh ./ dipa.lbl.gov:/data/edr/` with no delete: if run before niya is restructured it would put the
76 read files back at their old paths on dipa and overwrite dipa's manifest with niya's. The isolate mapping
pipeline still groups by Sample ID and must not be run on this area until it is changed.

## 2026-12-15 batch 1 copy to the EDR started on dipa

With the user's go-ahead (over ssh, not NFS): installed `scripts/register_nielsen_2019_assemblies.py` and a copy of
the package (`scripts/register_nielsen_2019_assemblies_package/`) in `/data/edr/shotgun_metagenomics` on dipa and
started `--apply` there in the background (log `scripts/register_nielsen_2019_assemblies.log`). The script was
first changed to fetch Lauren Lui's archive once and reuse one ssh connection, and tested in a scratch directory
on dipa with four files (rsync file, bin file, two archive members): files, `bins.tsv` and manifest append all
correct. 17,790 files, 350 GB, pulled from ipa; smallest files first; manifest rows are appended only when every
file is in place.

## 2026-12-15 EDR metagenome restructure applied on niya

At the user's request, while the batch 1 copy runs on dipa. niya (`niya.qb3.berkeley.edu`, master copy at
`/auto/sahara/namib/home/gtl/enigma-data-repository/shotgun_metagenomics`) had the old layout and the same manifest
dipa had before (md5 eb45ee6f...); it has no read-count files, so the planner was run there against its own area:
96 moves (76 read files, 20 coverage files), identical to dipa's plan minus the count files, and the same new
manifest (md5 342acc3b...). Applied with `apply_edr_metagenome_restructure.py --apply`: 96 files moved, manifest
installed (old one kept as `manifest-261215-before-restructure.tsv`), a second run reports everything done. A
first attempt did nothing because niya's login shell (tcsh) broke the quoting of an inline command; the apply was
then run from a script file. The hourly `run_all.sh` on niya does not reference this area. dipa and niya now have
the same layout and manifest; dipa additionally has the read-count files and the batch 1 files being copied.

## 2026-12-15 KBase metagenome batch (Dylan Chivian's 2022 narratives): inventory and draft names

User decisions: import the DAS Tool bin sets only, with the HQ bins as MAGs; copy the trimmed reads to the EDR;
work in parallel with the batch 1 copy. Pulled object lists, provenance and DAS Tool/HQ bin membership for the 15
narratives (scratchpad `mg2/kb_inv.pkl`; scripts kept in `coral_import/metagenome_bins_batch2_kbase_draft/`).
Pipeline recorded by KBase: import reads, merge libraries (some before and some after trimming), Trimmomatic,
metaSPAdes (contigs >= 2,000 bp), MaxBin2 / MetaBAT2 / CONCOCT, DAS Tool, CheckM filter (completeness >= 90,
contamination <= 5) giving the HQ sets, bins extracted as assemblies, RAST genomes. Result: 23 assemblies (3.7 Gb)
on 18 sources, 752 DAS Tool bins, 295 HQ bins; every KBase raw library matches a read file already in the EDR; 37
trimmed read sets were inputs to an assembly or a binner. Draft source and assembly names in
`assemblies_draft.tsv` (assembly numbering still to be put in library-date order). Nothing downloaded.

## 2026-12-15 ontology: Promote Bin process term installed

The user approved adding the term. Built `coral_import/ontology_update_20261215_promote_bin/` (baseline and
production copies of `process_ontology.obo/.txt`): `PROCESS:0000055 Promote Bin`, under Assembly beside Refine Bin,
hidden like it. Checked that neither host had drifted from the baseline; backed up both hosts' files as
`*.pre_promote_bin_20261215`; installed on stout and coral-enigma (checksums agree); reloaded with
`run_long.py "toolx.upload_ontologies()"` (recorded in the hub notebook); read-only probe shows the term with its
parent and definition, 56 PROCESS terms (as in the file), ME terms unchanged at 521.
Also checked for the KBase batch: all 295 HQ bins have exactly the contigs of the DAS Tool bin with the same
number (so Promote Bin is the right process), and all 48 raw libraries in Dylan Chivian's narratives exist as
CORAL Reads under the same names.

## 2026-12-15 metagenome bins batch 2 (KBase, Dylan Chivian 2022): package built for review

User decisions: paired trimmed read sets only; assemblies numbered by library date then name. Built
`coral_import/metagenome_bins_batch2_kbase_20261215/` with `tools/build_metagenome_bins_batch2_kbase.py` from the
KBase inventory (kept gzipped under `source/`): 44 trimmed read sets, 23 assemblies on 17 sources, 23 DAS Tool bin
sets with 752 bins, 295 MAGs (each HQ bin asserted identical to its DAS Tool bin), 295 RAST genomes, 6 protocols
written from KBase's recorded parameters, 680 processes (44 Reads Processing, 23 Metagenome Assembly, 23 Binning,
295 Promote Bin, 295 Genome Annotation), 1,409 manifest rows. Builder checks: every raw library is an existing
CORAL Reads record; no new name exists in CORAL. Nothing downloaded; the KBase download and registration script
is not written yet. The draft folder was replaced by this package.

## 2026-12-15 batch 2: KBase download script written, tested, full download started (staging only)

With the user's go-ahead. `tools/register_chivian_2022_kbase.py` fetches into a staging copy of the EDR layout
(`/scratch/jmc/edr_staging_batch2`), with the KBase token read from the repository `.env`: reads from the blob
store (size and MD5 checked), assembly FASTA (contig count checked), one FASTA per DAS Tool bin cut from the staged
assembly (every contig in the assembly, none in two bins), each MAG's KBase-extracted assembly (must equal its
bin's sequences), and for each RAST genome a GFF3, protein FASTA and gene FASTA written from the genome object
(RAST genomes have no GenBank file in KBase, so the package now registers `<mag>_RAST.gff`). Tested on the
smallest narrative (106662, without reads): assembly 58 contigs, one bin, MAG identical to its bin, 3,906 CDS;
0 problems. Full download started in the background (log `/scratch/jmc/edr_staging_batch2.log`). Nothing written
to the EDR for batch 2; the copy to dipa and the manifest rows wait for the staged files to be checked and for the
user's OK.

## 2026-12-15 batch 1 CORAL rename: scripts written, preflight clean (nothing changed)

At the user's request, while the copies run. Probed the hub read-only for how these records are stored: the name
is in `SDT_<Type>.name` and in the name index (`SYS_ObjectTypeID.upk_id`, keyed by type and id); a Bin stores its
assembly by NAME (`SDT_Bin.assembly`); processes link by id; no other collection holds the old names.
`tools/build_batch1_rename_scripts.py` writes, from `rename/rename_map.tsv`, `rename/01_preflight.py` (read-only)
and `rename/02_rename.py` (saves the records, then guarded updates of name, link, name index and each bin's
assembly name; verifies). Preflight run on the hub with `coral_kernel.py`: 16 Reads, 16 Assemblies and 623 Bins
found with the expected names and links, no new name taken, name index agrees, no bins outside the plan on these
assemblies; 32 process-input and 655 process-output links stay attached by id. A first preflight run lost its
connection because of two slow whole-collection scans, which were removed; no kernel was left behind. Also fixed
a hard-coded hub address left in `coral_kernel.py`. `02_rename.py` has NOT been run.

## 2026-12-15 batch 1 CORAL rename applied

The user approved renaming all 655 records without waiting for the EDR copy. Repeated the read-only preflight (0
problems), staged `02_rename.py` on the hub as
`data_import/data/metagenome_bins_batch1_02_rename_20261215.py` (checksum confirmed) and ran it with
`run_long.py` (recorded in the hub notebook): records and index entries saved to
`metagenome_bins_batch1_records_before_20261215.json` on the hub, then 16 Reads, 16 Assemblies and 623 Bins renamed
in place with their links, name index entries and each bin's assembly name; the script verified 655 of 655 and no
bin names an old assembly. Independent probe afterwards: sample records and index entries carry the new names, no
old-style bin or cleaned-read names remain, collection counts unchanged (623 Bins, 3,427 Assemblies, 21,057 Reads),
and a lookup through CORAL's data provider by a new bin name returns the same id. Still to do for batch 1 in CORAL:
read counts of the cleaned reads, the three protocol descriptions, Lauren Lui's 66 bins, the sync. The new links
point to EDR files that are still being copied.

## 2026-12-15 batch 1 CORAL: protocol descriptions replaced, Lauren Lui's bins loaded

With the user's go-ahead. (1) `rename/03_protocols.py` (guarded: writes only where the description is still the
placeholder; previous records saved on the hub) run with `run_long.py`: `nielsen-2019-reads`, `-assembly`,
`-binning` now describe what the logs show. (2) Staged the three import files (checksums confirmed) and ran
`import_to_coral.py` with `run_import.py`: IMPORT OK. Probe afterwards: protocol `lui-2019-metabat2-binning`
(Protocol0000080); 66 new bins, 15/22/29 on `FW106-06-09-14-F02.a1`, `FW106-061015-F02.a1`, `FW106-061015-F10.a1`
(Bin0000624-0000689; Bins 623 -> 689) with 66 name-index entries; Binning processes Process0224177-0224179 by
Lauren Lui, each with the right assembly as input. Remaining for batch 1: read counts of the cleaned reads, sync.
Also answered: the metagenome area has `scripts/count_reads.pl` on dipa only (added 2026-12-03, run by hand); it
is not on niya and nothing schedules it there.

## 2026-12-15 niya: read counting for the metagenome area, hourly

At the user's request. Copied `count_reads.pl` (the dipa version, unchanged) to
`niya:.../shotgun_metagenomics/scripts/` and added `run_all_mg.pl`, an hourly driver for the area's scripts (only
`count_reads.pl` for now; output appended to `scripts/run_all_mg.log`); sources kept in `edr_changes/scripts/`.
Confirmed niya's 338 read files match dipa's in path and size, then copied dipa's 338 `_reads_count.txt` files to
niya (no overwrite) so nothing is recounted: dry run and first real run report "0 to count, 338 up to date".
Added to jmc's crontab on niya: `30 * * * * (/bin/pgrep run_all_mg.pl || .../scripts/run_all_mg.pl)`, alongside the
existing isolate job; the previous crontab is saved as `scripts/crontab_before_run_all_mg_20261215.txt`.
`run_all_mg.pl` is not yet on dipa.

## 2026-12-15 read counts and compression checked across the EDR (nothing changed)

For the user. (1) Recounted the five cleaned-read files that have reached dipa: FW021 204,124,864; FW104
183,884,426; FW106 166,936,798 (equal to Torben Nielsen's mapping log); FW602 170,304,858; GW928 148,651,396.
CORAL holds about a tenth of each (20.4, 19.6, 18.7, 18.8, 15.5 million); not yet corrected, eleven files still to
arrive. (2) Scanned every Reads row of every EDR manifest on dipa by gzip magic bytes: enrichments 1,190,
genome_processing 4,865, shotgun_metagenomics 338 are all gzipped; one manifest file is empty (0 bytes):
`genome_processing/FW106-PBR-R2A-2-30/reads/ont/FW106-PBR-R2A-2-30_2025-12-11_raw.fastq.gz`; one row under
`genome_processing/genomes_from_bradley` names a missing file. Outside the manifests there are 201 uncompressed
fastq files (223.5 GB), 199 under `genome_processing/<strain>/assembliesAndAnnotations/<strain>.2/` (working
copies delivered with Lauren Lui's assemblies) and 2 in the withdrawn area. (3) FW602 and FW305 raw reads are
different files; the EDR counts give FW305 2 x 89,442,869 = 178,885,738 (as in CORAL and KBase) and FW602
2 x 87,051,625 = 174,103,250, so CORAL's and KBase's FW602 value (178,885,738) is a copy of FW305's. Compared
CORAL with the EDR counts for all 146 metagenome libraries that have a same-named CORAL record: FW602 is the only
real mismatch. (The eight 2024 filter samples' CORAL Reads of the same name are the 16S amplicon reads, not the
shotgun reads; the shotgun reads are not in CORAL.)

## 2026-12-15 Monthly Progress Update slides for December (Google Slides and tracking sheets)

For the 2026-12-16 Aim 1 (9 am) and Aim 3 (11 am) meetings. The same was done on 2026-11-17 and never logged here
(found in that session's transcript); deck ids and the procedure are now in the memory note `mpu-slides`. In each
of the user's three decks the November slide was duplicated (`mpu_2026_11_archive`) and placed behind the
"previous" divider (directly after slide 1 in the TROLL/HOBO deck, which has none), the title month changed, and
the progress and next-step bullets replaced with text the user reviewed: SSO Data Integration (sso_staging kept
current, data corrections, reference gas labels; inventory of data not yet in CORAL), Automatic Import of
Continuous Monitoring Data (year-round out-of-water rule and fault values; clock corrections), Export Isolate
Data (metagenome naming standard with 16 assemblies and 689 bins in CORAL and 23 assemblies, 752 bins, 295 MAGs
being staged; fitprivate scaffold accession table; Taxon cleanup). Read back and rendered; the Aim 3 text box was
reduced from 17pt to 14pt to clear the footer. Tracking sheets: December set to "Updated w/ Progress" in
`2025_SSO_Projects` AB12 and AB14 and `2025_EnvAtlas_Projects` AB15 (rows had moved since November; found by
project name). Nothing in this repository changed.

## 2026-12-16 EDR: empty Nanopore file repaired, layout documented, withdrawn area and snapshots, KBase batch copying

At the user's direction.
- Batch 1 copy on dipa finished overnight (17,790 files, 721 manifest rows appended); KBase download finished
  (0 problems; 222 GB staged: 44 trimmed read sets, 23 assemblies, 752 bins, 295 MAGs, 295 genomes).
- Empty reads file `genome_processing/FW106-PBR-R2A-2-30/reads/ont/FW106-PBR-R2A-2-30_2025-12-11_raw.fastq.gz`
  (0 bytes on niya and dipa, a failed copy): the complete file is at the source named in the manifest,
  `/usr2/people/hirapanna/Plasmidsaurus_20240326/Lesea_R2P_results/Lesea_R2P_4/reads/raw_reads.fastq.gz`
  (636,382,347 bytes). Replaced on niya (gzip test passed, MD5 e6a882e5... equal to the source) and on dipa (same
  MD5, gzip test passed); stale count files (read_count 0) removed so the hourly job recounts.
- Withdrawn area: `shotgun_metagenomics_withdrawn/` holds four sediment read files (FWB306-05 and -06 RepC) at
  `<sample>/reads/illumina/`, which is already the layout for a sample without fractions; its manifest has the same
  six columns. `withdraw.pl` keeps a file's full relative path, so nested paths are mirrored; it handles reads only
  and has niya's path hard-coded. No change needed.
- Snapshots `manifest-261216.tsv` (read-only): niya `shotgun_metagenomics` (338 rows) and
  `shotgun_metagenomics_withdrawn` (8 rows); dipa `shotgun_metagenomics_withdrawn`. dipa's main-area snapshot is
  taken after the KBase batch's rows are appended. Earlier snapshots on dipa made read-only. New batch 1 files on
  dipa (20,843 files and folders) moved from group bsgc to enigma like the rest.
- Skill documentation: `domains/metagenomes.md` sections 3 to 5 now describe the layout as applied (reads naming,
  two hosts and the no-deletion sync, withdrawn area, snapshots, scripts with their status); pointer added in
  `domains/enigma.md`; memory updated.
- KBase batch: staged tree checked against the plan (all 680 plan items and 1,409 manifest files present, 752 bins
  indexed, CDS counts right on 25 sampled MAG genomes); copy to dipa started (rsync over ssh, no overwrite).
- Running: `count_reads.pl` on dipa for the 16 cleaned-read files (for the CORAL count corrections).

## 2026-12-16 EDR-to-Lakehouse file mirror documented

The user pointed out a third sync I did not know: `dipa:/data/edr/sync_berdl.sh` mirrors the EDR's files to BERDL
object storage (`cdm-lake/tenant-general-warehouse/enigma/datasets/enigma-data-repository`), separately from the
CORAL table sync. Read the script (rclone through a SOCKS tunnel; four stages ending in a guarded delete of
objects no longer in the source; source is dipa). Documented in `skills/sync-coral-to-berdl/SKILL.md` ("The EDR
file mirror is a separate sync"), with pointers in `coral-data-modeling` `domains/metagenomes.md` and
`domains/enigma.md`, and saved as a memory. Confirmed the table sync rewrites the new CORAL links
(`https://genomics.lbl.gov/enigma-data/...`) to the mirror's `enigma-data-repository/...` paths. Not run.

## 2026-12-16 batch 2 (KBase) loaded into CORAL

With the user's approval, before the table sync so one sync covers both batches (the user also said the table sync
need not wait for the file mirror). Preflight probe: none of the 6 protocol, 44 Reads, 318 Assembly, 752 Bin or
295 Genome names existed; all 36 raw Reads named as inputs exist; Promote Bin, Dylan Chivian and Core Pilot terms
present. Staged the ten files on the hub (checksums confirmed) and ran `import_to_coral.py` with `run_import.py`:
IMPORT OK. Probe afterwards: Reads 21,057 -> 21,101; Assemblies 3,427 -> 3,745; Bins 689 -> 1,441; Genomes
7,796 -> 8,091; Protocols 80 -> 86; Processes 102,295 -> 102,975, each the exact expected increase; processes by
protocol 38 + 6 Reads Processing, 23 Metagenome Assembly, 23 Binning, 295 Promote Bin, 295 Genome Annotation; none
with an empty input or output. Sample lineage checked: trimmed reads -> `FW106-04-05-17-2-F02.a1` -> Binning (9
bins) -> Promote Bin -> `FW106-04-05-17-2-F02.mag1` -> Genome Annotation -> `FW106-04-05-17-2-F02.mag1.1`
(138 contigs, 4,375 genes). The files are still being copied to dipa, so the new links do not resolve yet.

## 2026-12-16 read counts corrected in CORAL

`count_reads.pl` on dipa finished the 16 cleaned-read files. FW215 and FW305 (the two that had been uncompressed)
match CORAL exactly; the other 14 are about ten times CORAL's values, confirming that the old counts were taken
from compressed files. As approved ("make all corrections at once"): `rename/04_read_counts.py` (guarded by name
and old count; previous records saved on the hub) run with `run_long.py`: 14 cleaned-read counts and the FW602 raw
reads count (178,885,738 -> 174,103,250) corrected, 2 unchanged; old and new values in
`rename/read_count_corrections.tsv`.

## 2026-12-16 CORAL-to-Lakehouse table sync (sync-20261216-145955)

Run without waiting for the file mirror, as the user allowed. Preparation with `sync_prep.sh` from its new place in
the sync skill (first full run from there; worked): typedef unchanged; COMO and the process ontology changed;
all 2,255 bricks reused; 9 changed tables (`sdt_assembly`, `sdt_bin`, `sdt_genome`, `sdt_protocol`, `sdt_reads`,
`sys_oterm`, `sys_process`, `sys_process_input`, `sys_process_output`); no obsolete tables, no comment-only
changes. `run_sync_pipeline.py --prefer-env-file --skip-delta-compat --resume --apply-obsolete-drops`: passed;
foreign keys 91 of 91 on 14 source tables; schema references regenerated and copied. The Lakehouse now has the
batch 1 names and corrected read counts, Lauren Lui's 66 bins, the KBase batch (318 assemblies, 752 bins, 295
genomes, 44 read sets, 680 processes) and the Promote Bin term. Repository links in the tables point to files the
EDR mirror has not carried yet.

## 2026-12-17 catch-up after an unnoticed overnight gap; read-provenance package drafted

- The watcher on the KBase copy never notified me, so nothing ran overnight; work resumed when the user asked at
  13:00. Since then on dipa: all 2,022 KBase files confirmed present with the staged sizes; registration script and
  package installed in `scripts/`; 1,409 manifest rows appended (2,468 rows, no missing files, no duplicates);
  snapshot `manifest-261217.tsv`; `count_reads.pl` started for the 44 trimmed read sets.
- Push to niya (approved if additions only): dry run showed 19,886 files to add, 73 folder timestamps, and one
  existing file differing (`manifest.tsv`, whose 338 niya rows are all in dipa's manifest); real push started on
  dipa (`scripts/push_to_niya_20261217.sh`, no overwrite, manifest excluded).
- File mirror: delete dry run (`sync_berdl.sh --delete-dry-run --start-at pass3`) started 13:01, still listing.
- Draft for review, nothing loaded: `coral_import/metagenome_read_provenance_20261217/`
  (`tools/build_metagenome_read_provenance.py`): 9 new groundwater filter Communities with Filter processes, 130
  Shotgun Sequencing processes (22 onto the new Communities, 108 onto existing sediment Communities), 2 protocols;
  4 control and blank read sets left unlinked. Based on Lauren Lui's Drive sheet read in full. Decided against
  renaming the 2013-15 filter Communities to source names: 797 Communities of that survey share the naming, and the
  coverage brick can link to them by their existing names.

## 2026-12-17 file mirror started; FW115-24 date settled

- Mirror delete dry run listed 1,105 objects, not only moved files: 96 old paths of moved files (the 76 count
  files were never mirrored), 1 stale count file, and 1,008 objects under
  `field_automated_measurements/continuous_monitoring/staging/` and `.../sso_staging/` that those pipelines had
  pruned on dipa. That did not meet the pre-approved condition, so I stopped and asked. The user approved deleting
  them (the same data are in tables in the enigma tenant). Real mirror started on dipa at 14:08 with
  `./sync_berdl.sh --screen` (screen session `edr_rclone_two_pass`, log `/tmp/sync_berdl_screen.log`).
- FW115-24: CORAL has eleven samples dated 2017-04-05 for that well and no sample of any well dated 2017-04-10, so
  the 4/10/2017 in Lauren Lui's sheet is an error; no new samples needed. Draft provenance package README updated.

## 2026-12-17 read-provenance package loaded and synced

The user confirmed the draft's choices (Hazen Lab filtered on site, Arkin Lab at LBNL; Arkin Lab credited with
sequencing; test-run read sets included) and asked for no date on the three LBNL Filter processes; then approved
loading. The hub's single-user server was not running (HTTP 424; `servers: {}`), so I started it through the hub
API before the preflight. Preflight clean (no name clashes; 6 samples, 130 reads and 30 existing communities
found; none of the reads already a process output). Staged four files (checksums confirmed), `run_import.py`:
IMPORT OK. After: Communities 4,924 -> 4,933, Protocols 86 -> 88, Processes 102,975 -> 103,114 (9 Filter + 130
Shotgun Sequencing); sample chain Sample -> Filter (Arkin Lab, no date) -> `FW106-04-05-17-2-F02` -> Shotgun
Sequencing (2018-07-27) -> reads. One verification query of mine (a nested scan of reads against all processes)
timed out against ArangoDB; the database answered normally afterwards and I replaced it with a check on the next
export: the only Arkin-lab reads still without a producing process are the 4 blanks and controls.
Table sync sync-20261217-144454: 5 changed tables (`sdt_community`, `sdt_protocol`, `sys_process`,
`sys_process_input`, `sys_process_output`), passed, foreign keys 47 of 47, no row-count or comment mismatches.

## 2026-12-17 isolate-to-metagenome mapping made per source; run queued behind the SCOP jobs

The user asked for the scripts to be updated next and the mapping started as soon as it works, on their cluster
after the SCOP jobs finish. Read the pipeline in `genome_processing/local_apps/find_environmental` (2,700 lines):
mapping (sample x 64 Bowtie2 indices of 48 genomes) -> `pslMeta_all_genomes.py` (one .tab per sample and genome in
each genome's folder) -> `pslMetaCov_all_samples.py` / `_all_genomes.py` (.cov per sample and per genome). Changes
(sources in `edr_changes/find_environmental/`, originals under `original/`):
- `pipeline_common.mapping_units()`: the unit is the source, the folder directly above `reads` in the shotgun
  manifest paths; all raw R1/R2 pairs of a source; processed reads ignored.
- `map_shotgun_reads_to_indices.py`: maps all libraries of a source in one Bowtie2 run; redoes a PSL whose log shows
  a different set of read files; `--dry-run`, `--only`, `--sge-parallel` (the old SGE mode ran one job at a time),
  `--sge-priority`.
- the three downstream scripts ignore PSL and tab files of ids that are no longer units (nothing is deleted) and
  write `<source>_isolate_genomes.cov` beside the source's reads.
- `carry_over_psl_to_sources.py` (one-off): renames existing PSL and log files to the new source name where the
  source has one library and the log shows that library was the one mapped.
Installed on dipa and niya with the previous versions kept as `*.bak_20261217`; carried over 960 results for 15
sources on each host. Dry run on dipa: 69 sources x 64 indices, 2,244 jobs needed for 37 sources. A past
single-library job took about 1 h 45 min on 4 cores; the new jobs pool 2 to 13 libraries. Launcher
`launch_mapping_after_scop.sh` started on stout: polls every 10 minutes and starts the driver through SGE (40 jobs
at a time, 4 threads, default priority) once no SCOP job of the user's remains (128 on the cluster now). Log
`/scratch/jmc/isolate_mapping_20261217.log`. Bin and MAG quality scripts not started.

## 2026-12-18 niya brought up to date; file mirror uploaded, its delete stage stopped at the limit

- Push to niya finished 2026-12-17 16:10 (rsync exit 24: a temporary count file vanished mid-run). Second pass today:
  nothing left to add, no existing file differing in size. Confirmed niya's 338 manifest rows are all in dipa's,
  installed dipa's manifest on niya (2,468 rows; previous kept as `manifest-261218-before-batches.tsv`), snapshot
  `manifest-261218.tsv`; every manifest file exists on niya; `count_reads.pl --dry-run` there: 0 to count, 398 up
  to date. Read counting of the 44 trimmed sets finished on dipa (60 of 60 processed-read counts).
- File mirror (`sync_berdl.sh`): small files, symlinks and large files finished (large stage 1.456 TiB, done
  07:05). The small-file log has 256 "Failed to copy: expected element type <Error> but have <html>" lines from
  14:28 on 12-17, which look like transient gateway errors that rclone retried (the stage ended normally). The
  delete stage refused: 3,062 objects against the limit of 2,000. They are the 1,105 the user approved, plus 1,920
  old-name PSL and log files that my carry-over renamed on 12-17 (uploaded again under the new names), 36 more
  pruned monitoring staging files and one temporary count file. Not deleted; asking the user.
- Mapping launcher still waiting: SCOP jobs are still being submitted (84 on the cluster at 08:37).

## 2026-12-18 file mirror re-run with its delete stage enabled

The user approved deleting the Lakehouse copies of mirrored files that were renamed. Started `sync_berdl.sh`
again on dipa in its screen session with `MAX_DELETE=3200` (the list was 3,062: the 1,105 approved on 12-17, 1,920
old-name mapping results, 36 more pruned staging files, 1 temporary file; the limit is set just above so that an
unexpected jump still stops it). Running all stages again also settles the 256 small files that hit a gateway
error on the first attempt, since each stage uploads only what is missing.

## 2026-12-18 file mirror complete

`sync_berdl.sh` (second run, `MAX_DELETE=3200`) finished at 12:04 with exit 0: no upload errors in either stage
log today, and the delete stage removed 3,062 objects, the reviewed count. The Lakehouse copy of the EDR now
matches dipa. Mapping launcher still waiting (8 SCOP jobs running at 14:37).

## 2026-12-18 mapping started on the cluster with a slot throttle; bin quality test started on niya

The user asked to start deploying mapping jobs on the cluster now, leaving a few slots open, and to test CheckM2 and
GTDB-Tk on one bin set before building the rest.
- `map_shotgun_reads_to_indices.py`: new `--sge-keep-free N`. Before each submission it counts open slots (less its
  own queued jobs) and waits while fewer than N would remain. It also leaves alone every host that a queued job has
  asked for by name: the user's four `cleanup_host` jobs each need a whole host (porter, stout, node2, node3), and
  new jobs landing there would keep them waiting. Jobs are submitted with `-q` limited to the other hosts.
  Installed on dipa and niya.
- Launcher replaced by `launch_mapping.sh` (the wait-for-SCOP launcher was stopped and removed): 30 jobs at most, 8
  slots kept open, 4 threads, default priority, log `/scratch/jmc/isolate_mapping_20261218.log`. Two false starts:
  my stop command matched its own shell; then the first three jobs failed because jobs start in the submit
  directory and `/scratch` exists only on stout (deleted those three jobs; the launcher now submits from
  `mapped_psl` on the dipa mount). Running since 14:53; jobs are executing on new-porter, new-stout, node1, node6.
- Bin quality test on niya: `EB106-03-02.a1.bset1` (4 bins), CheckM2 with the list of bin FASTA files and GTDB-Tk
  2.7.2 with a batch file, 10 threads, results in `<bin set>/checkm2/` and `<bin set>/gtdbtk-2.7.2/`. A first
  attempt found no bin set (the index file is `<bin set>.bins.tsv`, not `bins.tsv`) and created one empty folder
  in the area, which I removed.

## 2026-12-18 bin quality: test passed, full script installed and running on niya

- Test on `EB106-03-02.a1.bset1` (4 bins) passed: CheckM2 5 min, GTDB-Tk 4 min, both exit 0; completeness 75 to
  100 %, all four classified to species (Rhodoferax_A, Rhodanobacter x2, Rhodanobacter_A).
- `edr_changes/scripts/run_bin_quality_mg.py` (Python 3.6, manifest-driven; in the area's `scripts/` on niya and
  dipa): per bin set one CheckM2 run and one GTDB-Tk 2.7.2 run into `<bin set>/checkm2/` and
  `<bin set>/gtdbtk-2.7.2/` (written to a `.tmp` folder, renamed when done), then `<bin set>.quality.tsv` (one row
  per bin). MAGs are not run again: the bin with the same contig names and lengths is found and its values are
  written as `<mag>_checkm2_summary.tsv` (isolate format plus a Bin line) and `<mag>_gtdbtk-2.7.2_summary.tsv`.
  Byte comparison of the contig files did not match (KBase files differ in layout), hence names and lengths.
- Added as a step of `run_all_mg.pl`; started by hand on niya at 15:06 (the hourly cron entry skips while it
  runs). Dry run: 40 bin sets left, 1,437 bins. The step's output reaches `run_all_mg.log` only when it ends.
- Mapping at 15:04: 13 jobs running on the cluster.

## 2026-12-18 Isolate session log reconstructed in /scratch/jmc/isolate

- The user asked for the log of the session that updated the isolate spreadsheet (Claude Code session
  `0401d22d-22b8-4114-a165-0a485ebebfe0`, started in `/scratch/jmc/isolate`, 2026-10-16 to 2026-11-06). Its
  transcript no longer exists; only the 53 prompts in `~/.claude/history.jsonl`, the memory notes and the files survive.
- Wrote `/scratch/jmc/isolate/AGENT_LOG.md` from those sources (prompts verbatim in an appendix; each statement
  marked record / diff / inferred) and added a `keep-agent-log` memory note to that directory's Claude memory.
  Future isolate work is to be run from, and logged in, that directory.
- Open item recorded there: FW106-PBR-LB-1-22 genome may belong to FW106-PBR-LB-1-33; the comparison must be redone.

## 2026-12-18 check of the SI geochemistry spreadsheet against CORAL (first pass)

The user asked for `../isolate/merged_all_geochemical_2.20261026_7e9d941f.tsv` (559 samples x 245 columns, SI for a
paper) to be checked against CORAL: inconsistencies, data the sheet lacks, data the sheet has that CORAL lacks.
Work is in `/scratch/jmc/isolate/geochem_check/` (outside this repo), from the local export of sync-20261217-144454:
- `01_extract_coral.py`: maps each row to CORAL Samples (location + date, narrowed by well/zone/core segment; name
  for sediment; 558 of 559 rows map) and extracts every value for them from the 64 current sample-keyed bricks.
- `03_compare.py`: per source file and column, takes the CORAL series naming the same analyte and kind of quantity,
  picks the one the column reproduces (one constant factor for the unit; 1.1 % or the sheet's rounding as
  tolerance), and classifies every cell. Outputs `column_summary.tsv`, `cells.tsv`, `coral_only_series.tsv`.
  `02_match_columns.py` was a value-only first attempt, superseded.
Totals: 19,283 cells agree, 585 differ, 2,801 are in columns that do not follow the CORAL series, 5,108 are in the
sheet only, 1,858 in CORAL only. Not yet compared: depths/elevations/coordinates, filter and zone columns, weather.
Leads reported to the user: EU05 / FW-106 anions swapped on 2019-09-03; FW-109-35 2012-07-25 row differs in ~20
columns; repeated floor values in 100 Well Survey metals; 27 Well Survey C/N, SSO pilot metals and core-pilot
sediment metals do not reproduce CORAL; CPT and core-pilot columns with no CORAL counterpart.

## 2026-12-18 SI spreadsheet discrepancies traced to source; Drive coverage gap found

Traced the discrepancies between the SI geochemistry sheet and CORAL to the lab files (Drive mirror) and to this log:
- 27WS C/N (Brick0000075 chakraborty_c_n_27ws, loaded 2021): CORAL's raw export has the last four variables in
  reverse for all 201 samples of `Chakraborty - C and N/EU05+FW106+GW835_TC+DOC+DIC+TN+DON.csv` (DOC holds DON, DIC
  holds TN, TN holds DIC, DON holds DOC). The sheet equals the lab file. CORAL error, predates this work; the other
  198 rows (Area 2/3 files) not checked yet.
- 27WS anions 2019-09-03 (Brick0000074): the lab files themselves give EU05-D18 the FW-106-like values and
  FW106-D18 the EU05-like ones; CORAL follows the lab files, the sheet has them exchanged (corrected).
- 100WS FW-109 2012-07-25: the sheet's FW-109-35 row carries sample id FW109-2-7-25-12 but the values CORAL and the
  original `enigma_field_data_hazen_180417.tsv` give to FW109-1-7-25-12 (FW-109-40).
- 100WS metals floor values: the original file has `detect_<El>` and `qual_<El>` rows; the sheet shows the
  detection limit where the qualifier is "<", CORAL the raw value. Not a cleanup decision of ours.
- SSO pilot metals: sheet = `Sample - Blank (ppb)` / 1000 of the earlier Adams workbook (228 of 229 differing values
  found there); CORAL was built 2026-10-09 from the `-Final.xlsm` workbook (logged choice).
- SSO pump test anions/TN: sheet = mean of the three replicates of the first sample (ICTOC1); CORAL also holds
  ICTOC2. No conflict.
- v2/v3 bricks involved (hazen_field_100ws_v2, adams metals v2/v3) are the 2026-11-13 ChEBI term corrections:
  values unchanged, so none of these differences comes from a cleanup here.
Not traced yet: 100WS DNA 1.0 vs 0; core pilot sediment metals.
Sources of the sheet-only data: CPT `CPT_full_data.xlsx` [SedimentMetadata] / `CPT.Env.csv`; core pilot
`.../Analysis_ArkinLab/EB106|EB271-data-16S_2018-05-18.csv`; 27WS `27Well_2019_Field_Log.xlsx`; spring 2019 not found.
Drive coverage: the mirror holds only `3. Data_ENIGMA`; listed the other six team-drive folders (3,599 files) and
"Shared with me" (144,548 files) by name and size. Value-based audit of the mirror running (`/scratch/jmc/drive_audit`,
uv venv with xlrd as the user asked).

## 2026-12-18 SI sheet: origins and remaining contradictions traced (no CORAL change)

- Origin of chakraborty_c_n_27ws (Brick0000075, reversed DOC/DIC/TN/DON): not from the user's Java apps
  (`~/src/java/classes/gov/lbl/enigma/app`: only DumpCNM/DumpCNM2, the core pilot C/N/moisture exporters, write
  elemental-carbon variables; nothing names this brick), no import JSON under `data_import/data` on the CORAL host
  (the same is true of chakraborty_anions_27ws) and no hub notebook mentions it. Inference: uploaded through the
  CORAL web interface in April 2021 (process dated 2021-04-20; brick personnel Xiaoqin Sherry Wu and Sara
  Gushgari-Doyle). Nothing to correct in the Java code.
- 100WS detection limits: CORAL keeps them, but as 67 free-text `comment; description = ... detect_X / qual_X`
  variables of hazen_field_100ws_v2, not as detection-limit variables or a below-detection flag.
- 100WS DNA "1.0 vs 0": original has Raw Quantification "<0.010" and Concentration 0; the sheet shows 1.0 (the
  limit in the concentration's units) in 25 rows. The sheet labels the column ng/uL, the original ng/L.
- FW-109 2012-07-25: Ca and U of FW109-2-7-25-12 (69.6, 9.40) match FW-109-35 in November (74.7, 9.45) and those
  of FW109-1-7-25-12 (212, 2.81) match FW-109-40 (217, 4.37), so CORAL and the original are consistent and the
  sheet's FW-109-35 row carries the FW-109-40 sample's values. Aside: FW109-2 July conductivity 16.07 uS/cm in the
  original looks wrong beside 1,531 in November.
- Core pilot sediment metals: CORAL's Adams data are a sequential extraction (Acid / Reducing / Oxidizing, mean
  and SD, 27 samples); the sheet's mg/kg values are neither a fraction nor their sum (2 of 324 within 2 %), and
  cover all 56 samples. A different dataset (source: the Arkin-lab 16S csv); belongs with the data CORAL lacks.
The user will discuss the anion swap and the SSO workbook versions with Jen; no CORAL corrections until discussed.

## 2026-12-18 value-based Drive audit (mirrored data folder): method fixed, first candidates

First audit run discarded: with 6-significant-figure keys against 5.1 M CORAL values almost everything matched by
chance (the CPT sediment table scored 92 % although none of its metal values is in CORAL). Second run
(`/scratch/jmc/drive_audit/drive_audit2.tsv`, `candidates.tsv`): numbers compared at 9 significant figures and only
when written with >= 5 significant digits (18.4 M CORAL values from 2,244 tables <= 60 MB); lower-precision numbers
counted separately as untestable. Checks: loaded lab files score 1.00 (27WS Adams ppb sheets, C/N, spring 2019
Adams uM sheets); their other-unit sheets score 0 (same data in other units). 76 files have >= 30 precise numbers
absent from CORAL plus >= 5 known sample/location names. Triage so far: CPT `SedimentMetadata`; Arkin-lab
`EB106/EB271-data-16S_*.csv`; `27Well_2019_Field_Log.xlsx` [Master] (2,593 absent; inventory had it as loaded);
Stahl isotopes v3 (2,180); `ENIGMA samples used for Isolation.xlsx` (1,733; inventory called it a CORAL export);
`ENIGMA_MasterSampleList_5.21.14_jmc.xlsx` (1,478); `Field Samples_Pilot_Spring_27Well_CPTcor.xlsx` (1,995);
`Anions_Area 3_all wells.csv` (136 of 477); Alm-lab historical FRC lab/field dumps (about 20,000; deliberately left
out as historical). To check: FW305 core workbook and well-construction tables marked loaded but mostly absent
(units?). 61 more files hold only low-precision numbers with known names. Copy of the unmirrored team-drive
folders and "Shared with me" tabular files to dipa is running (user permission given 2026-12-18).

## 2026-12-21 traced EB271 manganese (Adams sequential extraction) for Adam's question

Question: Mn for EB271 03-01 and 03-03 in CORAL does not match the 2017-05-30 Adams workbook. Finding: it matches
exactly. Chain (copies in `/scratch/jmc/adam_mn/`):
- Workbook `ipa:~/data/enigma/clearinghouse/sample_data/input_data/2017-05-30_EB271_Extraction_Metal_Data_All.xlsx`
  (md5 36f42085..., last modified 2017-05-30 16:57 by mthorgersen; sheets Acid / Reducing / Oxidizing Extraction,
  each "Average Metals (mg/Kg)" then "Standard Deviation (mg/Kg)", column `55  Mn  [ He ]`), exported 2018-06-15 as
  `..._All_1.csv`, `_2.csv`, `_3.csv` (= the three sheets in that order).
- `gov.lbl.enigma.app.DumpFieldDataJSON6` (user's Java, `~/src/java/classes`) reads the three CSVs in argument
  order as State = Acid, Reducing, Oxidizing and the two "Segment" blocks of each as Average, Standard Deviation;
  wrote `generic_adams_corepilot_271.json` (2019-11-04, md5 37c48ecb...) -> Brick0000072 (data_store file md5
  ca7d92ee..., dated 2021-04-15).
- 2026-11-13 ChEBI term fix: `coral_import/chebi_term_fix_20261112/json/adams_metals_corepilot_271_v2.json`
  (md5 8553c2cf...; all 1,890 values identical to the 2019 JSON) -> Brick0002191 (data_store md5 f7b66fb6...).
- Lakehouse: `Brick0002191.tsv` first written by sync-20261113-102740 (1,890 rows, 155,555 bytes, sha256
  bd3ef8c5...; converter `~/src/CORAL/convert/spark-minio/convert_bricks.py` sha256 159057a1...; pipeline status
  passed 2026-11-13 19:20 UTC), reused unchanged since.
Mn 03-01 / 03-03 mean (SD): Acid 2008.8 (1110.6) / 1045.9 (118.2); Reducing 679.6 (311.1) / 340.4 (80.2);
Oxidizing 55.9 (22.5) / 31.2 (5.3): workbook = CSV = CORAL to the CSV's one decimal. Note for Adam: in the
workbook's `Figure Mn` sheets the labels 03-01 and 03-03 are stored as dates (2017-03-01, 2017-03-03).
Side finding: the same input_data folder has `EB271-anions-cations-acids.tsv/.xlsx`, a likely lab source for the
core pilot anions and cations that the SI sheet has and CORAL lacks.

## 2026-12-21 SI geochemistry sheet: column coverage finished (no CORAL change)

- Sheet-only data, sources now found (value search over the "Shared with me" copy on dipa, `source_hits3.tsv`):
  spring 2019 chloride (45/45), sulfate (44/44), fluoride, nitrate, phosphate, Fe(II), total Fe ->
  `Integrated Sampling - Spring 2019/Fields Lab/Spring2019_FieldSampling_DataCompilation.xlsx` [Measurement], a
  cross-lab compilation; core pilot total metals -> `Campaigns_ENIGMA/2017 Field Sampling/Core Data/Metals_Adams/
  Arkin Prep (Kara)/2018-05-15_EB271|EB106_Total_Metals_mg_kg.txt` (EB271: 26 columns, 43 % of the file's numbers);
  CPT also in `Field Samples_Pilot_Spring_27Well_CPT.xlsx` [CPT_Condensed].
- Still without a source: spring 2019 pH, conductivity, redox, temperature (33 rows each) and organic acids
  (acetate, formate, oxalate, succinate); Y-12 tower rainfall; CPT Ge and Hf.
- Weather columns (207 rows, 2019-07-29 to 2019-12-04): CORAL's HOBO bricks stop at 2019-07-23 and resume in 2022,
  so none of it is in CORAL (the inventory's "weather sheet in hazen_hobo_WS1/WS2" was wrong for this period).
- Coordinates agree for all 559 rows. Depths: 12 CPT rows differ and the sheet has the corrected values (CPT15/59
  uncrossed, CPT56C about 5.05 m, CPT47 about 9.0-9.4 m); 8 100WS rows differ (GW-056 and GW-057 look exchanged).
- `05_fillable.py`: blank cells CORAL could fill in the sheet's units (`fillable.tsv`, `fill_values.tsv`; the
  automatic list still holds wrong matches: phosphate for P, CPT DOC for DIC/TC, pump TOC for dissolved carbon,
  bug-trap Te, the reversed 27WS C/N brick). Hand-checked total about 4,700 cells; isotope-named columns limit what
  can be filled for the 100 Well Survey.
- Also reported to the user: SSO pilot workbook versions (17 of 52 shared elements differ; 18 isotope columns only
  in the early workbook); pump test = mean of ICTOC1 replicates with non-detects as zero, replicate 1 runs high;
  100WS Mg detection limits look wrong (16.17/32.35/80.87 mg/L after July 2012; Mg limits appear in Na's column).

## 2026-12-21 isolate mapping paused at the user's request

NFS was very slow and stout heavily loaded (load 40-75, from another user's array job and I/O-blocked processes;
none of the mapping jobs were on stout). The user asked for no jobs of mine on stout, then for the mapping to be
paused. Added a held placeholder job (`keep_off_stout`, 802448, `-l hostname=stout.jmcnet`) so the driver keeps
avoiding stout; then stopped the driver (pids 2211048, 2211050) and deleted its 24 running cluster jobs. Finished
results are kept; a restart with `launch_mapping.sh` continues with what is missing. Not to be restarted without
the user's say-so. Saved memory `no-jobs-on-stout`.

## 2026-12-21 27 Well Survey corrections package built (not loaded)

The user asked to correct the CORAL errors found through the SI sheet. Built `coral_import/27ws_corrections_20261221/`
with `tools/build_27ws_corrections_coral_import.py` (run with `/usr/bin` first on PATH: `/lab/bin/java` is too old for
the validator) from the hub's stored bricks (copied read-only to `/scratch/jmc/coral_stored_27ws`):
- `chakraborty_c_n_27ws_v2` replaces Brick0000075: all 399 samples had DOC/DIC/TN/DON in reverse (confirmed for
  the Area 2 and Area 3 rows too, not only the 201 of the first check). Values moved to their own variables; 1,466
  corrected values equal the four lab files, 60 have no lab value in the files read (the GW-836 samples), 0 disagree.
- `chakraborty_anions_27ws_v2` replaces Brick0000074: anions of EU05-D18 and FW106-D18 exchanged, with a comment.
- one Update Data process file; both bricks pass CheckGeneric. Awaiting the user's review and approval to load.
Not in this package: CPT sample depths (waiting on top-vs-middle choice and Putt on CPT56C); 100WS detection limits
(a re-modelling, not a wrong value).

## 2026-12-21 27 Well Survey corrections loaded into CORAL

User approved. Staged and ran `coral_import/27ws_corrections_20261221` with `run_import.py` (recorded in
`upload_new_data_claude.ipynb`): Brick0002489 `chakraborty_c_n_27ws_v2`, Brick0002490 `chakraborty_anions_27ws_v2`.
The Update Data step stopped ("Can not find pk_id for Brick: chakraborty_c_n_27ws.hndarray"): both old bricks are
registered in SYS_ObjectTypeID under earlier names (`chakraborty-cn-27ws.hndarray`,
`chakraborty-anions-27ws.hndarray`). Probed: no process created. Loaded a second process file naming the inputs by
the registered keys: Process0225000 and Process0225001. Verified from the hub's data_store (values moved, none
altered; only EU05-D18 and FW106-D18 differ in the anions brick). Builder now carries the registered keys.
Lakehouse table sync not run yet.
Lesson: a brick's registered key can differ from its current name; check `SYS_ObjectTypeID.upk_id` for old bricks
before writing an Update Data process.

## 2026-12-21 Jen's sources for the SI sheet; two of my claims corrected

- The user relayed Jen's pointers. "2019 Spring Master Spreadsheet": the copy with field readings is
  `2019_Spring_Integrated Sampling/Hazen Lab/Field Sheets/2019 Spring Master Spreadsheet-Metadata.xlsx` (on the team
  drive; DO, ORP, Cond (mS/cm), Temp, pH for all 33 rows). The plain file and the chain-of-custody copy have none.
- Correction: those spring 2019 field readings ARE in CORAL, as Brick0002089 `hazen_field_spring2019_integrated_sampling`
  (33 rows keyed by Location and date, not by Sample). My comparison only read sample-keyed bricks, so I reported
  them as missing from CORAL. Re-compared by well and date: pH, redox, temperature, DO agree 33/33. Conductivity is
  1000x too large in the SI sheet for all 33 rows (0.2037 under "S/cm" where the source has 0.2037 mS/cm and CORAL
  203.7 uS/cm). Only 11 current bricks are keyed by Location alone; this is the only one relevant to the sheet.
- Core pilot metals, per Jen: `Element (mg/kg)` in the canonical sheet is `total_ext`, a separate total digest, not
  the sum of the sequential fractions (matches my finding: sum equal in 2 of 324). She also has three alternative
  exports (total; acid+reducing "bioavailable" only; bioavailable with total as fallback).
- Still without a source: spring 2019 organic acids (acetate, formate, oxalate, succinate), Y-12 rainfall.
- User decision: CPT depths use the subcore top consistently; held until Putt answers on CPT56C.

## 2026-12-21 field-reading bricks re-keyed to samples (built, not loaded); sync started; Y-12 checked

- User: bricks are keyed by well and date only when no samples were taken; fix Brick0002089 and others like it.
  Of the 11 current Location-keyed bricks, two refer to sampling visits: Brick0002089 (spring 2019 field readings,
  33 visits) and Brick0002090 (2023 initial well characterization, 28 port visits x pump start/end). Built
  `coral_import/field_readings_by_sample_20261221` with `tools/build_field_readings_by_sample_coral_import.py`:
  `hazen_field_spring2019_integrated_sampling_v2` [560 samples; 14 to 25 per visit, time kept] and
  `hazen_field_sso_initial_well_characterization_2023_v3` [56 samples x 2]; readings repeated per sample, values
  unchanged, location/port/depth/date variables dropped (on the Sample record); both pass CheckGeneric; one Update
  Data process file. The other nine (well construction, CPT probe data, manual water levels, borescope, pump log)
  left as they are. Memory `coral-brick-modeling-rules` updated.
- Lakehouse sync sync-20261221-163827: prep found 3 new bricks (2488 isolate availability from another session's
  isolate update, 2489, 2490), 8 changed tables, 3 obsolete to drop (0000074, 0000075, 0002152); load running.
- Y-12: `enigmay12.weather.ddt_weather_hourly_temperature_rain` covers 2021-01-01 to 2026-03-31 (West Tower, PSS
  Tower), so the SI sheet's July-December 2019 rainfall has no counterpart there.
- Note on spring 2019 conductivity: the source header says mS/cm with values 24 to 672; the brick (October) treats
  them as uS/cm as the only plausible reading; the SI sheet converts by the header, giving 0.02 to 0.67 S/cm.

## 2026-12-21 Lakehouse sync sync-20261221-163827 passed

First attempt stopped at the load stage before any write: the SSH SOCKS tunnel on port 1337 was down (1338 was up).
Restarted it with key authentication (`ssh -f -N -o BatchMode=yes -D 1337 ac.<user>@login1.berkeley.kbase.us`) and
resumed. Result: passed 2026-12-22 00:58 UTC; tables ddt_brick0002488 (isolate availability 261218, from the other
session's isolate update), ddt_brick0002489 (C/N v2), ddt_brick0002490 (anions v2) loaded; ddt_brick0000074,
0000075, 0002152 dropped; five system tables reloaded; foreign keys 55 passed, 0 failed; schema references
republished. Organic-acid search moved to dipa (uv venv in /tmp/jmc_gc), still running; the first search over the
spring folders found only chance matches.

## 2026-12-21 Drive audit widened: every sheet, more formats, no size cap; large files being downloaded

User: check all sheets of each workbook; download the files over the cap with rclone; install readers with uv.
- Why the weather was missed: my comparison excluded the weather columns up front, the source search only looked
  for cells the comparison had flagged, and I read one sheet (`Master`) of `27Well_2019_Field_Log.xlsx`. Its
  `Weather Data` sheet (daily summaries 2019-05-01 to 2019-12-30, "RAIN DAILY TOTAL (in)") is the source of the SI
  sheet's weather and rainfall (70 of 70 dates); the "Y-12 Data Tower" label is the Hazen lab's. Rain differs from
  CORAL's WS2 station on shared days (0.82 vs 0.76 in, 1.17 vs 0.62), so it is a different gauge, not our station.
- Caps were 60 MB (audit, first rclone copy) and 40 MB (source search). 31 mirrored files were over it (gas-sensor
  CSVs, sequencing label files, metagenome coverage tables); 9 "unreadable" files are text saved as `.xls`. In
  "Shared with me", 103 tabular files over 60 MB (48.9 GB) were never copied.
- Started on dipa (`/tmp/jmc_dipa_copy2.sh`): rclone copy of those large tabular files into `shared_with_me_tabular`,
  and of other table-capable formats (docx, doc, rtf, tab, tabular, dat, ods, xlsb, sql, *.gz of text, parquet,
  sas7bdat, sqlite, json, rdata, zip, tar.gz, 7z, html; up to 2 GB each) into `shared_with_me_other_formats` and
  `enigma_team_drive_other_formats`. Not copied: h5 (2.7 TB), npy, MySQL table files, .db, .pkl.
- `drive_audit/03_audit_all_formats.py` (dipa venv `/tmp/jmc_gc/v` with openpyxl, xlrd, pyxlsb, odfpy, python-docx,
  pyreadr, pyarrow, pandas, py7zr): every sheet, docx tables, archive members, streamed text with no size cap,
  text-as-xls fallback. Test on the field log: all four sheets listed, `Weather Data` 1,454 precise numbers, 4 % in
  CORAL. Full run queued behind the downloads (`/tmp/jmc_gc/audit3.tsv`).
- Also running on dipa: source search for every SI-sheet column (598 source x column pairs) and the organic-acid search.
- Memory: `check-every-sheet`.

## 2026-12-21 field-reading bricks: review changes

User reviewed the two re-keyed bricks: time must be a timestamp; keep the filter fractions. Rebuilt
`coral_import/field_readings_by_sample_20261221`: the spring brick's `time` dimension variable and the IWC brick's
`time` data variable are now `datetime` (ME:0000180), ISO 8601 with the US Eastern offset, built from the Sample's
date and the recorded clock time (e.g. 2019-03-18T10:04:00.000-04:00); descriptions corrected ("for each sample";
"pump rate" removed from the IWC description, which has no such variable). Both pass CheckGeneric. Not loaded.

## 2026-12-21 field-reading bricks loaded into CORAL

User approved after review. Checked `SYS_ObjectTypeID.upk_id` of the old bricks first (they match their current
names). Staged and ran `coral_import/field_readings_by_sample_20261221` with `run_import.py` (recorded):
Brick0002491 (spring 2019, 560 samples), Brick0002492 (2023 IWC, 56 samples x 2), Process0225002, Process0225003.
Sync preparation started.

## 2026-12-21 Lakehouse sync sync-20261221-173732 passed

Loaded ddt_brick0002491 (spring 2019 field readings by sample; columns sdt_sample_name, environmental_sample_datetime,
five readings) and ddt_brick0002492 (2023 IWC field readings by sample); dropped ddt_brick0002089 and
ddt_brick0002090; five system tables reloaded; foreign keys 53 passed, 0 failed; schema references republished.

## 2026-12-22 overnight results on dipa (copied to /scratch/jmc/drive_audit/dipa_results)

- Downloads finished 2026-12-21 19:20: large tabular files (shared tabular copy now 56 GB), other formats from
  "Shared with me" (51 GB; 21 Word files refused: "forbidden to download") and from the six other team-drive
  folders (7.3 GB).
- All-formats audit (`audit3.tsv`): 16,154 files, 32,971 sheets / tables / archive members read; 378 unread (320
  `.doc`/`.rtf`, 35 bad zips, a few R-data and XML errors). 942 sheets in 674 files have >= 30 precise numbers
  absent from CORAL and >= 5 known sample or location names; many are duplicates across the copies. Not triaged.
- Source of every SI-sheet column (`all_columns_hits.tsv`): an earlier copy of Jen's own table,
  `merged_all_geochemical.xlsx` (Google Sheet, modified 2026-05-04), sits at the top of "Shared with me" and
  matches almost every column. Excluding it: clear sources for cpt (CPT sediment table, 79 % of that sheet's
  numbers), sso_sediment (Adams workbook, 94 %), EB271/EB106 (Arkin 16S csv, 39-44 %); for the water sources the
  ranking is dominated by chance matches in very large sheets, because the lab files are in other units (ppb, uM).
  A unit-aware pass is needed for those.
- Organic acids: 736 hits, all chance (the 17 in small sheets are growth-curve plates and a format-test file).
  No source on Drive in any copy.

## 2026-12-22 spring 2019 organic acids: source found (pointed out by the user)

The user sent the Drive link of `Spring2019_FieldSampling_DataCompilation.xlsx` (owner Katherine Davis; our copies:
`Integrated Sampling - Spring 2019/Fields Lab/` in "Shared with me"). I had identified this workbook as the source
of the spring anions and iron and said it held no organic acids. Wrong: its `Measurement` sheet has lactate,
acetate, propionate, formate, butyrate, pyruvate, succinate, oxalate and citrate in uM under the HAZEN block.
All 20 organic-acid numbers match the SI sheet after conversion: acetate x 0.05904 (acetate ion), formate x 0.04603
(formic acid), oxalate x 0.09003 (oxalic acid), succinate x 0.11809 (succinic acid). My searches missed it because
the first compared mg/L only and the second used anion + 1.008 for the acid, which is wrong for the two diacids
and off in the fifth digit for formate. So the organic acids are not in CORAL but do have a source on Drive.

## 2026-12-22 rule recorded: read headers first

User: reading the headers of every sheet is more informative than number comparisons; do that with future data.
Saved memory `read-headers-first` and added the rule to step 1 of the workflow in
`skills/coral-data-modeling/SKILL.md`. Header inventory of all Drive copies running on dipa
(`drive_audit/04_headers.py`).

## 2026-12-22 header-based review of the Drive saved; priority list

`drive_audit/04_headers.py` recorded headers for 63,645 sheets in 28,927 files on dipa; `05_classify_headers.py`
collapsed copies (44,671), set aside non-ENIGMA folders and grouped the 1,754 measurement-like in-scope sheets into
1,059 tables; five parallel readers classified each from its header against the brick catalogue (22 high, 56
medium). Checked the high items in the files: confirmed the Adams total-soil workbook (equals the SI table for 336
of 392 values), Stahl N2O absent from the brick, the pilot depth-to-water sheet; rejected two reader findings
(Adams 100WS nitrate/nitrite loaded; SSO metadata conductivity etc. empty in the source). Saved as section 10 of
GOOGLE_DRIVE_DATA_INVENTORY.md with `data_catalog/drive_header_review_20261222_high_medium.tsv` (the full table,
which includes paths of personal documents, stays outside the repository). User: start with items 1-2; review the
remaining files later (memory `drive-review-remaining`).

## 2026-12-22 core pilot items 1-2: sources read in full (no package yet)

- Item 1, `2018_ENIGMA_Total_Soil_Final_Charts.xlsm` (Adams lab; last saved 2018-05-15): sheets `EB106 Avg/SD
  (mg per Kg)` 42 segments, `EB271 Avg/SD` 14 segments, 54 isotope columns (mass, element, gas mode), header rows
  for Quantitative (Yes/Maybe), Dilution (5x/50x), detection limit (ppb) or R2; Rep_Number 3 (one EB271 segment 2);
  blank = not detected / below blank; `Core-to-Log Adj.` sheets give recovery-adjusted depths; ~60 per-element
  chart sheets. Equals the SI table's mg/kg for 336 of 392 checked values (uranium differs).
- Item 2, `Borehole 106_32717/EB106-upload.xlsx` (J.-W. Moon, 2017-05-25) and `Borehole 271_32017/EB271-HPLC-updated
  170718.xlsx` (2017-07-18): "Chemical properties of soil moisture": pore water centrifuged from each core segment
  (Amicon 100K filter), extraction volume (uL), anions mg/L and organic acids uM (Dionex ICS-5000+, AS11-HC),
  cations mg/L (CS12-A), sulfide (HACH 8131), depth, cell count (already loaded as AODC). EB106: 42 segments plus
  two groundwater rows; blanks and "BD". EB271: 14 segments plus one groundwater row; non-detects as "<limit".
  Equal to the SI table's columns (acetate and formate after uM to mg/L); the SI table has 0 where the lab has "<x".

## 2026-12-22 core pilot total metals and pore-water chemistry: package built (not loaded)

User decisions: item 2 is Hazen Lab (Ji-Won Moon is in the personnel ontology, ENIGMA:0000097); find the samples
behind the groundwater rows; non-detects as null + flag (+ limit where given); item 1 as samples x isotopes with
mean and SD variables; keep the "Maybe" isotopes with a note; leave out the adjusted depths.
Built `coral_import/corepilot_metals_porewater_20261222` with `tools/build_corepilot_metals_porewater_coral_import.py`:
- `adams_total_metals_corepilot_106` [42 x 54] and `_271` [14 x 54]: concentration (statistic = average), standard
  deviation, below-detection flag, mg/kg; isotope mass, helium mode and instrument detection limit (ug/L) on the
  molecule dimension; replicate count on the sample dimension; dilution and semi-quantitative isotopes in comments.
- `hazen_porewater_chemistry_corepilot_106` [44] and `_271` [15]: one concentration variable per analyte (anions,
  cations, sulfide mg/L; organic acids uM), detection-limit and below variables where the sheet has "<limit" or BD;
  recovered pore-water volume (uL) on the sample dimension. Groundwater rows attached, by well and campaign date,
  to FW106-04-05-17, FW115-24-04-05-17 and GW271-03-29-17 (the "Nitrate/metals" aliquots); stated as inference in
  the brick. CORAL holds no anions for those samples to cross-check.
- one Assay Geochemistry process file (four rows). All four pass CheckGeneric.

## 2026-12-22 core pilot package restructured after review

User: use samples x chemicals as in most bricks; consider splitting by anions vs organic acids instead of by core, or
converting units; check the groundwater dates. Rebuilt `coral_import/corepilot_metals_porewater_20261222` as three
bricks over both cores: `adams_total_metals_corepilot` [56 x 54] (isotope list, gas modes and detection limits are
identical in the two cores' sheets), `hazen_porewater_ions_corepilot` [59 x 14, mg/L] and
`hazen_porewater_organic_acids_corepilot` [59 x 4, uM], each with concentration, detection limit and below flag;
units kept as reported (no conversion). Groundwater dates: CORAL has the cores on 2017-03-20 (EB-271) and
2017-03-27 (EB-106) and the Core Pilot water sampling nine days after each (GW-271 2017-03-29; FW-106 and
FW-115-24 2017-04-05); one more GW-271 sample exists from 2017-03-20. The sheets give no date for their groundwater
rows, and CORAL has no chemistry for these samples to cross-check, so the attachment stays an inference.

## 2026-12-22 core pilot total metals and pore-water chemistry loaded into CORAL

User approved after review (lactate kept as a record; GW-271 row on the 2017-03-29 sample; one metals brick).
Staged and ran `coral_import/corepilot_metals_porewater_20261222` with `run_import.py` (recorded): Brick0002493
`adams_total_metals_corepilot`, Brick0002494 `hazen_porewater_ions_corepilot`, Brick0002495
`hazen_porewater_organic_acids_corepilot`; Assay Geochemistry Process0225004-0225006 (56, 59, 59 input samples).
Lakehouse sync started. Inventory priority items A1 and A2 done.

## 2026-12-22 sync after the core pilot load; 27 Well Survey field log read and package built (not loaded)

- `sync-20261222-144533` passed: added `ddt_brick0002493`-`0002495`, nothing dropped, foreign keys 58 passed / 0
  failed; schema references committed (b01046d).
- Inventory items A4 and A5. Read every sheet of `27Well_2019_Field_Log.xlsx` (`Weather Data`, `Bug Traps`,
  `Master`, `Sort List`). Master is 2,240 rows (32 wells x 70 days) x 162 columns, all rows existing CORAL Samples.
  Its eight sonde columns equal `hazen_troll_27ws` (Brick0000082) exactly (13,787 of 13,787). Not in CORAL:
  DO percent saturation (1,890), depth to water (2,237), time measured, instrument, AODC (211 counts + 21 TNTC),
  filter volumes. The 2021 copies of the sheet hold the same AODC and depth values rounded.
- Weather. CORAL already has the raw 10-minute record of the Area 2 station (WS1) to 2019-06-22 and from
  2022-05-09, and WS2 to 2019-07-23. The sheet's daily statistics reproduce exactly from the raw LI-COR export
  (`/scratch/jmc/field_automated_measurements/licor/area2_2019...csv`) for solar radiation, RH, soil water content
  and pressure on all 241 complete days when a day is taken as the UTC day. The export has no wind speed, gust
  speed or air temperature for logger 20576271 from 2019-04-23 to 2021-12-31, so the sheet's daily statistics are
  the only record of those after 2019-06-22. The sheet's rain column is not the station gauge (18.12 in against
  3.60 in over the survey); the Master sheet labels it Y-12 Data Tower.
- Found while reading, not acted on: (1) the WS1 raw export 2019-06-22 to 2022-05-05 (about 225,000 readings of
  solar radiation, RH, dew point, soil water content, pressure, rain) is in neither CORAL nor
  `enigma.continuous_monitoring` (its `hazen_hobo_ws1` table starts 2022-05-09); cause in the feed not determined.
  (2) In `hazen_hobo_WS1_20180730_20190622_v2` and `hazen_hobo_WS2_20180730_20190622_v2` the wind and gust speeds
  from 2019-04-23 on step by 0.5, the sensor's m/s resolution, where earlier readings step by 1.12 mph: those
  8,597 and 8,591 readings are m/s stored as mph (the source workbook's header says mph for the whole file).
  (3) Five wells of the survey (DP06, DP15D, FW021, FW112, FW215; 350 rows) were not sampled ("DID NOT SAMPLE.
  Data only from Level TROLL 400 monitoring") but have Sample records. (4) CORAL's sample depth differs from the
  sheet's TROLL deployment depth for nine wells.
- Built `coral_import/27ws_field_log_20261222` with `tools/build_27ws_field_log_coral_import.py`:
  `hazen_troll_27ws_v2` [2,240; 11 variables; replaces Brick0000082, registered as `hazen_troll_27ws.hndarray`],
  `hazen_aodc_27ws` [232], `hazen_hobo_WS1_daily_20190501_20191230` [244 days; max/min/mean wind, gust,
  temperature and Y-12 rain]; Update Data, Assay Cell Counts and Assay Environment process files. All pass
  CheckGeneric. Waiting for review.

## 2026-12-23 27 Well Survey package revised; the four outside findings investigated (nothing loaded)

User: separate the Y-12 rain from the WS1 brick and give it the enigmay12 location record; evaluate dilution /
concentration terms against COMO; include filter volume; investigate the four outside findings before loading.
- Y-12: `enigmay12.weather` is its own CORAL-style namespace (locations PSS Tower and West Tower, hourly
  temperature and rain 2021-01-01 to 2026-03-31, built in `/scratch/jmc/enigma-y12` from a workbook Y-12
  Meteorology released with restrictions on sharing). The field log's 2019 daily rain names only "Y-12 Data
  Tower"; no source file for it is on Drive and it cannot be matched to a tower (no overlap in time). Removed
  from the WS1 brick; to go to `enigmay12.weather` once the tower is known.
- COMO: no new term needed. `concentration` (ME:0000129) already lists `fold dilution` (UO:0000322) as a valid
  unit, and `fold concentration` (ME:0000413) is a unit under concentration unit. Dilution is now
  `concentration [fold dilution]` on the AODC sample dimension.
- Filter volume (5 or 10 L, 210 samples) added to the sonde brick's sample dimension.
- Finding 4 (sample depths): not an error. CORAL's sample depth is the mid-screen depth for all 32 wells; in 23
  the TROLL hung at mid-screen, in nine it did not.
- Finding 3 (unsampled wells): confirmed. The 350 rows of DP06, DP15D, FW021, FW112, FW215 have no sonde, filter,
  AODC or lab values; their only value (temperature) is a Level TROLL 400 reading already in the
  hazen_leveltroll400 bricks (347 of 347 found). The 350 Sample records are referenced only by Brick0000082, its
  Assay Environment process and 350 Sampling processes. v2 now leaves those rows out (1,890 samples).
- Finding 2 (wind units): confirmed against the station's own export. For WS2 after 2019-04-23 all 8,591
  readings pair by time with identical temperature and rain; the brick's wind 0.5 / 1.0 / 1.5 are the export's
  1 / 2 / 3 mph. The source workbook's last segment is m/s under an mph header (Brick0002481, Brick0002482).
- Finding 1 (missing Area 2 record): cause found. An export row has one column per logger for the same
  measurement; the builders keep the first candidate for a timestamp even when it is blank, so the blank column
  of the newer logger masks the older logger's value (`build_continuous_monitoring_coral.py` best-record step and
  `cm_build.py` `_accept`). Lost in CORAL and in `enigma.continuous_monitoring`: WS1 2019-06-22 to 2022-05-05
  (about 225,000 readings; with wind and temperature from 2022-01-01); WS3 2022-05-09 to 2023-07-25 everything
  except rainfall (Brick0002486 has only rain; 42,413 readings of nine other measurements); WS2 887 soil water
  content values 2019-04-23 to 04-29; WS1 solar radiation 2022-01-01 to 05-05.
- Rebuilt `coral_import/27ws_field_log_20261222`: `hazen_troll_27ws_v2` [1,890], `hazen_aodc_27ws` [232],
  `hazen_hobo_WS1_daily_20190501_20191230` [243 days, 9 variables]. All pass CheckGeneric.

## 2026-12-23 masking bug fixed in cm_build; weather backfill package built; a clock error found (nothing loaded)

User: fix the bug and backfill (yes); asked for the evidence on wind units, the origin of the sample records, and
whether the folder says which Y-12 tower; the 2019 Y-12 rain is not under the 2026 release's restrictions and
may go into CORAL.
- `continuous_monitoring/cm_build.py` `_accept`: within one source file a value now replaces a blank. Ran
  `cm_build.py --mode backfill --exports-only --no-state` on dipa from a copy in /tmp (output /tmp/jmc_cm_exports,
  copied to the scratchpad `cmfix/`); live feed code and tables untouched. Result: WS1 36,149 / 104,411 / 49,084 /
  58,535 / 12,024 sensor rows for 2019-2023 and WS3 with all sensors from 2022-05-09. The builder in
  `field_automated_measurements/tools` (best-record step) has the same flaw and is not yet patched.
- Built `coral_import/weather_backfill_20261223` with `tools/build_weather_backfill_coral_import.py`: four new WS1
  bricks (2019-06-22 to 2019-12-31, 2020, 2021, 2022-01-01 to 2022-05-05; 216,794 rows) and
  `hazen_hobo_WS3_20220509_20230725_v3` (42,413 rows, 11 variables) replacing Brick0002486. All pass CheckGeneric.
- Wind units, evidence: manufacturer resolution of the S-WSB-M003 is 0.5 m/s (1.1 mph); before 2019-04-23 the
  stored gusts step by 1.12 (mph); after it they step by 0.5 and pair one-to-one with the export's integer mph as
  0.5->1, 1.0->2, 1.5->3, 2.0->5, 2.5->6; stored means drop by a factor of about 2.7 across the change at both
  stations; the field log's daily sheet labels the same numbers m/s.
- Sample records: `samples_27ws.tsv` and `process_sampling_27ws.tsv` on the hub (2020-09-24, 2,240 rows), written
  by the user's `DumpFieldSamplesTSV3/4.java` (2020-09-23), one Sample per row of the field sheet.
- Y-12 tower: the survey folder's 18 documents, 10 slide decks and 9 workbooks say only "Y-12 Data Tower" (the
  two Master sheets). The Dixon thesis uses the rainfall without naming the station. Not determined.
- New finding: in `hazen_hobo_WS1_20180730_20190622_v2` (Brick0002482) the 8,678 readings after the logger change
  (2019-04-23) are the export's readings in the same order but stamped 199 minutes late (130 on the first day).
  The source workbook is about 60-70 minutes later than the export and the brick a further 60. The sun agrees
  with the export: the solar-radiation centroid is 178 minutes after true solar noon for that segment of the
  brick against 13-28 for its earlier segments and -25 for the export. WS2's brick agrees with its export.

## 2026-12-23 both packages revised after the user's decisions (nothing loaded)

User: keep the 350 Sample records of the unsampled wells (they are samples in the field sheet); Y-12 rain goes to
CORAL at PSS Tower; replace the two 2018-2019 station bricks; rebuild the Lakehouse feed rows and patch the older
builder.
- `coral_import/27ws_field_log_20261222`: `hazen_troll_27ws_v2` again holds all 2,240 rows (unsampled wells kept,
  described in a comment); new `y12_pss_tower_daily_rainfall_20190501_20191230` [244 days] with a new Location
  `PSS Tower` (same name, coordinates, region and feature as `enigmay12.weather.sdt_location`), loaded first with
  `toolx.update_core`. The sheet names only "Y-12 Data Tower"; the tower is the user's decision and the brick says so.
- `coral_import/weather_backfill_20261223`: added `hazen_hobo_WS1_20180730_20190622_v3` (wind and gust of the
  last 8,678 readings x 2.2369363; their datetimes moved to the export's, 130 to 200 minutes earlier; last reading
  now 2019-06-22 13:30 EDT) and `hazen_hobo_WS2_20180730_20190622_v3` (wind and gust of the last 8,677 readings
  converted). The first recovered WS1 brick now starts at 13:40 that day (27,471 rows). Gusts of 8 m/s and more
  step 8.1, 8.6, 9.1 (0.5 steps offset by 0.1), still m/s; the field log's daily maxima show the same values.
  WS3 v3 note corrected for the March 2023 clock-change readings. Seven bricks, all pass CheckGeneric.
- Older builder patched (value replaces a blank from the same file) in
  `/scratch/jmc/field_automated_measurements/tools/build_continuous_monitoring_coral.py` and
  `dipa:/data/edr/field_automated_measurements/tools/` (backups `.bak_20261223`). The feed's deployed
  `cm_build.py` on dipa is not yet updated and the Lakehouse rows not yet rebuilt.

## 2026-12-23 second reader bug (thousands comma); Location renamed; packages rebuilt for review (nothing loaded)

- User: the CORAL Location is to be called `Y-12 PSS Tower`. Field-log package rebuilt with that name.
- While printing the bricks for review, solar radiation in every export-derived brick topped out at exactly 999.
  The LI-COR exports write values of 1,000 and more with a thousands comma ("1,001"); `parse_float` in
  `build_continuous_monitoring_coral.py` returned None for them, so every solar reading of 1,000 W/m2 or more was
  blank in CORAL and in `enigma.continuous_monitoring` (export rows: WS1 1,729, WS2 536, WS3 467). Patched
  `parse_float` (local and dipa copies; the feed build uses the same function) and re-ran the export-only build
  on dipa into /tmp.
- User asked whether this affects the clock evaluation: no. The brick's solar values came from the lab workbook
  (247 values of 1,000 or more in that segment); with the export repaired its figure moves from -25 to -20 minutes
  against 178 for the brick's old stamps, and the 199-minute offset rests on pairing readings, not on the sun.
- `coral_import/weather_backfill_20261223` now has nine bricks: the four recovered WS1 bricks, WS3 2022-2023 v3,
  the two corrected 2018-2019 bricks, and two more replacements for lost solar readings:
  `hazen_hobo_WS2_20190622_20190723_v2` (168 restored, 1 battery value; replaces Brick0002353) and
  `hazen_hobo_WS3_20230725_20240522_v3` (94 restored; on 2024-03-10 four dropped readings restored and four
  shifted ones corrected, as in March 2023; replaces Brick0002487). The builder refuses any other changed value.

## 2026-12-23 review questions on the field-log bricks; the clock correction re-examined (nothing loaded)

- Clock of `hazen_hobo_WS1_20180730_20190622` after the logger change, re-examined at the user's request (could
  it be shading or season?). Mechanism found row by row: the logger read every 5 minutes for its first 86
  readings, then every 10; the lab workbook starts 70 minutes later than the export and spaces 14 of the 5-minute
  readings 10 minutes apart (+70 more), and the brick is the workbook + 60. Sunrise/sunset test (light above
  8 W/m2 on clear days): brick as stored, first light 219 minutes after sunrise and last light 180 minutes after
  sunset (latest 195); export clock +20 / -19, midpoint +2, the same in summer 2019, winter 2019-20 and 2020.
  Light three hours after sunset cannot come from shading. Correction kept; mechanism now in the brick's note.
- New, not corrected: the WS2 old-logger record (2018-10 to 2019-04-23) has first light 21-28 minutes before
  sunrise and last light 65-76 before sunset in every period (midpoint -46 to -49), against +32 / -31 for the
  same station's new logger: its clock looks about 48 minutes early. WS1's old logger is +30 / -4 (midpoint +14).
- Casing stick-up: one value per well for 28 wells; FW026, FW104, FW127, FW128 have 0 on some days. Kept as a
  variable; noted in the brick.
- Unsampled wells' rows hold: datetime, instrument, temperature (347), depth to water (347), stick-up.
- AODC "Total Dilution": 197 of 211 counts are a whole (or half) number of cells x 2,363 / value, so the count
  already includes it and falls as it rises; it acts as mL of sample filtered (the 15 "5 ml filtered" notes all
  have 5). Now stored as volume in mL with that reasoning in a brick comment, marked as inferred.
- Daily WS1 brick: minimum wind speed (zero every day) dropped; 8 variables.

## 2026-12-23 Background station (WS2) old-logger clock investigated; packages rebuilt (nothing loaded)

- User: investigate the WS2 old-logger clock before loading; add the stick-up note.
- Result: WS2's readings from 2018-10-05 to 2019-04-23 (second and third deployments of logger 20313585; 22,233
  readings) are stamped exactly 60 minutes early in Brick0002481. Three independent lines: (1) the raw HOBOware
  downloads in `FRC Well Metadata/Well monitoring and weather data/old_data/` (`Bkgd_Site_20181005_20181120.csv`
  at GMT-04:00, `Bkgd_Site_20181005_20181209.csv` and `Bkgd_Site_20190124_20190322.csv` at GMT-05:00), which
  agree with each other, give every reading matched on RH and pressure 60 minutes later than the brick, while the
  WS1 brick equals its raw downloads (0); (2) 2-hour pressure and temperature changes at WS2 lead WS1 by 60-80
  minutes in those periods against 0 to -10 in the first deployment and with the new loggers; (3) first light
  21-28 minutes before sunrise. The first deployment (to 2018-09-10) is right. The lab workbook lists the
  deployments' start times as the GMT-05:00 downloads print them under a GMT-04:00 header.
- `hazen_hobo_WS2_20180730_20190622_v3` now also moves those 22,233 readings 60 minutes later (checked against
  the raw downloads: 0 difference). `hazen_troll_27ws_v2` note lists the 15 wells whose stick-up differs from the
  surveyed one by 0.15 ft or more and says how to recover the reading below top of casing.

## 2026-12-23 clock sweep of the other weather, Aqua TROLL and Level TROLL bricks (read-only; nothing changed)

User asked whether other WS/sonde bricks could be checked the same way. Method: 2-hour pressure changes of each
current brick cross-correlated with the weather-station pressure record (corrected WS1/WS2 bricks, the repaired
exports, the WS3 API bricks); the sun test for stations. 292 bricks: 96 agree within 30 minutes, 24 flagged, 110
too weakly correlated to judge (nearly all Level TROLL 500 water pressure), 48 without a pressure column, 14 with
no station record to compare. Flagged groups re-measured at 5-minute resolution:
- Six spring-2019 Level TROLL 400 bricks (Brick0000019, 20, 24-27; FW-024, GP01-30, FW-215, FW-210, FW-127,
  FW-103, 2019-04-24 to 06-06): air pressure column 240-245 minutes late, r = 1.00; their three siblings
  (FW-301, -303, -304) are at 0 to -5.
- `hazen_aquatroll600_FW-126_20190207_20190604_v4` (Brick0002374): 60 minutes early (r 0.97).
- Aqua TROLL 600 2019: FW-106 (Brick0002373) +60 in all seasons, EU05 (2370, 2371) +60, GW-835 Oct-Dec (2376)
  +60, GW-835 Jun-Oct (2375) 0. Against the field sheet's 'Time Measured' for the identical reading: FW-106 brick
  +59/60 (13 of 14), EU05 +60 (36) and 0 (15), GW-835 0. Level TROLL 400 2019 water pressure +50 to +60 but their
  readings equal the field sheet's times (0); water pressure can lag the barometer physically, so not conclusive.
- Eleven-plus SSO Aqua TROLL 600 bricks starting 2026-01-23: 45-65 minutes late against the Area 3 station; the
  same sondes' bricks ending 2026-01-21/22 are at 0 to -5. The Area 3 station passes the sun test on both sides
  of that date (midpoint +1), so the shift is in the sonde bricks. 2026-01-23 is the monitoring builder's cutoff
  between build runs.
- All WS3 periods (export and API, 2022-2026) pass the sun test: first light +16 to +21, last light -16 to -21.
- Could not be checked: bricks without a pressure column (48, mostly SSO sondes), Level TROLL 500 (weak), and
  bricks before 2018-07-30 or between station records.
None of this affects the two packages awaiting load. Results in the scratchpad (`clockcheck.json`).

## 2026-12-23 both packages loaded into CORAL; sync started; sonde clock work on hold

User: load the two packages now; hold the 2026 data and a full check of the older bricks until discussed with
Shekhar (memory `hold-sonde-clock-fixes-for-shekhar`).
- Staged 19 files (checksums verified) and ran both `import_to_coral.py` scripts with `run_import.py` (recorded):
  Location0000606 `Y-12 PSS Tower`; Brick0002496-0002499 (field log) with Process0225007-0225010;
  Brick0002500-0002508 (weather) with Process0225011-0225019. Verified read-only: every brick has its process and
  the five weather replacements and the sonde v2 point at the bricks they replace.
- Lakehouse sync started from `sync-20261222-144533`.
- Not done: the continuous-monitoring feed still runs the old `cm_build.py` on dipa and its export-derived weather
  rows are not rebuilt (masking and thousands-comma fixes); to be done after the sync, dry run first.

## 2026-12-23 isolate mapping restarted

User: continue the mapping and sync the results when done. Re-created the held placeholder (`keep_off_stout`,
836075) and restarted `launch_mapping.sh` with PARALLEL=8 KEEP_FREE=8 (log
`/scratch/jmc/isolate_mapping_20261218.log`). When the driver exits: run the pslMeta / coverage stages, exchange
results between dipa and niya (new PSLs on dipa; bin quality and taxonomy on niya), then the file mirror.

## 2026-12-23 sync passed; 27 Well Survey isotopes: existing brick found scrambled, replacement built (not loaded)

- `sync-20261223-122831` passed: 13 brick tables added (Brick0002496-0002508), `sdt_location` updated, six
  obsolete tables dropped (0000082, 0002353, 0002481, 0002482, 0002486, 0002487); foreign keys 68 passed, 0 failed.
- Inventory item A7. Read every sheet of the three workbooks in `Stahl - isotopes/Isotopes/`. Correction to the
  inventory: v3 `Total data` has 108 samples (27 wells x 4 days), not 153 (that was the sheet's last used row).
- The existing `stahl_stable_isotope_27ws` (Brick0000078, loaded 2021-04-28, 107 rows) is wrong throughout,
  shown by matching its values to the March 2020 v1 workbook: all 107 rows hold the values of the sample one row
  earlier in the sheet (DP13-D36 absent; 26 rows hold another well's values), and six of eight variables hold
  another column (nitrate d15N/d18O = water d18O/d2H; water d2H/d18O = nitrate d18O/d15N; nitrite concentration
  and d18O exchanged). It has no nitrous oxide.
- Built `coral_import/stahl_isotopes_27ws_20261223` with `tools/build_stahl_isotopes_27ws_coral_import.py`:
  `stahl_stable_isotope_27ws_v2` [108 samples, 28 variables: nitrate, nitrite, nitrous oxide and water
  concentrations and delta values with standard deviations, counts, non-detect flags and the sheet's flags] and an
  Update Data process. Passes CheckGeneric. The workbook dates day 43 as 2019-10-17; the field log and CORAL have
  2019-10-16; matched by day number and noted. Site preference of N2O is stored as an isotope ratio with a
  category context because COMO has no term for it.

## 2026-12-23 weather rows of the continuous-monitoring feed rebuilt

Deployed the fixed `cm_build.py` and `fix_weather_exports_20261223.py` to dipa's feed code folder (backup
`cm_build.py.bak_20261223`), staged the export rows with it
(`staging/weather_exports_20261223`), ran the dry run and then the real run through `run_daily.sh --exec`
(log `logs/weather_exports_20261223_fix.log`; run id `weather-exports-20261223` recorded in `ingest_runs`).
Result, all checks ok: `hazen_hobo_ws1` export rows 34,723 -> 297,293 (1,729 solar readings of 1,000 W/m2 or
more); `hazen_hobo_ws2` 26,337 -> 26,357 (536); `hazen_hobo_ws3` 71,445 -> 71,445 with the hidden measurements
restored (458), its 88,282 API rows untouched, no overlap, no duplicate timestamps. Snapshots before the change:
ws1 900647187278358655, ws2 1298199312607763481, ws3 5445096881407106752.
