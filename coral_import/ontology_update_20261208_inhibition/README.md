# Ontology update: growth inhibition terms (2026-12-08)

COMO (`context_measurement_ontology.obo/.txt`), four terms:

- `ME:0000529 relative growth` (float, ratio units; under growth parameter): growth under a test condition relative to control cultures
- `ME:0000530 growth inhibition` (boolean; under binary): whether growth was significantly reduced relative to controls
- `ME:0000531 half maximal inhibitory concentration` (float, concentration units; under concentration; synonym IC50)
- `ME:0000532 confidence interval bound` (float; under statistic): lower or upper bound of a confidence interval; context
  names the estimate (measurement), the bound (position = lower/upper) and the level (confidence)

First use: `coral_import/carlson_2018_ion_sensitivity_20261208`. Installed 2026-12-09 on stout and coral-enigma (previous files kept as `*.pre_inhibition_20261209`) and reloaded with `toolx.upload_ontologies()`; the four terms verified in the OTerm collection.

`baseline/` holds the files installed before the update, `production/` the files to install on stout and
coral-enigma (`/home/coral/prod/data_import/ontologies/`), followed by `toolx.upload_ontologies()`.
