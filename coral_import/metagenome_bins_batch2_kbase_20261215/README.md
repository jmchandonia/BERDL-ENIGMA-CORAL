# Metagenome bins, batch 2 (20261215): Dylan Chivian's 2022 KBase narratives. DRAFT FOR REVIEW

Fifteen KBase "MG Assembly" narratives (GW271, FW106 and FW115-24 groundwater of 2017; twelve EB106 sediment
segments). Nothing here has been downloaded or applied.

| | Count |
| --- | --- |
| Trimmed paired read sets (inputs to an assembly or a binner) | 44 |
| Assemblies (metaSPAdes, contigs >= 2,000 bp) | 23 on 17 sources |
| DAS Tool bin sets / bins | 23 / 752 |
| MAGs (CheckM "HQ" bins, promoted unchanged) | 295 |
| MAG genomes (RAST) | 295 |
| Processes | 680 (44 Reads Processing, 23 Metagenome Assembly, 23 Binning, 295 Promote Bin, 295 Genome Annotation) |
| Manifest rows | 1409 |

- `names.tsv`: every object with its KBase name and reference and its new name.
- `edr/plan.tsv`: what is fetched from KBase and where it goes; `edr/manifest_rows.tsv`: the manifest rows.
- `static/`, `process/`, `import_to_coral.py`: the CORAL records. Person: Dylan Chivian; campaign: Core Pilot.
- Assemblies of one source are numbered by library date, then library name. MAGs are numbered per source in
  assembly then bin order. Each HQ bin was checked to have exactly the contigs of the DAS Tool bin it came from.
- The raw read libraries are existing CORAL Reads (same names as in KBase); they still lack Community and
  sequencing provenance, which is a separate package.
