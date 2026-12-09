# CORAL import package: Carlson et al. 2018 inorganic-ion sensitivity (20261208)

Built by `tools/build_carlson_2018_ion_sensitivity_coral_import.py` from the paper's Supplementary Tables file
(`coral_import/carlson_2018_ion_sensitivity_source/`, doi:10.1038/s41396-018-0328-1). Needs the COMO update
`coral_import/ontology_update_20261208_inhibition` (relative growth ME:0000529, growth inhibition ME:0000530, half maximal
inhibitory concentration ME:0000531, confidence interval bound ME:0000532) and `coral_import/ontology_update_20261209_compounds`
(24 compound terms) installed and reloaded first.

| Brick | Shape | Variables |
| --- | --- | --- |
| carlson_isolate_ion_sensitivity_2018 | 194 rows (193 isolates; FW305-37 twice) x 17 treatments | relative growth (percent of no-stress controls), growth inhibition call |
| carlson_inorganic_ion_ic50_2018 | 80 compounds x 11 conditions | IC50 (M) and lower/upper 95% confidence interval bounds, each with tested limit and above/below flags |

Protocol `carlson-2018-inorganic-ion-sensitivity`. Processes (Hans Carlson <ENIGMA:0000060>, ENIGMA Microbial Isolation Characterization <ENIGMA:0000004>; no dates: the paper gives none): Assay Growth, 193 strains -> isolate-screen brick;
Computation, 66 growth-curve bricks of `coral_import/carlson_2018_growth_plates_20261209` -> IC50 brick. Load with `import_all_to_coral.py`.
Isolate screen: 1925 of 3298 cells called inhibited; relative growth -4.4 to 178.7 percent.
IC50 table cells: {"IC50 above": 253, "IC50 below": 172, "IC50 value": 455, "lower above": 240, "lower below": 236, "lower value": 404, "upper above": 291, "upper below": 155, "upper value": 434}; 48 of 80 compounds carry a field-survey parameter.
CAS numbers restored from spreadsheet damage (check digit verified): Sodium perchlorate monohydrate: 2151829 -> 7791-07-3; Sodium Chlorate: 2146053 -> 7775-09-9; rubidium chloride: 2151958 -> 7791-11-9; Calcium chloride dihydrate: 10035-04-08 -> 10035-04-8; Ammonium chloride: 12125-02-09 -> 12125-02-9; Hydroxylamine hydrochloride: 1304222 -> 5470-11-1; Palladium(II) chloride: 2099324 -> 7647-10-1.
