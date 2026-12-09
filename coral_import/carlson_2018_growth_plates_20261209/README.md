# CORAL import package: growth curves behind Carlson et al. 2018 Table S5 (20261209)

Built by `tools/build_carlson_2018_growth_plates_coral_import.py` from 72 plates of the Arkin and Deutschbauer lab growth
curve database (`coral_import/carlson_2018_growth_plates_source/`). Needs the COMO updates
`ontology_update_20261208_inhibition` and `ontology_update_20261209_compounds`; loaded by
`coral_import/carlson_2018_ion_sensitivity_20261208/import_all_to_coral.py` (protocol `carlson-2018-inorganic-ion-sensitivity` first).

72 bricks `<upload date>_<strain>_IonArray_<plate>.ndarray`, each [time points, 384 wells] of optical density, in the format of
the existing high-throughput growth bricks. Every compound has an ontology term: 58 ChEBI, 24
COMO "molecules not in ChEBI" (`reports/compound_mapping.tsv`). One Assay Growth process per brick (Hans Carlson <ENIGMA:0000060>, ENIGMA Microbial Isolation Characterization <ENIGMA:0000004>; no dates).

| Plates | Table S5 column | Basis of the pairing |
| --- | --- | --- |
| 1436-1441 (6) | N2E2 LB/aerobic | IC50s re-estimated from these curves agree with the column (about 15%); the two LB runs fit both LB columns equally and are assigned by run date, the table's columns being in upload order |
| 1454-1459 (6) | N2E2 LB/nitrate | paired by strain, medium, atmosphere and run date; re-estimated IC50s differ about twofold, so the pairing is not confirmed by the curves |
| 1442-1447 (6) | N2E2 Glucose/aerobic (probable) | database medium RCH2_defined_glucose_YE; best-fitting glucose run for this column (re-estimated IC50s within about 45%) and uploaded with the LB, LB/nitrate and lactate runs that precede and follow it in the table |
| 1448-1453 (6) | N2E2 Lactate/aerobic (probable) | database medium RCH2_defined_YE; the best-fitting run for this column (re-estimated IC50s within about 27%) and uploaded with the LB, LB/nitrate and glucose runs; the database does not name the carbon source |
| 1490-1495 (6) | N2E2 LB/aerobic (2) | IC50s re-estimated from these curves agree with the column (about 15%); assigned to the second LB column by run date (uploaded with the KB run) |
| 1496-1501 (6) | N2E2 KB/aerobic | IC50s re-estimated from these curves agree with the column (about 20%) |
| 1568-1579 (7) | N2E2 Glucose/aerobic (2) (probable) | paired by strain, medium and run date (uploaded with the 0.25x-minerals run); re-estimated IC50s within about 70% |
| 1574-1578 (5) | N2E2 Glucose/aerobic 0.25xMinerals | IC50s re-estimated from these curves agree with the column (about 35%) |
| 1774-1779 (6) | N2E2 R2A/aerobic | IC50s re-estimated from these curves agree with the column (about 12%) |
| 1786-1791 (6) | 10B01 R2A/aerobic | IC50s re-estimated from these curves at the final reading (about 115 h) agree with the column (about 20%) |
| 1822-1827 (6) | none: repeat of the 10B01 R2A/aerobic run (November 2017) | same strain and medium as the tabulated run; the October run (plates 1786-1791) fits the column better, so this run is not an input of the IC50 brick |
| 1828-1833 (6) | 10B01 R2A/nitrate | paired by strain, medium and atmosphere only; re-estimated IC50s differ about threefold, so the pairing is not confirmed by the curves |

Not included: the raw readings of the Table S6 isolate screen (not found in the database); array runs in media the paper does
not tabulate (plates 1460-1471, 1580-1585), the 2016 pilot runs (1326-1382), the Rhodanobacter MT42 run (1792-1797) and the
arrayed-isolate Al/Ca/Mn dose plates (1614-1637).
