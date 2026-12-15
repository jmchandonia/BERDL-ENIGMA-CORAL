# Ontology update: Promote Bin process term (2026-12-15)

Process ontology (`process_ontology.obo/.txt`), one term:

- `PROCESS:0000055 Promote Bin` (under Assembly, beside Refine Bin; hidden, like Refine Bin and Binning): a bin is
  designated a metagenome-assembled genome by the person responsible for the bin set, with its contigs unchanged.
  Refine Bin remains the term for a MAG whose contigs were changed.

Installed 2026-12-15 on stout and coral-enigma (previous files kept as `*.pre_promote_bin_20261215`), reloaded with
`toolx.upload_ontologies()` (recorded in `upload_new_data_claude.ipynb`); verified in the OTerm collection (56 PROCESS terms).

Agreed in the metagenome naming convention (`skills/coral-data-modeling/references/domains/metagenomes.md`);
approved by the user 2026-12-15. First use: Dylan Chivian's CheckM "HQ" bins from his 2022 KBase narratives.

`baseline/` holds the files installed before the update, `production/` the files to install on stout and
coral-enigma (`/home/coral/prod/data_import/ontologies/`), followed by `toolx.upload_ontologies()`.
