# ENIGMA: Project-Specific Modelling Rules

Rules that apply to ENIGMA data in CORAL and `enigma.coral`, on top of the
general rules in the other reference files. A project with no CORAL instance
does not need this file.

## Where things are

- **CORAL**: the authoritative database, loaded through its JupyterHub
  (`update-coral`).
- **ENIGMA Data Repository (EDR)**: files (reads, genomes, images, instrument
  files), one area per data family, each with a `manifest.tsv`
  (ID, Date, Data Type, File Name, Method, Inputs). CORAL links point into it.
  Master copy on niya, working copy on dipa; the metagenome area's folder
  layout, manifest rules, snapshots and scripts are in `domains/metagenomes.md`
  (sections 3 to 5). In the isolate area a folder is a strain; in the
  metagenome area a folder is a CORAL Sample, with a source folder beneath it
  where the sample was split into filter fractions.
- **Lakehouse**: the EDR's files, mirrored from dipa by `sync_berdl.sh` to
  `enigma-data-repository/` in BERDL object storage (a separate sync from the
  tables); `enigma.coral` (mirror of CORAL), plus feed namespaces that do
  not go through CORAL (`enigma.continuous_monitoring`, `enigma.sso_staging`,
  `enigma.fitprivate`).
- **Ontologies**: COMO (`ME:`), data types (`DA:`), processes (`PROCESS:`),
  ENIGMA campaigns, labs and people (`ENIGMA:`), units (`UO:`), ChEBI, ENVO,
  NCBI Taxonomy and a few value-set ontologies.

## Field and instrument data

- **No Sample objects when nothing was collected.** Sondes, weather stations,
  borescope and probe profiles hang off a Location with port, depth and
  date-time, like the Level TROLL and Aqua TROLL bricks.
- **Depths are below ground surface**, with both reference ends stated
  (`top`, `bottom`), because sampling depths elsewhere are below ground
  surface. Keep a casing height in the brick only when CORAL has no other
  record of it.
- **Related bricks join on Location, port, depth and date-time.**
- **For a single-location time series, location is array context**; it is
  materialised as a constant column in the Lakehouse so the table joins.
- **Field-day metadata** (weather, samplers) stays a dimension variable.

## Campaign, lab and people

- Every brick's array context names its `ENIGMA Campaign` and its lab or
  person (`ENIGMA Labs and Personnel`), and its producing process carries the
  same. These are never Lakehouse columns.
- A campaign, lab or person term is added to the ENIGMA ontology when its data
  arrive.
- Use the lab that produced the data, checked against the ontology (people are
  filed under their lab) and the paper's corresponding author, not assumed.

## Wording

- Physical samples are "samples", not "bottles", in everything a lab member
  will read.

## Sample names

ENIGMA sample names may contain only capital letters, digits and dashes
(`^[A-Z0-9-]+$`): no lower-case letters, underscores, spaces, periods or other
punctuation. Convert source labels accordingly (`L7_SZ2` becomes `L7-SZ2`,
`Metals` becomes `METALS`). About 95 legacy samples from before this rule
(for example `FW106-11-13-12 timepoint 2`) break it; do not rename them, and
do not copy their style.

Never invent a sample identifier silently. When the field team's sample sheet
(for example the Hazen Lab metadata workbooks) gives the sample a name, use that
name verbatim as long as it matches `^[A-Z0-9-]+$`, even if it follows a different
convention from neighboring datasets; map lab-internal IDs (sequencing or
analysis IDs) to it rather than inventing one. Ask the user before recording
those internal IDs in CORAL names, descriptions or brick comments; by default
leave them out, since they confuse users, but there may be a reason to keep them. Only when no recorded name exists,
build one from facts and the prevailing convention for that sample type, and
report the choice for approval.

Two SSO conventions coexist. Campaign samples since 2023 (initial well
characterization, 2024 pump test, 2024 pilot time series) use
`WELL-ZONE-YYYYMMDD-ASSAY`, one sample per assay bottle
(`U2-SZ1-20240313-METALS1`, `L7-SZ1-20240909-ICTOC`, `U1-SZ1-20240909-NH3NO2`).
One-off samplings and the 2025 pump test 2 onward use the field sheet's
date-first names (`20240529-M5-SZ2-F8`, `20250922-U2-SZ2-AODC`). Filtered
fractions append the filter code (`...-F01`, `...-F8`) in both.

Filter fractions use the lab's filter code: `F01` = 0.1 um, `F02` = 0.2 um,
`F8` = 8 um, `F10` = 10 um. There is no formula; use the code the field or
lab record uses, and add a new code here when one appears.

## Static import headers (checked 2026-08-13; recheck against the typedef)

This mapping reflects the typedef checked for the 2026-08-13 FEBa package and
must be rechecked if the schema changes:

| Type | Addition headers | Required non-PK fields |
| --- | --- | --- |
| `Genome` | `name`, `strain`, `n_contigs`, `n_features`, `link` | `name`, `n_contigs`, `n_features`, `link` |
| `Gene` | `gene_id`, `genome`, `aliases`, `contig_number`, `strand`, `start`, `stop`, `function` | `gene_id`, `genome`, `contig_number`, `strand`, `start`, `stop` |
| `Condition` | `name` | `name` |
| `Protocol` | `name`, `description`, `link` | `name` |
| `TnSeq_Library` | `name`, `genome`, `primers_model`, `n_mapped_reads`, `n_barcodes`, `n_usable_barcodes`, `n_insertion_locations`, `hit_rate_essential`, `hit_rate_other` | `name`, `genome`, `primers_model` |

The consequential distinctions are:

- Genome uses `strain`, not `strain_id`.
- Gene uses `gene_id`, not `name`.
- Gene and TnSeq Library use `genome`, not `genome_id`.

## Taxon names

Standard nomenclature: genus capitalised, species lower case, spaces not
underscores where the underscore stands for a space, "Candidatus" kept,
lower-case `incertae sedis`. Keep underscores that are part of an identifier
(GTDB `Genus_A`, accession or strain identifiers, SILVA and RDP group names).
A new import must match existing Taxon names ignoring case and separators
before adding one.

## Worked term decisions

- "Growth relative to control" could be composed (`ratio`; measurement =
  optical density; relative = control). A term `relative growth` was added
  under "growth parameter" because it is a standard named quantity reused
  across papers.
- `confidence interval bound` (a statistic; context: measurement = the
  estimate, position = lower or upper, confidence = 0.95) was added in
  preference to qualifying the estimate with `position`, because statistics
  are primary.
- The yes/no "growth inhibition" call got its own boolean term because the
  existing boolean `growth` means something else.
- Compounds absent from CORAL's ChEBI (metal-NTA complexes, some hydrates and
  salts) became COMO "molecules not in ChEBI" terms linked to the metal and
  ligand, or to the anhydrous compound.

## Data families and where their rules are

| Family | Rules and worked examples |
| --- | --- |
| Metagenome assemblies, bins, MAGs | `domains/metagenomes.md` |
| Isolates, genomes, isolate bricks | the `update-enigma-isolates` skill |
| RB-TnSeq fitness | the `update-fitprivate` skill |
| High-throughput growth plates | `tools/growth_export/`, `tools/build_carlson_2018_growth_plates_coral_import.py` |
| Amplicon (16S, ITS) counts and taxonomy | `tools/build_sso_oneoff_16s_coral_import.py`, `tools/build_27ws_bug_trap_coral_import.py`, `tools/build_corepilot_its_geochip_coral_import.py` |
| Field campaign geochemistry | `tools/build_sso_batch_ab_coral_import.py`, `tools/build_spring2019_batch_c1_coral_import.py` |
| Monitoring (sondes, weather, manual logs) | `tools/build_monitoring_update2_coral_import.py`, `continuous_monitoring/` |

Families without their own reference file are documented only by their
builders and package READMEs. Write a `domains/<family>.md` when a rule for one
of them is agreed.
