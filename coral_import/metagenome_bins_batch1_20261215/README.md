# Metagenome bins, batch 1 (20261215): DRAFT FOR REVIEW

Torben Nielsen's 2019 metaSPAdes assemblies and MetaBAT2 bins of 16 groundwater libraries, and Lauren Lui's April 2019
re-binning of three of them, brought under the naming convention
(`skills/coral-data-modeling/references/domains/metagenomes.md`). Nothing here has been applied.

| | Count |
| --- | --- |
| Assemblies (15 with bins; `FW301` has none) | 16 |
| Bin sets | 18 |
| Bins, Torben Nielsen (`bset1`), already in CORAL under old names | 623 |
| Bins, Lauren Lui (`bset2`), new to CORAL | 66 |
| Files to copy to the EDR | 17790 (350 GB at source) |
| Manifest rows | 721 |
| CORAL records renamed in place | 655 |

## Files

- `names.tsv`: every assembly, bin set and bin with its old and new name.
- `edr/plan.tsv`, `edr/manifest_rows.tsv`: what would be copied where, and the manifest rows.
- `rename/rename_map.tsv`: CORAL records renamed in place (ids kept). `rename/protocol_edits.tsv`: three placeholder
  protocol descriptions replaced with what the logs show.
- `static/`, `process/`: new records (Lauren Lui's 66 bins, three Binning processes, one protocol).
- `source/`: the listings from ipa that everything is generated from.

## Evidence

- Sample and fraction: Tian et al. 2020 (12 wells, 0.2 um filters); Lauren Lui's README in `FW106_bins.tgz`; the 2015
  library names. CORAL's existing provenance was not used.
- Every binned contig is in its assembly with the same length; no contig is in two bins of a set; each of the 623
  existing CORAL bins has exactly the contigs of the file it is renamed from (checked by this builder).
- No MAGs: no owner has selected any of these bins.

## Order of application (each step needs explicit approval)

1. After the area restructure (`edr_changes/metagenome_restructure_*`): copy files to the EDR on dipa and append
   the manifest rows.
2. In CORAL: rename the records in `rename/rename_map.tsv` in place, replace the three protocol descriptions.
3. Load `import_to_coral.py` (new protocol, Lauren Lui's bins, their processes).
4. Sync to the Lakehouse.

The export used to find record ids was sync-20261125-134831; re-check ids and names against live CORAL before step 2.

## Applied

- 2026-12-15: `rename/02_rename.py` run on the CORAL hub (recorded in `upload_new_data_claude.ipynb`; output in
  `rename/02_rename_run_20261215.log`): 16 Reads, 16 Assemblies and 623 Bins renamed in place, ids kept; links of the
  reads and assemblies set to the EDR paths; name index and each bin's assembly name updated; 655 of 655 verified.
  Records before the change: `coral-enigma:/home/coral/prod/data_import/data/metagenome_bins_batch1_records_before_20261215.json`.
- 2026-12-15: `rename/03_protocols.py` run on the hub: descriptions of `nielsen-2019-reads`, `nielsen-2019-assembly`
  and `nielsen-2019-binning` replaced (previous records saved on the hub as
  `metagenome_bins_batch1_protocols_before_20261215.json`).
- 2026-12-15: `import_to_coral.py` loaded (log `reports/import_run_20261215.log`): protocol
  `lui-2019-metabat2-binning` (Protocol0000080), 66 bins (Bin0000624 - Bin0000689; 15, 22 and 29 on the three
  assemblies), Binning processes Process0224177 - Process0224179.
- Not yet applied: read counts of the 16 cleaned reads (to be recounted from the EDR files), the Lakehouse sync.
- 2026-12-16: `rename/04_read_counts.py` run on the hub (plan `rename/read_count_corrections.tsv`): read counts of
  14 cleaned read sets corrected from the EDR files (2 were already right), and the raw reads `FW602-26-06-10-14`
  corrected from 178,885,738 to 174,103,250. Previous records saved on the hub as
  `metagenome_bins_batch1_reads_before_counts_20261216.json`.
