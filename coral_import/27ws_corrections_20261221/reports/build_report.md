# 27 Well Survey corrections: replacement bricks (2026-12-21)

## chakraborty_c_n_27ws -> chakraborty_c_n_27ws_v2

- 399 samples; values moved between four variables, none altered.
- 1466 corrected values equal the lab files; 60 have no lab value to compare (samples not in the four lab files read); 0 disagree.
- Non-empty counts per variable, old -> new: TC 201 -> 201, DOC 353 -> 399, DIC 372 -> 201, TN 201 -> 372, DON 399 -> 353

## chakraborty_anions_27ws -> chakraborty_anions_27ws_v2

- 525 samples x 5 anions; only EU05-D18 and FW106-D18 change (values before the exchange):
  - concentration: EU05-D18 {'chloride': 280.6, 'nitrate': 2407.05, 'nitrite': 0.0, 'sulfate': 1510.31, 'phosphate': 0.0} <-> FW106-D18 {'chloride': 2.83, 'nitrate': 6.87, 'nitrite': 0.0, 'sulfate': 79.49, 'phosphate': 0.0}
  - below: EU05-D18 {'chloride': 0, 'nitrate': 0, 'nitrite': 1, 'sulfate': 0, 'phosphate': 1} <-> FW106-D18 {'chloride': 0, 'nitrate': 0, 'nitrite': 1, 'sulfate': 0, 'phosphate': 1}


## Loaded 2026-12-21

- `chakraborty_c_n_27ws_v2` = Brick0002489, `chakraborty_anions_27ws_v2` = Brick0002490.
- Update Data: Process0225000 (Brick0000075 -> Brick0002489), Process0225001 (Brick0000074 -> Brick0002490).
- The first run stopped at the process step: the old bricks are registered as `chakraborty-cn-27ws.hndarray` and
  `chakraborty-anions-27ws.hndarray`. No process had been created. Loaded
  `process/process_update_data_27ws_corrections_20261221b.tsv`, which names the inputs by those keys; the first
  process file was not used. The bricks were uploaded once.
- Read back from the hub's data_store: C/N has the same samples and the same multiset of values as the old brick,
  EU05-D69 now 56.96 / 1.47 / 55.5 / 0.77 / -0.21; the anions brick differs from the old one in EU05-D18 and
  FW106-D18 only.
