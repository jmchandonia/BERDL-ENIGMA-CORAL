# Core Pilot total metals and pore-water chemistry (2026-12-22)

## adams_total_metals_corepilot.hndarray

- 56 samples (EB106 42, EB271 14) x 54 isotopes; 315 of 3024 cells not detected.

## hazen_porewater_ions_corepilot.hndarray

- 59 samples (56 core segments + groundwater ['FW106-04-05-17', 'FW115-24-04-05-17', 'GW271-03-29-17']) x 14 molecules, mg/L.
- values + below-limit per molecule: fluoride 43+1<; chloride 45+0<; nitrite 10+12<; bromide 5+12<; nitrate 52+0<; sulfate 56+0<; phosphate 0+15<; sulfide 24+7<; lithium 23+14<; sodium 58+0<; ammonium 29+10<; potassium 36+7<; magnesium 39+3<; calcium 43+1<
- detection limits stored: 80; recovered volume: 54 values; as text: ["EB106-05-04: 'No samples'", "EB271-02-01: '<25'"]

## hazen_porewater_organic_acids_corepilot.hndarray

- 59 samples (56 core segments + groundwater ['FW106-04-05-17', 'FW115-24-04-05-17', 'GW271-03-29-17']) x 4 molecules, uM.
- values + below-limit per molecule: lactate 0+0<; acetate 18+6<; propionate 3+0<; formate 26+3<
- detection limits stored: 9; recovered volume: 54 values; as text: ["EB106-05-04: 'No samples'", "EB271-02-01: '<25'"]


## Loaded 2026-12-22

- `adams_total_metals_corepilot` = Brick0002493 (Process0225004, 56 samples);
  `hazen_porewater_ions_corepilot` = Brick0002494 (Process0225005, 59 samples);
  `hazen_porewater_organic_acids_corepilot` = Brick0002495 (Process0225006, 59 samples).
- Decisions at review: lactate kept although empty, as a record that it was measured for; the EB271 groundwater row
  stays on GW271-03-29-17; total metals is one brick for both cores.
