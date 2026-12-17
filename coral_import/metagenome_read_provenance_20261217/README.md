# Provenance for the Arkin-lab core-pilot metagenome reads (20261217): DRAFT FOR REVIEW

CORAL has 134 Reads from KBase narrative 48549 with no producing process. This package links 130 of them
to a Community by a Shotgun Sequencing process, creating the 9 groundwater filter Communities that
did not exist. Nothing has been loaded.

| | Count |
| --- | --- |
| New Communities (groundwater aliquot + filter fraction) | 9 |
| Filter processes (Sample -> Community) | 9 |
| Shotgun Sequencing processes (Community -> Reads) | 130 (22 onto new Communities, 108 onto existing sediment Communities) |
| Protocols | 2 |
| Read sets left without provenance (controls and blanks) | 4: blank-R1-2018-11-06.reads, blank-R2-2018-11-06.reads, extraction-negative-control.reads, water-negative-control.reads |

`reads_to_community.tsv` lists every read set with its Community, date and protocol.

## Choices made (1 to 3 confirmed by the user 2026-12-17)

1. Person on the Filter processes: Hazen Lab for the aliquots filtered on site, Arkin Lab for the aliquots shipped
   unfiltered. The records do not say who filtered. The on-site Filter processes carry the sampling date; the three
   LBNL ones have no date, because when that water was filtered is not recorded.
2. Person on the sequencing processes: Arkin Lab (as the isolate sequencing processes do), not Lauren Lui.
3. The eight read sets of the 2018-06-05 technical-replicate test run are included, because the Reads are already
   in CORAL; they can be left unlinked instead.
4. FW115-24 sampling date: 2017-04-05. CORAL has eleven FW115-24 samples of that date and no sample of any well
   dated 2017-04-10, so the 4/10/2017 in most FW115-24 rows of Lauren Lui's sheet is taken as an error there (one of
   her FW115-24 rows also says 4/5); checked with the user 2026-12-17. No new samples are needed.
5. Replicate extractions of one sediment sample all attach to the one Community named for the sample.

## Applied

- 2026-12-17: loaded on the CORAL hub (log `reports/import_run_20261217.log`, recorded in
  `upload_new_data_claude.ipynb`): protocols Protocol0000087-88, Communities Community0005461-5469, 9 Filter and
  130 Shotgun Sequencing processes. Lakehouse: sync-20261217-144454.
