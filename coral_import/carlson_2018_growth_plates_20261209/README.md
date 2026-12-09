# CORAL import package: growth curves behind Carlson et al. 2018 Table S5 (20261209)

Built by `tools/build_carlson_2018_growth_plates_coral_import.py` from 60 plates of the Arkin and Deutschbauer lab growth
curve database (`coral_import/carlson_2018_growth_plates_source/`). Load after
`coral_import/carlson_2018_ion_sensitivity_20261208` (protocol `carlson-2018-inorganic-ion-sensitivity`); no ontology change of its own.

60 bricks `<upload date>_<strain>_ION80_<plate>.ndarray`, each [time points, 384 wells] of optical density, in the format of
the existing high-throughput growth bricks. 55 of 82 compounds are ChEBI terms
(`reports/compound_mapping.tsv`); 27 become new Condition records. One Assay Growth process per brick
(Hans Carlson <ENIGMA:0000060>, ENIGMA Microbial Isolation Characterization <ENIGMA:0000004>; no dates).

| Plates | Table S5 column | Basis of the pairing |
| --- | --- | --- |
| 1436-1441 (6) | N2E2 LB/aerobic or N2E2 LB/aerobic (2) | IC50s re-estimated from these curves agree with both LB columns (about 15%); which of the two LB runs is which column is not determined |
| 1490-1495 (6) | N2E2 LB/aerobic or N2E2 LB/aerobic (2) | IC50s re-estimated from these curves agree with both LB columns (about 15%); which of the two LB runs is which column is not determined |
| 1454-1459 (6) | N2E2 LB/nitrate | paired by strain, medium and atmosphere only; re-estimated IC50s differ about twofold, so the pairing is not confirmed |
| 1496-1501 (6) | N2E2 KB/aerobic | IC50s re-estimated from these curves agree with the column (about 20%) |
| 1568-1579 (7) | N2E2 Glucose/aerobic or N2E2 Glucose/aerobic (2) | paired by strain and medium only; re-estimated IC50s do not confirm either glucose column |
| 1574-1578 (5) | N2E2 Glucose/aerobic 0.25xMinerals | IC50s re-estimated from these curves agree with the column (about 35%) |
| 1774-1779 (6) | N2E2 R2A/aerobic | IC50s re-estimated from these curves agree with the column (about 12%) |
| 1786-1791 (6) | 10B01 R2A/aerobic | IC50s re-estimated from these curves at the final reading (about 115 h) agree with the column (about 20%) |
| 1822-1827 (6) | 10B01 R2A/aerobic (repeat run of November 2017) | same strain and medium as the tabulated run; the October run (plates 1786-1791) fits the column better |
| 1828-1833 (6) | 10B01 R2A/nitrate | paired by strain, medium and atmosphere only; re-estimated IC50s differ about threefold, so the pairing is not confirmed |

Not included: Table S5 columns with no matching run in the database (N2E2 Lactate/aerobic; one of the two glucose columns);
the raw readings of the Table S6 isolate screen (not found in the database); array runs in media the paper does not tabulate
(plates 1442-1453, 1460-1471, 1580-1585), the Rhodanobacter MT42 run (1792-1797) and the arrayed-isolate Al/Ca/Mn dose
plates (1614-1637).
