# ENIGMA Google Drive data inventory and CORAL import status

Prepared 2026-10-07 from the NFS mirror of the ENIGMA team drive:
`/mnt/net/dipa.jmcnet/data/backup/google-drive/enigma_team_drive_data_enigma_backup`

CORAL status was determined against the live production export taken 2026-10-07
(719 current bricks; 24 campaigns; sample, community, location, strain and
protocol name lists). "In CORAL" means a current brick (or core-type records)
holds the data; it does not mean every column of the source file was captured.

> Sources beyond the Drive (added 2026-12-04): section 7 lists data found in the KBase ENIGMA organization, in
> `~/data/enigma` on ipa and in the lakehouse genome depot; per-item tables are in `data_catalog/`. Section 8 summarizes the
> survey of published ENIGMA papers with supplementary or deposited data.

## How to read this document

* **Where the data live** is one of:
  * `in document` — the numbers are in the spreadsheet / docx itself;
  * `files in folder` — the document is a README or metadata sheet, and the
    data are sibling files in the same Drive folder (fastq, csv, pdf, ...);
  * `linked` — the document points to data elsewhere, with the link host
    named (Google Drive, KBase, Arkin lab EDR path on niya/namib, Box,
    Dropbox, GNPS, ESS-DIVE, ...).
* **CORAL status** is one of `in CORAL (brick ...)`, `partly in CORAL`,
  `samples only` (sampling/processes exist but no measurement brick),
  `not in CORAL`, `derived/export from CORAL` (nothing to import),
  `n/a` (planning/meeting documents, no data).
* Rows marked **gap** are the candidates for new CORAL imports.

## Mirror hygiene notes

| Issue | Detail |
| --- | --- |
| Total files in mirror | 25,516 |
| Recursive shortcut copies | 8,517 files under paths containing `Cone Penetrometer Sampling 2020/` are a Drive shortcut mirrored as nested copies of the CPT folder; excluded. |
| Exact duplicate folders | `2023_2024_One-Off Sampliing/` (older copy of `2023_2024_2025_One-Off Sampliing/`), `ENIGMA_Imaging/Atlas_Isolate Images/`, `Data_ComparativeMetagenomics_Pilot/Zhou Lab/{SSO.Sediment.2023,Pilot.ITS…,100_Well_16s_Sequence,Protocols_ZhouLab}/` and `…/Alm Lab/` (copies of `FRC Sequence Data/…`), `2025_EnCom_SSO_sediment_M6_pilot/Baliga_metagenomes/RawTrimmedReads/` (copy of `Enrichments/SSOM6SED/`). |
| Files after de-duplication | 16,325 |
| Documents indexed (xlsx/xlsm/docx/csv/tsv) | 1,559 |
| Links to Arkin lab servers | No `niya` URLs anywhere. EDR paths appear only as `/auto/sahara/namib/home/gtl/enigma-data-repository/...` strings in two isolate workbooks (both already represented in CORAL by `isolate_sequence_and_quality_arkin_260921`). |

Scratch index files (per-document sheets, headers, hyperlinks) are in the
session scratchpad under `gdrive/` (`index.jsonl`, `documents.tsv`,
`dedup_files.tsv`); they are not part of the repo.

---

## 1. Field campaigns, 2017–2020 (FRC wells)

### 2017_Pilot Sediment Campaign (Core Pilot, EB106 / EB271)

| Document | Data type | Where the data live | CORAL status |
| --- | --- | --- | --- |
| `Pilot Project Data Log.xlsx` | Index of lab results: FvN nitrate respiration (N2O/NH4), Majumder SRB silver-wire assays, others (15 rows) | linked (Google Drive file ids ×10) | partly: Stahl acetylene (`stahl_corepilot_acetylene`), Wall sulfide (`wall_corepilot_sulfide_106/271`) are in CORAL; the linked raw FvN and Majumder files were not resolvable from the mirror. |
| `ENIGMA Field Sample data from Hazen Lab.docx` | Pointer document | linked (enigma.lbl.gov/data/field, Dropbox `ENIGMA_ORNL_FieldSampling`, Drive) | n/a (100WS field data already in `hazen_field_100ws`, `hazen_insitu_100ws`, `hazen_insitu_hach_100ws`) |
| 415 `.tiff`, `.dm4`, 9 `.xls`, 9 `fastq.gz` in folder | EM images and raw amplicon reads for pilot cores | files in folder | micro-CT **loaded** 2026-11-06 (all 14 ALS 8.3.2 reconstructions, 742 GB from ~/data/enigma/walian/microCT, as EDR stacks + 10 slices; the Drive holds a subset); the `.dm4` (2024 Tecnai image of 'E16A2 grid A6', sample unknown) not loaded; reads: Zhou OTU tables in CORAL (`zhou_otu_count_corepilot_106/271`, `zhou_otu_id_corepilot`) |

Core Pilot lab data confirmed in CORAL: Adams metals, Hazen XRF (major/trace/U),
Hazen AODC (raw + processed), Fields DAPI/BONCAT, Northen raw metabolomics,
Chakraborty C/N/moisture, Hazen pH/conductivity, Zhou 16S OTUs.

### FRC_Microarray, FRC Sequence Data, Data_ComparativeMetagenomics_Pilot

| Document | Data type | Where the data live | CORAL status |
| --- | --- | --- | --- |
| `FRC_Microarray/2017_Pilot_Core_GeoChip_JoeLab/Pilot.core.GeoChip.T5S2.log.RA.csv` + ReadMe | GeoChip 5 functional-gene relative abundance for EB106/EB271 cores | in document (csv) | in CORAL (`zhou_lab_corepilot_2017_geochip5` + `_taxonomy`, 2026-11-10) |
| `FRC Sequence Data/Zhou Lab/Pilot.16S.sequencing.ENIGMA.Version170606/` (OTU tables, treatment csv, Analysis_ArkinLab merged csv) | Pilot core 16S OTUs + Arkin-lab merge with field measurements | in document (csv) + linked (Drive, Box, zhoulab5.rccc.ou.edu) | in CORAL (`zhou_otu_count_corepilot_*`); Arkin merged tables are derived |
| `FRC Sequence Data/Zhou Lab/Pilot.ITS.sequencing.ENIGMA.version171101/` (ITS OTU tables + ReadMe) | Pilot core fungal ITS OTUs | in document (csv) + linked (Dropbox zip) | in CORAL (`zhou_lab_corepilot_2017_OTU_ITS/_count/_taxonomy`, 2026-11-10) |
| `FRC Sequence Data/Zhou Lab/100_Well_16s_Sequence/` (`otu.table.txt.gz`, README) | 100 Well Survey OTU table | files in folder | in CORAL (`zhou_otu_count_100ws_v2`, `zhou_otu_id_100ws`, `zhou_otu_repseq_100ws`) |
| `FRC Sequence Data/Alm Lab/` (eotus lineages, README) | 100WS Alm-lab eOTU tables | files in folder | not in CORAL (superseded by Zhou OTUs; low priority) |
| `FRC Sequence Data/Arkin Lab/README.docx` | Email describing 2017 bottom-up analysis | n/a | n/a |
| `FRC Sequence Data/Zhou Lab/SSO.Sediment.2023/` | SSO sediment 16S ASV (v230726, v230906) | in document (csv/xlsx) | in CORAL (`zhou_lab_sso_sediment_ASV_*`) |
| `Data_ComparativeMetagenomics_Pilot/Wall Lab/2017-10-17 SRB 16S abundance…xlsx`, `Core16Srarefied-KD.xlsx` | Wall-lab reworking of Zhou OTUs (SRB relative abundance, alpha diversity) | in document | derived; not needed |

### 2017 EVO Injection

| Document | Data type | Where the data live | CORAL status |
| --- | --- | --- | --- |
| `Zhou - 16S sequencing/ReadMe_EVOinjection2017_16S_v20230222.docx`, `20230222.metadata.csv`, `V230222.zOTU/` (zOTU tables), `Raw sequencing data/{141003,141031,180507,180717,200724}/` (20 fastq, 30 GB) | 16S zOTU tables and raw reads for the 2017 EVO injection time series (71 samples) | in document (csv) + files in folder | **not in CORAL (gap)**: no EVO campaign bricks; samples not present |

### 2019_Spring_Integrated Sampling (Spring 2019 campaign)

CORAL holds 13,982 Spring 2019 processes (sampling, filtering, isolation, 16S)
and the Zhou ASV tables, but **no lab-measurement bricks** for this campaign.

| Document | Data type | Where the data live | CORAL status |
| --- | --- | --- | --- |
| `Adams Lab/2019_Groundwater_Time_Series_2HNO3_52_Final.xlsm` | ICP-MS metals (combined conc/SD/DL/BEC, ~1000 samples × 52 analytes) | in document | in CORAL (spring2019 batch C1, 2026-10-16) |
| `Chakraborty Lab/C & N analysis_20190801.xlsx`, `Results_Area3.xlsx` | TOC/TN (ppm) by sampling date | in document | in CORAL (batch C1) |
| `Elias Lab/Ferrozine-ENIGMA-2019.xlsx` | Fe(II)/Fe(III) ferrozine, 94 rows | in document | in CORAL (batch C2) |
| `Fields Lab/2019SpringSampling_CellCounts_FieldsLab.xlsx` | Cell counts (66 rows) | in document | in CORAL (batch C2) |
| `Fields Lab/2019SpringSampling_activity_FieldsLab.xlsx` | Per-mL / per-cell activity (ng C/mL/d) | in document | in CORAL (batch C2) |
| `Fields Lab/2019SpringSampling_18O_2H.xlsx` | Water δ18O / δ2H | in document | in CORAL (batch C2) |
| `Fields Lab/Spring2019_FieldSampling_DataCompilation.xlsx` | Cross-lab compilation (Fields, Elias, Chakraborty, Adams, Hazen) with STDEV | in document | not in CORAL (derived) |
| `Hazen Lab/AODC/AODC_Active Sampling 2019_*.xlsx` (3 versions) | AODC counts, 905 rows | in document | in CORAL (batch C1, processed and raw); the 45 micrographs loaded 2026-11-06 (36 mapped by workbook sample number) |
| `Stahl Lab/190618_StableIsotopes_AO_FvN.xlsx` | Ammonia-oxidation stable isotope assays | in document | in CORAL (batch C2) |
| `Hazen Lab/Field Sheets/2019 Spring Master Spreadsheet(-Metadata).xlsx`, `samples shipped.xlsx` | Sample log incl. DO/ORP/cond/temp field readings | in document | samples in CORAL; field readings not confirmed in a brick |
| `Hazen Lab/Rad Protection Group_Isotope activity analysis/` (Analysis Log + pdf) | Radiological activity reports | files in folder (pdf) | not in CORAL |
| `Zhou Lab/16S_sequencing/V190722*.ESV/` + ReadMes, `SpringSampling_SampleInformation_DNAconcentration_Zhou_20190722.xlsx` | ESV tables (cleaned/resampled/copy-number corrected), DNA concentrations | in document (csv) + linked (Dropbox protocol, zhoulab5 server) | ASVs in CORAL (`zhou_lab_100ws_spring19_*`); DNA concentrations not |
| `Arkin Lab/HighThroughput_{pickingsheet,rearrayconsolidate,noreadwells_sanger}.csv`, `Amplicondata_ht1-12/ht1-12_meta.docx`, `16sblast_October21.docx`, `gDNA concentrations_BarkerHall/*.xlsx` | High-throughput isolation plates, Sanger 16S hits, gDNA | in document | isolates (FHT strains) and 16S in CORAL; plate/gDNA metadata not |
| `Manuscript/*.docx`, `Zhou Lab/SOP_discussion/` | Abstracts, SOP discussion | n/a | n/a |
| 102 pdf, 45 xml, 44 jpg, 9 kmz in folder | Field sheets, gel/images, well maps | files in folder | not in CORAL |

### 2019_Summer／Fall_27-Well Survey

| Document | Data type | Where the data live | CORAL status |
| --- | --- | --- | --- |
| `Adams - metals/Adams_Metal_Data_27-Well_GW_1-70-Days_…2021-04-26.xlsx` | ICP-MS metals ppb/uM | in document | in CORAL (`adams_metals_27ws`) |
| `Chakraborty - Anions/Anions_Area {1,2,3}*.csv` | IC anions | in document | in CORAL (`chakraborty_anions_27ws`) |
| `Chakraborty - C and N/*.csv,*.tsv` | DOC/TN/DON/DIC | in document | in CORAL (`chakraborty_c_n_27ws`) |
| `Stahl - isotopes/Isotopes/2020_*_Isotopesanalyses_v*.xlsx` | NO3/NO2/N2O/H2O isotopes | in document | in CORAL (`stahl_stable_isotope_27ws`); the later v3 (Dec 2020, Wankel/Bowman N2O data) may be newer than the import |
| `Hazen - Field Log and TROLL data/27Well_2019_Field_Log.xlsx` (Weather, Bug Traps, Master 3243×162) | Field log, HOBO weather, TROLL readings | in document | in CORAL (`hazen_troll_27ws`); weather sheet in `hazen_hobo_WS1/WS2` |
| `27Well_2019_Sample_Log_Master_Limited.xlsx` | Master sample log (DNA, AODC, metals, HPIC, TOC, isotopes columns) | in document | samples in CORAL; AODC column values not confirmed as a brick |
| `Zhou - 16S sequencing/V210407.ASV, V210408.ASV` + ReadMes (0.2 µm and 8 µm) | ASV tables, 1100 fastq.gz | in document (csv) + files in folder | in CORAL (`zhou_otu_count_27ws`, `zhou_27ws_ESV_16S`, `zhou_lab_27_well_survey_ASV_16S`) |
| `Zhou - 16S sequencing Bug trap samples/` (ReadMe v20210507, `27wellBugtrap_metadata_Zhoulab.xlsx`) | Bug-trap 16S ASV tables, 284 samples | in document (csv) + linked (Dropbox protocol) | in CORAL (`zhou_lab_27ws_bug_trap_2019_ASV_*`, 2026-10-29; 54 traps, not 284) |
| `Fields - PBR/ReadMe_PBR_Sample_16S_v01252022.docx` + tables | Bug Trap Reactor (PBR) 16S | files in folder | in CORAL (`zhou_lab_27ws_bug_trap_reactor_2020_ASV_*`, 2026-10-29) |
| `Hazen - Visual Model/Dixon_Thesis_FINAL.docx`, `Manuscript/*` | Thesis, outlines, FAPROTAX exports from KBase narrative | n/a / derived | n/a |

### 2020_Cone Penetrometer Sampling (CPT)

CORAL holds 110 `CPT*` locations (checked 2026-11-04 against the sync export; the earlier "40" was wrong), 34 CPT sediment samples, 2,629 CPT-campaign
processes and the CPT ASVs inside the combined Zhou brick. The physical and
geochemical CPT data are **not** in CORAL.

| Document | Data type | Where the data live | CORAL status |
| --- | --- | --- | --- |
| `CPT Metadata FINAL/CPT_full_data.xlsx` (Location 115, ProbeData 50,036 rows, SedimentMetadata), `CPT_full_data_adding_columns.xlsx`, `Metadata Read Me.docx` | Fugro probe profiles (tip/sleeve/pore pressure vs depth), bore locations, sediment sample metadata | in document | profiles **loaded** 2026-11-05 from the raw Fugro CSVs (Brick0002160-0002161; the ProbeData sheet duplicates rows); sediment metadata depths under review | in document + linked (Drive) | **not in CORAL (gap)**: ProbeData and Location tables |
| `CPT_Oct2020_Fugro_Data/CPT-*.csv` (and `CPT Plots and Data 10-*-2020/`), pdf plots | Per-sounding raw Fugro exports (94 soundings incl. the restored tree) | in document (csv) | **loaded** 2026-11-05 (hazen_fugro_cpt_profiles/soundings_area3_2020) |
| `2024_0418_Putt's Restored CPT Data…/2020 CPT Fugro/AREA 3/CPT_Fugro_Master_data2020102*.xlsx`, `CPT_Mapped.xlsx`, `CPT_Map.xlsx`, `Y-12 Borings_Lat_Long_All.csv`, `Export01.xlsx`, `RockWorks Sample Import…xlsx` | Daily master sheets, coordinates, RockWorks lithology | in document | partly (locations in CORAL); lithology/stratigraphy not |
| `…/AREA 3/Water Level Master 20201020.xlsx` (+ `Manuscript/…/data_cpt/` copies) | Manual water levels in Area 3 wells and piezometers, Oct 2020 | in document | **loaded** 2026-11-05 (hazen_manual_water_level_area3_cpt_2020; 7 of 81 readings excluded) |
| `…/2020 CPT Fugro/CPT_SED_full_data_0{4162021,5032021}.xlsx`, `Manuscript/Jupyter notebooks/CPT_Sediment_full_data_with_distances.xlsx` | Sediment sample table (33 × 79): coordinates, depth, geochem summary, distances | in document | samples in CORAL; measurements not |
| `AODC 2020 CPT/CPT_sediments_AODC_04062021.xlsx` | AODC on CPT sediments (32 samples, up to 10 fields each; plus 4 micrographs) | in document | **loaded** 2026-11-02 (Brick0002157-0002158, Image0000219-0000222) |
| `Chakraborty CPT DOC data/waterextract_TOC_Northenmethod.xlsx` + README | Water-extractable DOC (30 samples, mean and SD) | in document | **loaded** 2026-11-02 (Brick0002159) |
| `Dataset_Revil_et_al./general_files/Resistivity profiles with coord.xlsx` (+ h5/csv) | Electrical resistivity pseudo-sections P1–P17, October 2011 survey (relative coordinates) | in document | deferred: 2011 survey, needs its own campaign and georeferencing |
| `CPT EM imaging/Readme for CPT imaging.docx` + images | EM images of CPT sediments | files in folder (jpg/tif) | **loaded** 2026-11-06 (11 Image objects, Walian Lab) |
| `Zhou lab 16S sequencing/V211127ASV/` (+ ReadMes v20210422/0530/1127, `CPT_metadata_Zhoulab.xlsx`) | CPT sediment ASVs, iCAMP/NST/neutral-model outputs | in document (csv) + linked (Dropbox) | ASVs in CORAL (combined brick); ecological-model outputs are derived |
| `…/2020 CPT Fugro/Field Samples_Pilot_Spring_27Well_CPTcor.xlsx` | Cross-campaign sample tracking (Pilot, Spring, 27WS, CPT) | in document + linked (Drive ×25, Docs ×4) | samples in CORAL |
| `…/FTP For SSO Installation/SSO Screens.xlsx`, `Y-12 New Wells.xlsx`, `SSO sediment analysis/SSO Sediment Mastersheet.xlsx`, `SSO_SedimentSampleCollection.xlsx` | SSO well screens, survey coordinates, sediment core inventory | in document | well construction in CORAL (`hazen_oak_ridge_well_construction_data_v3`); core inventory: samples in CORAL |
| `…/tracer tests 20220608/` (FTP, field guide, transmissivity test) | 2022 Area 3/Area 1 tracer test plans | n/a | n/a (no result data in Drive) |
| `…/colloidal borescope-March-12-2021/Colloidal Borescope 31221.docx` | Borescope results FW126/127/128 | in document (text) | not in CORAL |
| `Manuscript/cpt paper data/HydroVu_EFPW0{1,2,3}_2022-08-17_Export.htm` | 2022 AquaTROLL exports for EFPW01–03 | in document (htm) | EFPW02/03 in CORAL (`hazen_aquatroll600_EFPW02/03_*`); EFPW01 loaded 2026-11-19 (`hazen_aquatroll600_EFPW01_*`, three bricks) |
| `Manuscript/Jupyter notebooks/…`, `MEETING NOTES 2021/`, `FTP: Field Test Plan/`, `CPT Deliverables list.xlsx`, `Putt Dissertation Chapter 4-5.docx` | Notebooks, meeting notes, plans; ESS-DIVE link to published CPT dataset (doi:10.15485/1868939) | n/a / linked (ESS-DIVE) | n/a |
| `List of Measurements10072020.xlsx`, `CPT measurements*.xlsx`, `Shipping/Samples for shipment_*.xlsx`, `CPT Sediment __ARCHIVED SAMPLES/` | Measurement plan, shipping and archive inventories | in document | samples in CORAL; archive inventory not |

### FRC Well Metadata

| Document | Data type | Where the data live | CORAL status |
| --- | --- | --- | --- |
| `All_Wells_ConstructionData_GoogleEarthTags.xlsx`, `ORNL_Y-12_WellConstruction_GoogleEarthTags.xlsx`, `Oak Ridge well construction data FvN.xlsx`, `FRC_Background_Wells__updated 131108.xlsx`, `bc_select_fmdata.csv` | Well construction, coordinates, screens | in document + linked (OSTI report) | in CORAL (`hazen_oak_ridge_well_construction_data_v3`, locations) |
| `100 Well Survey Original Data/Chandonia Lab/enigma_field_data_hazen_180417.xlsx/.tsv` (also `ENIGMA Public Data/Smith-2015-mBio/`) | 100WS geochemistry (14,664 rows long format) | in document | in CORAL (`hazen_field_100ws`, `hazen_insitu_100ws`, `hazen_insitu_hach_100ws`, `hazen_field_post100ws`) |
| `100 Well Survey Original Data/Alm Lab/{cluster_data,uefpclab_describe,Data dictionary…}.xlsx`, `frc_nonmaip_labdat-1.csv` | Alm-lab 100WS summaries and ORNL lab data dump | in document | derived / historical; not in CORAL |
| `Chain of Custody Sheets/IntegratedGWSampling_AllSheetsandInfo_*.xlsx`, `2019 Spring Master Spreadsheet.xlsx`, `2019 Spring samples shipped.xlsx` | Spring 2019 sampling sheets and chain of custody | in document | samples in CORAL |
| `Core samples/1506_CoreSummary.xlsx`, `Copy of IC Analysis of Core.xlsx`, `Copy of Static Loaded Preprocessed…ORNL+Batch 2.xlsm`, `FW305 Core Depths….xlsx` | 2013–2015 FW305/FW306 core inventory, moisture, Fe(II/III), IC anions, ICP-MS | in document | in CORAL (2026-11-13: `elias_sediment_anions_iron_fw305_core_2013`, `adams_metals_fw305_core_2013`, `chakraborty_sediment_properties_fwb306_2015`) |
| `FRC well sampling locations ENIGMA.xlsx` | Well lists for Area 3, pH manipulation, Istok, SRS experiments | in document | locations in CORAL |
| `Well monitoring and weather data/*_AT600_*.csv`, `*_LT400_*.csv` (27 files, 2018–2020) | AquaTROLL 600 / LevelTROLL 400 logs | in document (csv) | in CORAL (`hazen_aquatroll600_*`, `hazen_leveltroll400_*`) for 26 of 27; `DP06_LT400_20190728_20191206.xlsx` loaded 2026-11-19 (`hazen_leveltroll400_DP06_20190728_20191206`) |
| `Well monitoring and weather data/Area_2_Weather_20180730_20190622.xlsx`, `BGA_Weather_…xlsx`, `old_data/` (49 interim HOBO/TROLL csv) | HOBO weather stations, interim downloads | in document | in CORAL (`hazen_hobo_WS1_20180730_20190622`, `hazen_hobo_WS2_…`); `old_data` superseded |

### FRC Sample Request Logs

| Document | Data type | Where the data live | CORAL status |
| --- | --- | --- | --- |
| `ENIGMA_MasterSampleList_5.21.14_jmc.xlsx` | 2014 master sample list (297 × 271), lat/long, shipping | in document | samples from 2014 campaigns in CORAL (100WS era); not re-checked column by column |
| `ORNL Field Sampling Requirements (Responses).xlsx` | Sample request form responses (488 collected samples) | in document | not in CORAL (request log) |
| `1506_CoreSummary.xlsx` | duplicate of FRC Well Metadata copy | in document | see above |

---

## 2. Subsurface Observatory (SSO) era, 2022–2026

### Hazen SSO Continuous Monitoring

| Document | Data type | Where the data live | CORAL status |
| --- | --- | --- | --- |
| `AQUATROLL DATA/Data Files-Cleaned+Marked/Data Files {START-December 2025, December 2025, March 2026} Downloads/<well>/VuSitu_Log_*.csv/.xlsx` (301 files) | Cleaned AquaTROLL 600 (SZ) and LevelTROLL 500 (VSZ/VZ) logs for all 9 SSO wells, Aug 2024 → Mar 2026 | in document (csv) | in CORAL: every file's log date falls inside a `hazen_aquatroll600_SSO-*` / `hazen_leveltroll500_SSO-*` brick range (283 sensor bricks) |
| `AQUATROLL DATA/Download Zips/` (49 zip, 32 html, csv; `AT600 download_05092023/`, `Level Troll Downloads May 2026/`) | Raw direct downloads | files in folder (zip) | raw of the above; `EFPW03`, `EFPW06` 2022–23 HydroVu in CORAL; direct downloads `EFPW05_09292022…xlsx` loaded 2026-11-19 (`hazen_aquatroll600_EFPW05_20230301_20230509`), `EFPW03_09292022…xlsx` and `EFPW06_011823…csv` loaded 2026-11-24 (`hazen_aquatroll600_EFPW03_20230401_20230509`, `hazen_aquatroll600_EFPW06_20230118_20230509`; these add nitrate); `EFPW01_08022022…csv` holds one reading taken in air (not loaded); May 2026 LevelTROLL zips extend past the last brick (2026-05-04) |
| `README Clean(ed) Aquatroll Files.docx`, `README Direct Troll Downloads.docx` | Documentation | n/a | n/a |

### 2023_SSO_Drilling／Sediment Core

| Document | Data type | Where the data live | CORAL status |
| --- | --- | --- | --- |
| `SSO Sediment Mastersheet.xlsx` (Sheet1 182×27, shipping, RAD) | Core inventory and sample assignment (metals, metabolomics, 16S, 18S) | in document + linked (FedEx) | samples in CORAL (`SSO-U1-C1-00` … 159 SSO sediment samples) |
| `2023-Adams-Metals-sediment/2024-06-29_Adams-Lab_ENIGMA-SSO-Sediment_Metal-Data.xlsm` | ICP-MS metals on sediment extracts (Well Info 171 rows, runs 506×63) | in document | in CORAL (loaded 2026-10-16 from `coral_import/sso_batch_ab_20261009`) |
| `2023-Northen-Metabolomics-sediment/` (`GNPS links….xlsx`, `data note….docx`, `Read Me.docx`, 2 × GNPS task folders with feature tables, `merged_results*.tsv`, mgf) | LC-MS metabolomics (C18 and HILIC) feature tables and GNPS annotations | in document (csv/tsv) + linked (gnps2.org tasks ×6, Google Docs/Drive) | in CORAL (loaded 2026-10-16 from `coral_import/sso_batch_ab_20261009`) |
| `2023-Zhou_16s-sediment/` (ReadMe v20230726b, BarcodeMap, `SSO.Sediment.V230726ASV/`, raw fastq) | SSO sediment 16S ASVs | in document (csv/xlsx) + linked (OU protocol server 129.15.40.254) | in CORAL (`zhou_lab_sso_sediment_ASV_16S/count/taxonomy_v2`) |
| `FTP_SSO Well Installation_20230217.docx` | Field test plan | linked (Smartsheet, enigma.lbl.gov) | n/a |

### 2023_SSO_Initial Well Characterization

| Document | Data type | Where the data live | CORAL status |
| --- | --- | --- | --- |
| `SSO_Initial Well Characterization metadata.xlsx` | Sample metadata, elevations/TOC (39 rows) | in document | in CORAL (batch B1: 28 ports, 56 IWC samples with Sampling processes, loaded 2026-10-16 from `coral_import/sso_batch_ab_20261009`) |
| `2023-Adams-Metals/2024-06-29_Adams-Lab_ENIGMA-SSO-Initial-GW_Metal-Data.xlsm` | ICP-MS metals, initial groundwater | in document | in CORAL (loaded 2026-10-16 from `coral_import/sso_batch_ab_20261009`) |
| `2023-Hazen-AODC/2023-Hazen-AODC_SSO_IWC .xlsx` | AODC counts | in document | in CORAL (loaded 2026-10-16 from `coral_import/sso_batch_ab_20261009`) |
| `FTP_SSO Well Characterization_20230613.docx` | Plan | n/a | n/a |

### 2024_SSO, 2024_SSO_Borescope Characterization

| Document | Data type | Where the data live | CORAL status |
| --- | --- | --- | --- |
| `2024_SSO/DTW_ManualMeasurements_SSO.xlsx` | Manual depth-to-water (ft BGS / BTOC) at 37 ports, 6 surveys 2024-01-31 to 2024-02-28 | in document | in CORAL (`hazen_manual_dtw_sso_2024`) |
| `Borescope Measurements/2024_SSO_Borescope Characterization_Metadata.xlsx`, `2024020*_<well>.docx` (36 `.log` + 36 `.pdf`) | Colloidal borescope flow-vector results (velocity/direction per depth) | in document (docx tables) + files in folder (log/pdf) + linked (Google Doc) | in CORAL (`hazen_colloidal_borescope_flow_vectors_sso_2024` Brick0002164, 39 measurements; `hazen_colloidal_borescope_particle_tracks_sso_2024` Brick0002165, 52,036 tracks; 2026-11-07) |
| `FTP_SSO_2024_Borescope and Monitoring Install.docx` | Plan | linked (HydroVu, Drive) | n/a |

### 2024_SSO_Pump Test

| Document | Data type | Where the data live | CORAL status |
| --- | --- | --- | --- |
| `2024_Pump Test_ Metadata.xlsx` (METADATA 119×24, shipping) | Sample metadata with field measurements | in document + linked (Drive ×9) | in CORAL (`sso_pump_test_2024_environmental_measurements`, 112 rows; samples `20240212-…`) |
| `Adams_Metals/2024-06-29_Adams-Lab_ENIGMA-SSO-Pump-Test_Metal-Data.xlsm` | ICP-MS metals | in document + linked (Google Sheet) | in CORAL (loaded 2026-10-16 from `coral_import/sso_batch_ab_20261009`) |
| `Chakraborty_IC／TOC/20240412_SSO_pumptest_IC_full_w_rawdata.xlsx`, `20240416_TOC_TN_SSO_pumptest_corrected.xlsx`, ReadMe | IC anions (Cl, SO4, NO3), TOC/TN | in document + linked (Google Doc/Drive) | in CORAL (loaded 2026-10-16 from `coral_import/sso_geochemistry_20261009`) |
| `Stahl_Isotopes/20240416_TOC_TN_IC_ISOTOPES_SSO_pumptest.xlsx` | Isotope data (35 rows) plus copies of IC/TOC | in document | in CORAL (loaded 2026-10-16 from `coral_import/sso_geochemistry_20261009`) |
| `Hazen_AODC/AODC_pump test _UTK .xlsx` | AODC counts (30 rows) | in document | in CORAL (loaded 2026-10-16 from `coral_import/sso_batch_ab_20261009`) |
| `Hazen_Field Data/Manual DTW BGS.xlsx` | Manual DTW during pumping (790 readings, 37 ports, 2024-03-13 to 03-29) | in document | in CORAL (`hazen_manual_dtw_sso_pump_test_2024`) |
| `Hazen_TROLL Files/TROLL Files_Raw/<well-zone>_2024-04-16_*.csv` (27 files) + README | AquaTROLL/LevelTROLL logs during the April 2024 pump test | in document (csv) | **not in CORAL (gap)**: SSO sensor bricks begin 2024-09-04 (U1 VSZ) / 2024-10-03 (SZ) / 2024-12-20 (VSZ/VZ) |
| `Zhou_16S/` (ReadMe v20240722, DNA info csv, CleanData, DataAnalysisResults) | Pump-test 16S ASVs | in document (csv) + linked (OU protocol server) | in CORAL (`zhou_lab_sso_pump_test_ASV_*`) |
| `2024 FTP 2024 2.0_PumpTests.docx` | Plan | linked (Drive ×6) | n/a |

### 2024_SSO_Pilot Time Series

| Document | Data type | Where the data live | CORAL status |
| --- | --- | --- | --- |
| `2024_Pilot Time Series_ Metadata.xlsx` (METADATA 255×28, Depth to Water 75×8) | Sample metadata, field readings, DTW | in document + linked (Drive ×9) | in CORAL (`sso_pilot_time_series_2024_environmental_measurements`, 211 rows); DTW sheet not confirmed |
| `Adams_Metals/2024-10-09_…Pilot-Time-Series_Metal-Data(-Final).xlsm` (+ Archive, + copy in Pump Test folder) | ICP-MS metals | in document | in CORAL (loaded 2026-10-16 from `coral_import/sso_batch_ab_20261009`) |
| `Baliga_Ammonia／Nitrite/202111_SSO samples.xlsx` | NH4/NO2 colorimetric assays (550 raw rows) | in document | in CORAL (loaded 2026-10-16 from `coral_import/sso_batch_ab_20261009`) |
| `Chakraborty_Anions/20241220_IC_results_SSO_timeseries.xlsx` | IC anions | in document | in CORAL (loaded 2026-10-16 from `coral_import/sso_geochemistry_20261009`) |
| `Zhou_16S/` (ReadMe 20241029, sample info, DNA conc, Clean/Raw/Resamp) | Time-series 16S ASVs | in document (csv) + linked (Drive, OU server) | in CORAL (`zhou_lab_sso_pilot_time_series_ASV_*`) |
| `FTP_Pilot Time Series.docx` | Plan | linked (Drive ×7) | n/a |

### 2023_2024_2025_One-Off Sampliing

| Document | Data type | Where the data live | CORAL status |
| --- | --- | --- | --- |
| `SSO_Metadata_One Off Sampling.xlsx` (253×42) | One-off sample metadata with field readings | in document + linked (Drive folders ×2, Jira, FedEx) | in CORAL (`oneoff_260609_sample_metadata`, 185 rows) |
| `2023-Murtazina-Hazen-Zhou_ colloids/` (ReadMe 20240916, `Sample.Information.20240916.xlsx`, `SSO.OneOff.DM.V2…/` ASV tables) | Colloid filter-fraction 16S ASVs (11 samples) | in document (csv) | in CORAL (`zhou_lab_sso_oneoff_colloids_2024_ASV_*`) |
| `2024-FTP6-Arkin_Zhou-UpperWellAOA/` (ReadMe, DNA conc, Clean/Raw/Resamp ASV) | Upper-well AOA 16S ASVs (16 samples) | in document (csv) | in CORAL (`zhou_lab_sso_oneoff_ftp6_2024_ASV_*`) |
| `2024-FTP7-Shreve-Field_Zhou-Microcalorimetry/` (ReadMe, DNA conc, ASV tables) | Microcalorimetry sample 16S ASVs (7 samples) | in document (csv) | in CORAL (`zhou_lab_sso_oneoff_ftp7_2024_ASV_*`) |
| 72 fastq.gz + md5 in folder | Raw reads for the three sets | files in folder | not in CORAL |
| `FTP_One-Off Sampling.docx` | Plan | linked (Google Docs) | n/a |

### 2025_SSO_PumpTest2

| Document | Data type | Where the data live | CORAL status |
| --- | --- | --- | --- |
| `2025_PumpTest_Metadata.xlsx` (Sample Metadata 131×30, Field Log, Pump Log 243×6) | Sample metadata, field log, pump log | in document + linked (Google Doc) | in CORAL (`pumptest_2025_field_measurements_v2`; Pump Log sheet loaded 2026-11-19 as `hazen_pump_log_sso_pump_test_2025`) |
| `Fields_activity_cell counts/Fields_CellCounts/2025_PumpTests2_FixedCellCounts_Shreve.xlsx` | Fixed cell counts | in document | in CORAL (`pumptest_2025_fields_cell_counts`) |
| `Hazen - Field Data/TROLL Files - Direct Downloads／Corrected/<well>/VuSitu_Log_2025-08/09-*.xlsx` (31) and `TROLL Files - HydroVu/HydroVu_<well>_2025-09-20_Export.xlsx` (9) | AquaTROLL logs Aug–Sep 2025 | in document | in CORAL (dates fall inside `…_20250819_20251008` bricks) |
| `Hazen - Field Data/Weather Data in Area 3/rain_10-03-25_to_10-30-25…csv` | HOBO rain gauge Oct 2025 | in document | in CORAL (`hazen_hobo_WS3_20250604_20260122`) presumed; rain column not verified |
| `Hazen - Field Data/2025 Pump Test Field Sheets Blank.xlsx` | Blank templates | n/a | n/a |
| `2025 FTP_PumpTests2*.docx` | Plans | linked (Drive, Slides) | n/a |

### 2025_SSO_Tracer Test, 2026_SSO_Tracer Tests

| Document | Data type | Where the data live | CORAL status |
| --- | --- | --- | --- |
| `2026_SSO_Tracer Tests/U2-SZ1 Injection 20260218/*.csv` (13), `M4-SZ1 Injection 20260310/*.csv` (13) | Bromide tracer breakthrough logs (Seametrics TempHion bromide/temperature probe exports per observation zone; ~173k records per probe for U2, ~59k to 69k for M4) | in document (csv) | in CORAL (`hazen_temphion_*`, hydrology 2026-10-20) |
| `M5-VSZ Injection 20260410/` (12 csv + `M5-VSZ_KBrInjection_20260410_Metadata.xlsx`) — **present only in the My Drive copy, see section 6** | Third injection, Apr 9 to May 11, 2026, ~278k records per probe; DTW during injection | in document (csv/xlsx) | in CORAL (`hazen_temphion_SSO-M5_*`, hydrology 2026-10-20) |
| `2026_SSO_Tracer Tests/Simulation_results/test_case/*.h5` (32) | Flow/transport model outputs | files in folder | not in CORAL (model output) |
| `FTP_SSO Tracer Test 2025.docx`, `FTP_SSO Tracer Test 202604 .docx`, `FTP_Tracers.docx` | Plans | linked (Drive, geotechenv.com) | n/a |

### 2025_Green Tag_SSO rad activity, 2025_EnCom_SSO_sediment_M6_pilot

| Document | Data type | Where the data live | CORAL status |
| --- | --- | --- | --- |
| `2025_Green Tag…/RMAL data_250428/*.pdf`, `NRPD_data_membranes/readme.docx` + pdf | Radiological (LSC) activity reports for 1 L water samples and filter stacks | files in folder (pdf) | not in CORAL |
| `2025_EnCom…/README.docx`, `Baliga_metagenomes/M6_Sed_EnCom_all_sample_info.txt`, `Data_analysis/` (1,742 files, 16 GB: assemblies, bins, annotation html/txt) | Metagenomes of M6 VZ sediment enrichment communities | files in folder | **not in CORAL (gap)**; related SSOM6SED 16S metadata under Enrichments (below) |

### SSO Sample Requests

| Document | Data type | Where the data live | CORAL status |
| --- | --- | --- | --- |
| `SSO Sample Request／Metadata／Field Work Sheet.xlsx` | Sample request form responses (7) | in document + linked (Drive) | not in CORAL (request log) |

---

## 3. Enrichment and reactor studies

### Enrichments (Arkin-lab 16S amplicon campaigns, `demulti` pipeline)

| Folder / document | Data type | Where the data live | CORAL status |
| --- | --- | --- | --- |
| `3x5/` (`working_meta_3X5.xlsx`, `ORNL_100_5.new.tax.tsv`, wide tables, Readme) | 3X5 enrichment 16S zOTU counts/taxonomy | in document + linked (Google Docs/Sheets, GitHub demulti) | in CORAL (`3x5_asv_counts/sequences/taxonomy`) |
| `ORRENR/` (`meta_data2_transformed2.xlsx`, `OR_enrich_wide2.csv`, Readme) | ORRENR enrichment 16S | in document | in CORAL (`orrenr_asv_*`) |
| `SSOECT/` (`ISB_Enrichment_meta.xlsx`, `…gDNA_Metafile.xlsx`, `SSOECT_wide_renamed.xlsx`, `Seattle_25.xlsx`, mapping tsv) | SSOECT (Baliga/ISB) enrichment 16S | in document | in CORAL (`ssoect_asv_*`) |
| `SSOISO/` (`SSOISO_meta.xlsx`, `FHT01-6.tax.tsv`, …) | SSOISO isolation-plate 16S | in document | in CORAL (`ssoiso_asv_*`) |
| `SSOSTOR/1/`, `SSOSTOR/2/` (`metadata.xlsx`, `Jen_25_2.tax.xlsx`, mapping) | SSOSTOR storage-experiment 16S | in document | in CORAL (`ssostor1_asv_*`, `ssostor2_asv_*`) |
| `RecycNec/` (`metadata.xlsx`, `Bri_1-2_meta.xlsx`, `Bri_1-2.tax.xlsx/.tsv`, Readme) | RecycNec (Chakraborty/Hasan) enrichment 16S, 195 samples, sequenced after Dec 2025 | in document | **not in CORAL (gap)** |
| `SSOM6SED/` (`SSOM6SED_metadata.xlsx` 289 rows, README; reads duplicated under 2025_EnCom) | M6 sediment enrichment 16S metadata and raw reads | in document + files in folder | **not in CORAL (gap)** |
| `FW106ENR/1,2/Copy of Blank_metadata.xlsx`, `Blank_metadata.xlsx`, `Readme template.docx` | Empty templates | n/a | n/a |
| 288 `.fastq`, 1,344 `.txt` (demulti outputs) | Raw and demultiplexed reads | files in folder | not in CORAL (reads are not bricked) |

### 2022_Discovery_Nitrifying_Community

| Folder / document | Data type | Where the data live | CORAL status |
| --- | --- | --- | --- |
| `Sequencing_Results/16S.V4Primer/{DADA2,UPARSE}/` (Alpha, Beta, Composition, Rarefaction, Treatment csv) | Reactor 16S (V4) ASV/OTU analyses, samples SD1… | in document (csv) | **not in CORAL (gap)** |
| `Sequencing_Results/16S18S/{UNOISE,UPARSE}/` | 16S+18S zOTU tables, sample information (Reactor, Type, Date, Day) | in document (csv) | **not in CORAL (gap)** |
| `Sequencing_Results/Archaeal_amoA/`, `Bacterial_amoA/` (UNOISE/UPARSE × FrameBot) | amoA functional-gene zOTU tables | in document (csv) | **not in CORAL (gap)** |
| 3,610 fastq.gz (10 GB) | Raw reads | files in folder | not in CORAL |

No CORAL campaign or sample names correspond to this reactor study.

---

## 4. Isolate, imaging, PPI and reference collections

### ENIGMA Isolate List and Sequences

| Document | Data type | Where the data live | CORAL status |
| --- | --- | --- | --- |
| `260924_ENIGMA_Isolates.xlsx`, `260225_…`, `old_versions/*` (64 dated versions 2017–2025) | Isolate master list (3,152 × 23) | in document + linked (KBase narrative `ws.41372` objects in older versions) | derived/export from CORAL (isolate bricks `isolate_classification_260205`, `isolation_conditions_251112`, `isolate_availability_260205`, `isolate_publication_260213`, `isolate_16S_sanger_260917`, …) |
| `ENIGMA isolate data exported from CORAL.xlsx` (3,152 × 51), `…legacy spreadsheet format.xlsx`, `ENIGMA sample data exported from CORAL.xlsx`, `ENIGMA samples used for Isolation.xlsx` | CORAL exports | in document + linked (EDR paths `/auto/sahara/namib/.../genome_processing/...` ×60) | derived/export from CORAL |
| `GenomeBatches/GenomeSamples_metadata.xlsx` (Alternate_Sequencing 67×27, Lauren_genome_information 94×8, from_Jen_2022) | Genome sequencing batch metadata | in document + linked (EDR paths ×60, genomics.lbl.gov ×5) | in CORAL (`isolate_sequence_and_quality_arkin_260921`, Genome records); batch/plate metadata not |
| `Metal Resistant Genomes/genome_seq_data_8metals_strains.xlsx` | 17 metal-resistant strains: FastQ paths, TnSeq/BarSeq gDNA, plates | in document | strains and TnSeq fitness in CORAL (`feba_tnseq_fitness_*`); plate metadata not |
| `ENIGMA_Isolate_Sanger_16S_Traces/` (2,159 `.ab1`, `Missing Fasta.xlsx` 159 rows) | Sanger traces | files in folder | sequences in CORAL (`isolate_16S_sanger_260917`); traces not bricked; `Missing Fasta.xlsx` lists 159 isolates without a FASTA |
| 524 `.fna`, 261 `.gbk`, 261 `.sintax` | Genome assemblies and annotations (`Isolate Genome Sequences - obsolete, use kbase instead/`) | files in folder + linked (morgannprice.org strains page, KBase) | genomes in CORAL/KBase; folder marked obsolete |
| `ENIGMA Isolate Submission Checklist (Responses).xlsx` | Submission form responses (15) | in document + linked (Drive ×7) | not in CORAL (form log) |
| `README.txt.docx` | Pointer | linked (KBase `ws.41372.obj.1`) | n/a |

### ENIGMA Public Data

| Document | Data type | Where the data live | CORAL status |
| --- | --- | --- | --- |
| `Public Isolate Data/isolate_table_public_export_230829.tsv`, `isolate_table_samples_public_export_231011.tsv` | Public isolate exports | in document | derived/export from CORAL |
| `Smith-2015-mBio/enigma_field_data_hazen_180417.tsv` | 100WS geochemistry | in document | in CORAL (100WS bricks) |

### ENIGMA_Imaging

| Document | Data type | Where the data live | CORAL status |
| --- | --- | --- | --- |
| `Walian_EM_isolates.xlsx` (List_All 119×28, Ongoing, Experiments), `Walian_EM_isolates_JMC.xlsx` | EM morphology per isolate (shape, size, S-layer, flagella, …) with image links | in document + linked (Google Drive image files ×110) | partly in CORAL (`isolate_image_data_221011_v2`, 94 rows); 25 newer rows and the image files not |
| `Images_Subfolders_Intermediate spreadsheets/Isolate Atlas Listing*.xlsx` | Atlas listing (163 rows) | in document + linked (Google Sheet) | partly (same brick) |
| `Images_Groundwater/<category>/*.tif` (277) | EM images of groundwater cells/viruses by morphotype | files in folder | 51 Spring 2019 / MLSB6 crops **loaded** 2026-11-06 (R11 samples; Peter Walian's stats sheet = Brick0002163); 122 method-trial crops (FW215/FW213 2018, UMB grids) not stored |

### PPI data

| Document | Data type | Where the data live | CORAL status |
| --- | --- | --- | --- |
| `TAP/Supplemental Datasets S1-S2*.xlsx`, `final_list_of_interacting_pairs_tap.txt` | TAP protein-protein interaction strains (1,499) and MS data | in document + linked (MassIVE, PanoramaWeb, Matrix Science) | **not in CORAL (gap)** |
| `Tagless/Dataset S1 MS peptides.xlsx`, `final_list_of_interacting_pairs_tagless.txt` | Tagless PPI MS peptide dataset | in document | **not in CORAL (gap)** |

### ENIGMA Dashboard Source Files, 2018-10-07-Pilot Project Analysis- Arkin

| Document | Data type | Where the data live | CORAL status |
| --- | --- | --- | --- |
| `2022_12_08_df_asvRankMatrix.xlsx` (111,831 × 68) | ASV rank matrix with FAPROTAX traits, correlates, isolate matches | in document | derived from CORAL ASV bricks; not needed |
| `ESVMasterTable.tsv`, `ProcessMasterTable.tsv`, PCA pdfs | 2018 CORAL exports and PCA plots | in document | derived/export from CORAL |

---

## 5. Summary of gaps (candidates for CORAL import)

Ordered roughly by how self-contained the source tables are.

| # | Data | Source document(s) | Campaign in CORAL? | Status (2026-10-30) |
| --- | --- | --- | --- | --- |
| 1 | Spring 2019 lab geochemistry and biology: Adams ICP-MS, Chakraborty C/N, Elias ferrozine, Fields cell counts / activity / δ18O-δ2H, Hazen AODC, Stahl isotopes | `2019_Spring_Integrated Sampling/<Lab>/…` | yes (samples exist) | **loaded** (spring2019 batches C1, C2; synced 2026-10-20) |
| 2 | 2024 SSO Pump Test lab data: Adams metals, Chakraborty IC + TOC/TN, Stahl isotopes, Hazen AODC, manual DTW, April 2024 TROLL logs (27 files) | `2024_SSO_Pump Test/…` | yes (samples exist) | **loaded** except the raw April 2024 TROLL logs (held back: readme says not to use raw) |
| 3 | 2024 SSO Pilot Time Series lab data: Adams metals, Baliga NH4/NO2, Chakraborty IC | `2024_SSO_Pilot Time Series/…` | yes | **loaded** (batch A/B and geochemistry 2024); TOC/TN and 2024-10-14 IC asked of the Chakraborty lab |
| 4 | 2023 SSO sediment: Adams ICP-MS metals; Northen LC-MS metabolomics (GNPS) | `2023_SSO_Drilling／Sediment Core/2023-Adams-…`, `2023-Northen-…` | yes (sediment samples exist) | **loaded** (batch B2) |
| 5 | 2023 SSO Initial Well Characterization: metadata, Adams metals, Hazen AODC | `2023_SSO_Initial Well Characterization/` | no samples found | **loaded** (batch B1, 28 ports) |
| 6 | 2024 manual DTW and 2024 colloidal borescope results | `2024_SSO/DTW_ManualMeasurements_SSO.xlsx`, `2024_SSO_Borescope Characterization/` | locations exist | manual DTW **loaded** (hydrology 2026-10-20); borescope **loaded** (2026-11-07, Brick0002164-0002165) |
| 7 | 2026 bromide tracer breakthrough logs (26 csv) | `2026_SSO_Tracer Tests/` | locations exist | **loaded** (hydrology 2026-10-20, 35 TempHion logs incl. M5-VSZ) |
| 8 | CPT physical data: Fugro probe profiles (50k rows), lithology, water levels, resistivity; CPT sediment AODC and water-extractable DOC | `2020_Cone Penetrometer Sampling/CPT Metadata FINAL/`, `…/AREA 3/`, `AODC 2020 CPT/`, `Chakraborty CPT DOC data/`, `Dataset_Revil_et_al./` | yes (CPT locations/samples) | **loaded** except borescope: probe profiles, soundings and Oct 2020 water levels (2026-11-05), AODC and DOC (2026-11-02); Revil resistivity deferred (2011 survey) |
| 9 | 27-Well bug-trap 16S and Fields PBR 16S | `2019_Summer／Fall_27-Well Survey/Zhou - 16S sequencing Bug trap samples/`, `Fields - PBR/` | yes | **loaded** (27ws bug traps + PBR, 2026-10-29, Brick0002139-0002145) |
| 10 | 2017 EVO Injection 16S zOTUs (71 samples) | `2017 EVO Injection/Zhou - 16S sequencing/` | yes (Memory) | **loaded** (2026-11-11, Brick0002181-0002184, with geochemistry) |
| 11 | 2022 Discovery nitrifying-community reactor amplicons (16S, 18S, amoA) | `2022_Discovery_Nitrifying_Community/Sequencing_Results/` | no | gap (needs campaign) |
| 12 | One-off SSO 16S ASV sets (colloids, FTP6 AOA, FTP7 microcalorimetry) | `2023_2024_2025_One-Off Sampliing/2023-…`, `2024-FTP6-…`, `2024-FTP7-…` | yes (one-off samples exist) | **loaded** (one-off 16S, 2026-10-27) |
| 13 | RecycNec and SSOM6SED enrichment 16S; EnCom M6 metagenomes | `Enrichments/RecycNec/`, `Enrichments/SSOM6SED/`, `2025_EnCom_SSO_sediment_M6_pilot/` | partly (SSO communities exist) | RecycNec waiting on Mingfei Chen (email 2026-10-27); SSOM6SED is the EnCom M6 metagenome study itself, not a separate 16S set (its metadata sheet describes the 288 metagenome samples; the bin-by-sample tables are the abundance data): in progress, held for the assembly/bin naming scheme (asked of Lauren Lui and Alexey Kazakov 2026-12-04) |
| 14 | Pilot core GeoChip and fungal ITS | `FRC_Microarray/…`, `FRC Sequence Data/Zhou Lab/Pilot.ITS…` | yes | **loaded** (2026-11-10, coral_import/corepilot_its_geochip_20261107) |
| 15 | PPI datasets (TAP, tagless) | `PPI data/` | strains exist | gap (separate thread) |
| 16 | Sensor files missing from the troll series: `DP06_LT400_20190728_20191206.xlsx`, `EFPW01_08022022…`, `EFPW05_09292022…`, EFPW01 2022 HydroVu export; LevelTROLL downloads after 2026-05-04 | `FRC Well Metadata/Well monitoring…`, `Hazen SSO Continuous Monitoring/AQUATROLL DATA/Download Zips/` | yes | **loaded** 2026-11-19 (DP06, EFPW01 HydroVu export, EFPW05; `coral_import/monitoring_update_20261117`); LevelTROLL downloads after 2026-05-04 wait for the manual bricks |
| 17 | 2013–2015 FW305/FW306 core geochemistry | `FRC Well Metadata/Core samples/` | yes | **loaded** (2026-11-13, 54 FW305 core samples, Brick0002346-0002348; FWB-306 UGA soil test Brick0002180, 0002185) |
| 18 | Walian EM isolate list rows added after 2022 and the linked image files | `ENIGMA_Imaging/Walian_EM_isolates.xlsx` | yes | gap (separate thread) |
| 19 | 2026 M5-VSZ bromide tracer injection: 12 probe logs (Apr 9 to May 11, 2026) and injection DTW metadata. **Only in the My Drive copy** | `My Drive …/2026_SSO_Tracer Tests/M5-VSZ Injection 20260410/` | locations exist | **loaded** (hydrology 2026-10-20) |
| 20 | Five Plasmidsaurus long-read isolate sequencing runs (Oct 2026) added to the genome batch sheet; two strains (GW821-FHT14H06, EU05-FHT14E09) exist in CORAL, three (GW821-HT13G08, GW821-HT20B11, GW821-FHT1410) do not. **Newer version only in the My Drive copy** | `My Drive …/ENIGMA Isolate List and Sequences/GenomeBatches/GenomeSamples_metadata.xlsx` (2026-10-05) | partly | gap (separate thread; 3 strains not in CORAL) |
| 21 | CPT flow-model inputs: `CPT_full_data_{Location,ProbeData,Sediment}.csv`, Revil resistivity profile interpolations, `Water Level Master 20201020_final4.xlsx` (same source data as item 8, in model-ready form). **Only in the My Drive copy** | `My Drive …/Cone Penetrometer Sampling 2020/Manuscript/Jupyter notebooks/source_overlapping/data_cpt/` | yes | with item 8 |

### Re-review 2026-11-10

Mirror re-scanned (25,654 files; daily refresh). Since 2026-10-07 only 62 files changed outside the duplicate CPT
shortcut: Sampling Mission Control (handled by enigma.sso_staging), the M5-VSZ tracer folder (loaded), isolate exports
written back from CORAL, re-touched copies of loaded files, and one new top-level folder `2026_Timeseries/` holding only
`Fall 2026 Gantt Chart.xlsx` (planning). No new data sets. Remaining candidates, in suggested order: (1) 2017 EVO
injection 16S zOTUs + geochemistry (71 samples, 8 wells, 9 time points; needs a campaign term and Locations FW-216,
GP01, GP03, MLSB3); (2) small hydrology gaps: 2025 pump test Pump Log sheet (242 rows), DP06 LevelTROLL 2019, EFPW01 and
EFPW05 2022 logs, April 2024 pump-test TROLL logs (readme says raw); (3) 2013-2015 FW305/FW306 core geochemistry;
(4) 2022 Discovery nitrifying reactors (16S, 18S, amoA; needs campaign and samples); (5) PPI and EnCom metagenomes
(need a modeling decision). Waiting on people: RecycNec (Mingfei Chen), SSOM6SED (no count table), isolate images.

Not import candidates: planning documents (FTPs, meeting notes, manuscripts),
CORAL exports stored on Drive, raw sequence reads (fastq, ab1), PDFs of
radiological reports and field sheets, and derived analysis outputs
(iCAMP/NST, PCA, dashboards).

---

## 6. Second mirror: My Drive › `DataManagement_ENIGMA/ENIGMA Data`

Checked 2026-10-08:
`/mnt/net/dipa.jmcnet/data/backup/google-drive/my_drive/DataManagement_ENIGMA/ENIGMA Data`
(31,263 files). This is an older copy of the same campaign tree, kept in the
owner's My Drive, with some folders under their pre-migration names
(`27 Well Survey - Summer Fall 2019`, `Integrated Sampling - Spring 2019`,
`Pilot Sediment Campaign`, `Cone Penetrometer Sampling 2020`,
`2023_One-Off Sampliing`). It lacks the team-drive-only folders
`Enrichments`, `ENIGMA_Imaging`, `Hazen SSO Continuous Monitoring` and
`SSO Sample Requests`.

### Comparison method

Every file was matched to the team drive by relative path, then by
basename plus byte size anywhere in the team drive. Google-native documents
(Docs, Sheets, Slides) export with slightly different byte counts on each
mirror, so same-path files whose size differs by under 5 kB with the same
modification date were treated as identical (177 files). The remaining
differences were opened and compared sheet by sheet.

| Category | Files |
| --- | --- |
| Identical path and size | 22,490 |
| Same path, Google-export size drift only | 177 |
| Same path, different content | 10 (listed below) |
| Different path, identical basename and size (renamed folders) | 3,673 |
| **Not present anywhere in the team drive** | **4,913** (listed below) |

### Files that exist only in the My Drive copy — **copy these to the team drive**

| Location in My Drive copy | Contents | Data type | CORAL status |
| --- | --- | --- | --- |
| `2026_SSO_Tracer Tests/M5-VSZ Injection 20260410/` (13 files, 133 MB) | 12 TempHion bromide-probe csv logs (`L7-SZ1`, `L8-SZ1`, `L8-SZ2`, `L9-SZ1`, `L9-SZ2`, `M4-SZ1`, `M5-SZ1`, `M5-SZ2`, `M5-SZ3`, `M5-VSZ`, `M6-SZ1`, `M6-SZ2`, each ~278k records, 2026-04-09 to 2026-05-11) and `M5-VSZ_KBrInjection_20260410_Metadata.xlsx` (depth to water in M5-VSZ and M5-SZ3 every minute during the 0.5 L/min injection). Note: `M5-SZ2_20260511.csv` is byte-identical to `M5-SZ1_20260511.csv` (sensor name M5-SZ1 inside), so the M5-SZ2 log appears to be missing. | Tracer breakthrough time series; in document | **not in CORAL (gap 19)**. The team drive holds only the U2-SZ1 and M4-SZ1 injections. |
| `2026_Timeseries/Fall 2026 Gantt Chart.xlsx` (30 MB, 2026-10-07) | Fall 2026 time-series planning workbook: `Schedule` (Sept to Dec 2026 Gantt: AquaTROLL calibration, Picarro install, sampling timepoints), `Assays` (21 assays × timepoints × 18 wells: 16S and MAG 0.1/8 µm filters, pH, metals, …, responsible person, PI, shipments), `Sample Metadata` (template with one example row `20261006-U1-SZ1-Metals` and ~10,000 placeholder rows). | Campaign plan and sample-ID template; no measurements yet | n/a now; will become the sample metadata source for the Fall 2026 time series. Not in team drive. |
| `Cone Penetrometer Sampling 2020/Manuscript/Jupyter notebooks/source_overlapping/` (412 files) | `data_cpt/`: `CPT_full_data_Location.csv` (108 bores), `CPT_full_data_ProbeData.csv` (50,035 rows), `CPT_full_data_Sediment.csv` (32 samples with moisture and pH), four `Revil_Fig-9_P{1..4}_…kernel=30.tsv` resistivity interpolations, `Water Level Master 20201020_final4.xlsx`, `cpt_raw/` (daily Fugro exports); `data_rwpt/` (random-walk particle-tracking domain, velocity ensemble, 398 snapshot `.npy`); `8.rwpt_results_shekhar.ipynb`, `cpt_utils.py`. | Model-ready CPT tables (in document) plus model outputs | CPT tables: **not in CORAL (gap 8 / 21)**; RWPT outputs: derived |
| `Cone Penetrometer Sampling 2020/Manuscript/cpt paper data/` (new items: 4 notebooks, `MAD_cpt.py`, 2 `.dill` states, `sub_pflotran_initial/` with 300 PFLOTRAN run files and `sub_data/` 4,140 `.h5`, ~54 GB) | PFLOTRAN Richards-flow / nitrate-transport ensemble for Area 3 (`reference.in`, `run_N.in/.h5/.out`), tracer location outputs, MCMC/MAD calibration notebooks | Model inputs and outputs | derived; not a CORAL candidate, but only copy of the calibration ensemble |
| `Cone Penetrometer Sampling 2020/Manuscript/Conference abstracts/Abstract_AGU2026_{Bayesian,Connection}_Im et al.docx` | Two AGU 2026 abstracts (Bayesian CPT inversion; RWPT as a neutral model of microbial connectivity) | n/a | n/a |

### Same path, newer or different content in the My Drive copy

| File | Difference | CORAL status |
| --- | --- | --- |
| `ENIGMA Isolate List and Sequences/GenomeBatches/GenomeSamples_metadata.xlsx` (My Drive 2026-10-05 vs team 2025-12-11) | `Alternate_Sequencing` gains five Plasmidsaurus long-read runs (`GW821-HT13G08`, `GW821-HT20B11`, `GW821-FHT14H06`, `EU05-FHT14E09`, `GW821-FHT1410`; reads under `/usr2/people/kuehl/Plasmidsaurus/2026100…`); `information` gains three note rows. **Copy to team drive.** | Two of the five strains are CORAL strains; three are not; none of the five runs are in `isolate_sequence_and_quality_arkin_260921` (gap 20) |
| `2023_2024_2025_One-Off Sampliing/SSO_Metadata_One Off Sampling.xlsx` and `2023_One-Off Sampliing/…` (2026-02-16 vs team 2025-12-08) | Three added rows: `20260216-M5-SZ3-UF-Activity1`, `-Activity2`, `-Count`. | already in CORAL as samples (`20260216-M5-SZ3-UF-ACTIVITY1` …); team drive copy is stale |
| `2025_SSO_PumpTest2/Hazen - Field Data/TROLL Files - HydroVu/HydroVu_U2_2025-09-20_04-00-00_Export.xlsx` | Same header and rows; formatting only | in CORAL |
| `2023_SSO_Drilling／Sediment Core/SSO Sediment Mastersheet.xlsx`, `…/SSO.Sediment.16S.BarcodeMapping-MiSeq20230714.20230818.xlsx`, `2023_SSO_Initial Well Characterization/2023-Adams-Metals/…Metal-Data.xlsm`, `Cone Penetrometer Sampling 2020/CPT Metadata FINAL/CPT_full_data*.xlsx`, `MEETING NOTES 2021/CPT MEETING NOTES INDEX.xlsx` | Same sheets and non-empty row counts; size/mtime differ only | as in sections 1 and 2 |
| `FRC Well Metadata/All_Wells_ConstructionData_GoogleEarthTags.xlsx`, `ENIGMA Isolate List and Sequences/ENIGMA isolate data exported from CORAL*.xlsx`, `ENIGMA samples used for Isolation.xlsx`, `2019_Summer／Fall_27-Well Survey/Stahl - isotopes/Isotopes/README.txt` | **Team drive copy is newer** (2026-07 to 2026-09); My Drive copy is stale | in CORAL / exports |

### Sync performed 2026-10-09 (Google Drive connector, server-side copies)

The legacy-only and newer legacy files above were copied into the team drive
`3. Data_ENIGMA` with the Drive connector; the stale team copies they replace
were moved to the trash (recoverable), not deleted.

| Action | Files |
| --- | --- |
| New folder `2026_SSO_Tracer Tests/M5-VSZ Injection 20260410/` | 12 bromide-probe csv logs and `M5-VSZ_KBrInjection_20260410_Metadata.xlsx` copied (13 files) |
| New folder `2026_Timeseries/` | `Fall 2026 Gantt Chart.xlsx` copied |
| Replaced (legacy copy in, team copy trashed) | `2023_SSO_Initial Well Characterization/2023-Adams-Metals/2024-06-29_Adams-Lab_ENIGMA-SSO-Initial-GW_Metal-Data.xlsm` (2026-03-27 version); `ENIGMA Isolate List and Sequences/GenomeBatches/GenomeSamples_metadata` (now the live Google Sheet, replacing the 2025-12 xlsx export); `2023_2024_2025_One-Off Sampliing/SSO_Metadata_One Off Sampling.xlsx` and `FTP_One-Off Sampling.docx`; `2025_SSO_PumpTest2/2025 FTP_PumpTests2_v2.docx`; `2025_SSO_PumpTest2/Hazen - Field Data/TROLL Files - HydroVu/HydroVu_U2_2025-09-20_04-00-00_Export.xlsx`; `MEETING NOTES 2021/CPT MEETING NOTES INDEX.xlsx`; `Highlights - Blank Form (2023).docx`; `SSO.Sediment.16S.BarcodeMapping-MiSeq20230714.20230818.xlsx` (three team folders); `Working document for CPT paper` and `CPT_full_data` and `SSO Sediment Mastersheet` (now Google Docs/Sheets, replacing docx/xlsx exports) |
| Left alone | Isolate lists (231127/260109/260218), FTP docs and the sampling flowchart already on the team drive; `FTP_SSO Tracer Test 2025` (team 2026 folder copy current); Fields 2025 raw data (identical bytes); the 4,976-file CPT model tree (`source_overlapping/`, `cpt paper data/`), which is left for an rclone copy because of its size |

The NFS mirror will show these changes after the next `rclone copy` refresh.

Everything else in the My Drive copy is a byte-identical or export-drift
duplicate of the team drive.

---

## 7. Sources beyond the Drive (surveyed 2026-12-03/04)

Nothing here has been imported or changed; this is a catalog. "In CORAL" for KBase objects was judged by object name
(reads, assemblies, genomes only), so renamed copies can show as unmatched.

### 7a. KBase: the ENIGMA organization (115 narratives) and the main narrative's links

Full per-narrative table: `data_catalog/kbase_enigma_narratives.tsv` (116 rows: owner, date, object types, matched and
unmatched counts). 77 narratives are JMC's isolate pipeline (reads processing, assembly, annotation, classification
batches) and are in CORAL; 58 narratives hold nothing new. Not in CORAL:

| Narrative (workspace) | Owner, date | Content | Status |
| --- | --- | --- | --- |
| 15 "MG Assembly" narratives of the 2017 core pilot: `GW271-2017-03-29` (106152), `FW115-24_2017-04-05` (106693), `FW106_2017-04-05` (106666), 12 EB106 sediment segments (106649-106664, 106786-106789) | Dylan Chivian, 2022-02 | per sample: reads, 2-74 assemblies, 5-20 BinnedContigs sets, bins extracted as genomes (1-73) | **not in CORAL (gap)**; belongs with the metagenome assembly/bin work; not yet compared with Lauren Lui's `AA_WF_*` co-assemblies |
| ENIGMA: 2017 Core Sediment Campaign - EB271 - Reads Lib Taxa (105972) | Dylan Chivian, 2022-02 | 76 read sets, 513 assemblies, 140 AnnotatedMetagenomeAssembly, 817 genomes, 31 trees | **not in CORAL (gap)** |
| ENIGMA public isolates from Kothari et al 2021 (63776) | JMC, 2021-11 | 261 read sets, 261 assemblies, 261 genomes | no name match in CORAL; check against isolate genomes before calling it a gap |
| ENIGMA Single Cell Genomes (SAGs) (54590) | Dylan Chivian, 2020-06 | 22 single-cell assemblies and genomes | **not in CORAL (gap)**; no SAG type in CORAL |
| ENIGMA Mercury Mystery Plasmids (30804); ENIGMA plasmidome - contaminated samples (39471) | JMC, 2018-2019 | 30+9 read sets, 30+4 assemblies, 31+2 genomes (plasmid uptake isolates; FW104/FW106 groundwater plasmidomes) | **not in CORAL (gap)**; files also on ipa (`mercury/`) |
| ENIGMA BioEMAC Campaign - Isolate Interaction Project - Pseudomonas (15184) | Adam Arkin, 2016-05 | 107 genomes, 1 FBA model, tree | not in CORAL |
| Brief Analysis of Desulfovibrio sp. FW101B (16397) | Adam Arkin, 2016-08 | 101 genomes, 2 pangenomes, FBA model | not in CORAL; mostly reference genomes (not verified) |
| ENIGMA: Functional Analysis of Burkholderiales Order (107821), of Xanthomondales Order (107722) | Dylan Chivian, 2022-02 | 52 assemblies, ~115 unmatched genomes, 60 FeatureSets, trees | analysis sets; partly ENIGMA isolates |
| Rhodanobacter Genomes - Old or in process assemblies (55043); Latest Assemblies (57606) | Lauren Lui, 2020-2021 | 23+5 assemblies, 22+6 genomes not matched | older versions; latest partly in CORAL |
| Complete Genome of ORR Isolate Bacillus cereus CPT56D-587-MTF (105874) | Jennifer Goff, 2022-05 | 1 assembly, 1 genome, FBA model | not in CORAL |
| EcoFAB isolate genomes (58039) | Elisha Wood-Charlson, 2020-03 | 9 assemblies, 9 genomes, 9 FBA models | not in CORAL |
| GW247 - Nov 2019 (71249) | Gina Wilpiszeski, 2020-09 | 3 read sets (Intrasporangium calvum C5 still present in GW247) | not in CORAL |
| Spatiotemporal bug traps / filters (29349; linked from the main narrative, not in the org) | Anna Zelaya, 2018-03 | 2 pooled amplicon read sets (FW301/FW303/FW305 background groundwater filters; surrogate sediment) | not in CORAL; reads and barcode sheet also on ipa (`spatiotemporal/`) |
| ENIGMA FW-306 Core-Sediment Campaign (28841) | JMC | 7 read sets (in CORAL), 1 assembly (not) | assembly not in CORAL |
| ENIGMA raw 16S Amplicon Sequences from 100 Well Survey (26834) | JMC | 5 pooled raw read sets | not in CORAL (raw pooled runs) |
| 100 Well Survey / Core Pilot / 27 Well Survey / Spring 2019 Sample Set Analysis (109136, 109141, 109278, 109280); public 100WS data (39386); core pilot OTU vs metabolites (39605) | Adam Arkin, JMC | AmpliconMatrix, ChemicalAbundanceMatrix, AttributeMapping, SampleSet | derived from data already in CORAL |
| ENIGMA latest high quality genomes (210497) | JMC, 2025-06 | 1,055 assemblies and 970 genomes unmatched by name | almost certainly existing isolate genomes under other object names; not a gap |

Also in CORAL but incomplete: the 134 read sets of "ENIGMA metagenomic sequence data from Arkin Lab" (48549) have no
process linking them to samples or communities.

### 7b. `~/data/enigma` on ipa (`/data/h/jmc/data/enigma`, 1.9 TB outside `metagenomics/`)

Per-folder table: `data_catalog/ipa_data_enigma_folders.tsv`. Mostly working copies of loaded data (`27-well`,
`spring19`, `sso`, `cpt`, `asv`, `growth`, `isolate`, `clearinghouse/sample_data` = the CORAL import staging area,
`merged`, `core-pilot`, `adams`). Not working copies:

| Folder | Size | Content | Status |
| --- | --- | --- | --- |
| `metagenomics/assemblies/` | 753 GB | Torben Nielsen's 2019 MetaSPAdes assemblies, MetaBAT2 bins, annotation and read mappings for 18 groundwater samples (16 in CORAL with stale links; FW303 and HL1M-N not in CORAL) | move to the EDR planned; held for the naming scheme |
| `metagenomics/from_lauren/FW106_bins.tgz` | 0.4 GB | Lauren Lui's April 2019 re-binning of FW106, FW106-02, FW106-10 (same assemblies, contigs >= 1,000 bp) and bins of three 2017 pilot co-assemblies (`AA_WF_A-C-Q`, `AA_WF_B-O`, `AA_WF_D-U`) | **not in CORAL (gap)**; co-assembly contigs asked of Lauren Lui 2026-12-04 and again 2026-12-11. Provenance: packaged by Lauren 2025-02-05 for the KBase CDM hackathon's FW106 pilot; the hackathon notes (Drive doc "Goals for CDM Hackathons", 2025-02-07) record it as `shared/alexey_enigma_drop - 106 bins - GTDB output, .fna` on the KBase Sequoia server; copied to ipa 2025-02-06 |
| `metagenomics/reads/` | 843 GB | raw 2018 sequencing runs | not compared with the EDR raw reads |
| `mercury/` | 291 GB | Ankita Kothari's plasmid work: plasmid-uptake isolate reads and assemblies (sets 1-3), FW104/FW106 plasmidome contigs (circular and non-circular), comparisons | **not in CORAL (gap)**; = KBase 30804, 39471 |
| `gi/` | 203 GB | RB-TnSeq runs 2013-2020 (pool counts, mapping tables; wild type and JW710 runs) | probably covered by fitprivate; not compared run by run |
| `SEEDfitness/` | 28 GB | Max Shatsky's 2015-16 fitness-by-SEED-subsystem analysis | derived analysis |
| `spatiotemporal/` | 1.4 GB | FW301/FW303/FW305 filter and surrogate-sediment amplicon reads with barcode sheet | **not in CORAL (gap)**; = KBase 29349 |
| `field/` | 41 MB | sample master lists 2012-14; 2019 exports of the legacy FRC database (`frc_nonmaip_labdat.csv`, `frc_nonmanip_fld.csv`, `bc_select_fmdata.csv`) | legacy FRC lab/field data not compared with CORAL |
| `ppi/` | 4.1 GB | Butland and tagless interaction lists; yeast cross-species analysis | overlaps gap 15 (PPI) |
| `kbase/colombos`, `sefma/`, `metals/unknown_contigs/` | 1.4 GB | COLOMBOS expression compendia; a TF-target table; ten 2014 contig files | reference data or fragments |

### 7c. Lakehouse: `enigma.genome_depot_enigma` (Alexey Kazakov's genome depot backend)

33 tables: 3,110 genomes (2,925 isolate genomes, 185 metagenome-assembled genomes from 21 samples), 623,343 contigs,
16.6 M genes and functional annotation. MAGs are named `<sample code>_bin.<n>`; 155 carry NCBI accessions from
BioProject PRJNA514088 (University of Oklahoma, IDBA-UD assemblies, 2019) and 30 cite Wu et al. 2023 (FW306 sediment).
These MAGs are a different assembly and binning from Torben Nielsen's and Lauren Lui's (verified for FW106), and are
**not in CORAL**. The Oklahoma assemblies themselves have not been located.

### 7c-2. Metagenome checks, 2026-12-09

- **Lauren Lui's co-assembly codes decoded** (`~/data/enigma/metagenomics/reads/all_renamed/shotgun_reads_mapping_table.tsv` on ipa maps
  every sequencing library code to its CORAL Reads name): all three are FW106 groundwater of 2017-04-05. `AA_WF_A-C-Q` = the 0.2 um
  filter (F02), Fields-lab extraction (libraries A, C, Q); `AA_WF_B-O` = the F01 filter, Fields-lab extraction (B, O); `AA_WF_D-U` = the
  F02 filter, Arkin-lab extraction (D, U). `HL1G`-`HL1N` are the eight EB271 sediment libraries of the 2018-06-05 test run (so the
  finished bins `HL1H_bin_57` and `HL1M-N_bin_14` come from EB271-03-01 and EB271-02-03).
- **Raw reads on ipa vs the EDR** (`metagenomics/reads/`, 660 fastq.gz, 843 GB, compared by file size): 582 files have a same-size
  copy under `shotgun_metagenomics/`. Not in the EDR: 24 undetermined-barcode files (31 GB); the raw files of test-run libraries
  HL1A-HL1F (six libraries absent from the mapping table, about 1 GB each) and trimmed copies of HL1G-HL1N; the two negative
  controls and two blanks; and `AA-S-9-T` (6.9 GB, not in the mapping table). No ENIGMA sample's reads are missing from the EDR.
  `AA-S-9-T` is not a metagenome: Lauren Lui's sheet "Arkin Metagenomics Data Description and Locations" (row 156) lists it as
  `ET163`, an isolate of Kelly Wetmore's from a separate project that shared the 2018-11-06 lane. `AA-S-9-O` (EB106-05-05) is
  absent because its library failed. The HL1A-HL1F test-run libraries are not wanted (user, 2026-12-11).
- **KBase does not hold Lauren's co-assemblies.** Dylan Chivian's narrative 106666 has one metaSPAdes assembly of the same reads as
  `AA_WF_D-U` (9,230 contigs >= 2,000 bp, 74.5 Mb, from trimmed reads). Only 185 of the 5,255 contigs in Lauren's D-U bins (1.0 of
  62.6 Mb) are identical to a KBase contig, and the longest contigs differ (1,120,275 vs 1,524,032 bp): a different assembly.
- **Still missing** (candidates for Torben Nielsen's directory): the contigs of the three FW106 co-assemblies; any assemblies of the
  GW271 (8 libraries) and FW115-24 (7) water filters and of the EB106/EB271 sediment libraries (110), for which we have no assembly
  or bins outside KBase.

### 7d. Candidates added by this survey

| # | Data | Source | Depends on |
| --- | --- | --- | --- |
| 22 | Torben Nielsen's and Lauren Lui's metagenome assemblies and bin sets (EDR move, CORAL links, second bin sets) | ipa `metagenomics/`; KBase none | naming scheme (Lauren, Alexey); Lauren's access to `/usr2/people/torben/ENIGMA_metagenomes` |
| 23 | 2017 core pilot metagenome assemblies and bins in KBase (15 MG Assembly narratives, EB271 narrative) | KBase, Dylan Chivian | naming scheme; comparison with item 22 |
| 24 | Oklahoma MAGs (155) and Wu et al. 2023 FW306 MAGs (30) | lakehouse genome depot; NCBI PRJNA514088 | naming scheme |
| 25 | Plasmidome and plasmid-uptake data (Kothari) | ipa `mercury/`; KBase 30804, 39471 | modeling decision (plasmids) |
| 26 | Spatiotemporal filters and bug traps FW301/FW303/FW305 (Zelaya, 2018) | ipa `spatiotemporal/`; KBase 29349 | demultiplexing with the barcode sheet |
| 27 | Legacy FRC database exports (2019) | ipa `field/` | comparison with CORAL |
| 28 | Single-cell genomes (22 SAGs) | KBase 54590 | modeling decision |
| 29 | EcoFAB synthetic community genomes; GW247 Nov 2019 reads; Bacillus cereus CPT56D-587-MTF genome; FW306 2016 assembly | KBase 58039, 71249, 105874, 28841 | small; fit existing types |
| 30 | Kothari et al. 2021 public isolates (261) | KBase 63776 | check against existing isolate genomes first |
| 31 | 134 Arkin-lab metagenome read sets: link to samples and communities | CORAL (records exist); Lauren Lui's "Arkin Metagenomics Data Description and Locations" sheet | none |

---

## 8. Published ENIGMA papers with supplementary or deposited data (surveyed 2026-12-04)

Source: https://enigma.lbl.gov/publications/ (385 entries, about 375 unique papers, 2012-2026). Tables:
`data_catalog/enigma_publications.tsv` (every entry with DOI, PMID, PMCID) and
`data_catalog/enigma_publications_with_data.tsv` (219 papers with data: category, what the data is, where it is,
samples or organisms, and whether the data statement was seen or inferred from the abstract).

Limits of this survey: no supplementary file was opened and no accession was checked against its repository. 186 rows
were read from full text; 33 are "abstract only" because the publisher blocked automated access (ACS, Wiley, Elsevier,
OUP, Science). About 156 papers were set aside from title or abstract as reviews, software or non-site work without a
data check. Nothing has been compared with CORAL yet.

| Category | Papers | Examples |
| --- | ---: | --- |
| Field geochemistry | 10 | Thorgersen 2015 (Mo and 25 metals, 80 wells); He 2018 (GeoChip, 69 wells, Table S1 geochemistry); Moon 2020; Thorgersen 2023 (EB106/EB271 sequential extraction); Hunt 2024 (N2O); Michael 2024 (two EVO injections) |
| Field hydrology | 4 | Paradis 2017, 2018 (push-pull tests, FW218-FW230); Putt 2022 (CPT hydrology) |
| Field 16S / amplicon | 13 | Smith 2015 (100 well survey); Ning 2024 (100WS, >200 variables, KBase 145709); Goff 2022 (CPT sediment, KBase DOI); Zelaya 2019 (FW301/303/305 time series) |
| Field metagenomes | 16 | Tian 2020 and Fan 2025 (12 groundwater metagenomes, PRJNA513876; bins PRJNA514088); Wu 2023 (FW306 core, PRJNA962994); Goff 2024 and Lui 2025 (2017 pilot sediment and groundwater, PRJNA1001011); Kothari 2019, 2021 (plasmidomes, phages); Hemme 2015 (FW106, FW301) |
| Enrichments and reactors | 16 | Christensen 2018 and Wilpiszeski 2020 (in-field bioreactors, FW305/GW706); Wu 2018, 2020 (FW305 enrichments); Justice 2018; Carlson 2020; Finley 2025 (necromass); Flinkstrom 2025; Hu 2026 |
| Isolate genomes | 26 | Chen 2024 (16 Rhodanobacter); Gushgari-Doyle 2022 (7 Arthrobacter); Goff 2024 (Castellaniella); genome announcements |
| Isolate phenotype / growth | 20 | Carlson 2018 (inhibition by ~80 ions); Thorgersen 2019 |
| Fitness (RB-TnSeq) | 40 | Price 2018; Thorgersen 2021, 2024 (MT58); Trotter 2023 (DvH); Biggs 2024 |
| Transcriptomics / proteomics / metabolomics | 37 | Carr 2025 (FW510-R12 + GW101-3H11 synthetic community) |
| Protein interaction / structure | 10 | Shatsky 2016 (DvH interactome, MassIVE) |
| Method or software, other | 27 | |

### Second pass, 2026-12-07: supplementary files opened and scored

The first pass read what papers say about their data. The second opened the files (working area
`/scratch/jmc/enigma_si_survey`, not in the repository): supplementary archives from Europe PMC for 268 of the 273
papers with PMC full text; figshare-hosted files (ACS, Taylor & Francis) for 28 papers without; Elsevier files for 8
field papers (names read from the article pages in the user's browser, files from Elsevier's public file server);
Springer Nature files for 2. 174 papers have table-like files; 1,010 structured tables from 106 papers were opened and
each scored for Oak Ridge well codes, CORAL strain names and CORAL sample names.

Tables: `data_catalog/enigma_publications_si_tables.tsv` (1,401 rows: one per sheet, Word table or PDF text block,
with header, size and identifier counts), `enigma_publications_repository_links.tsv` (3,528 links from NCBI, Europe PMC
and DataCite for 328 papers), `enigma_publications_osti.tsv` (112 papers without PMC text: OSTI record, manuscript,
accessions), `enigma_publications_browser_notes.tsv` (what the article pages list).

Strongest tables (site or isolate identifiers):

| Paper | Table | Size | Identifiers |
| --- | --- | --- | --- |
| Tian 2020, Microbiome | Table S1 | 104 x 9 | 96 wells, 103 CORAL sample names |
| Hemme 2016, mBio | Table S1 | 109 x 4 | 98 wells |
| Ning 2024, Nat Microbiol | source data (12 xlsx) | up to 7,012 x 76; 96 x 197 | 91 wells; also KBase 145709 |
| He 2018, mBio | Table S1 | 73 x 11 | 65 wells |
| Kothari 2021, mSystems | Table S2 | 1,000 x 26 | 261 CORAL strains, 23 wells |
| Carlson 2018, ISME J | Table S6 | 208 x 42 | 193 CORAL strains |
| Carim 2021, ISME J | Table S21 | 133 x 6 | 117 CORAL strains |
| de Raad 2022 | Table 1 | 1,000 x 22 | 109 CORAL strains |
| Kothari 2019, mSystems | Table S1 | 59 x 9 | 54 CORAL strains |
| Goff 2024, ISME Commun | sequencing metadata | 61 x 8 | 17 wells, 24 CORAL sample names |
| Jenkins 2017 | Table 3 | 200 x 130 | 32 CORAL strains |
| Michael 2024, Water Res | 2 xlsx | | FW215, FW216, GP01, GP03 (EVO injections); SRA PRJNA1084851 |
| Hunt 2024, ES&T | SI pdf | 13 pages | 6 wells, 19 CORAL sample names (N2O flux, isotopes) |

Limits: PDF tables are searched for identifiers, not parsed; "well in CORAL" matching is by code only and CORAL names
ported wells differently (FW-602-26), so the counts mean "about the site", not "missing from CORAL"; three Wiley files
(Deng 2016, Ge 2018, Hunt 2022) were read about but not fetched; two bioRxiv preprints, Putt 2022 and 53 non-field
papers without PMC text were not pursued; 5 PMC papers returned server errors. Not yet compared with CORAL's bricks.

Third pass, 2026-12-07 (user's browser session, with downloads allowed): Wiley supplementary files for 11 papers
(20 files), bioRxiv for 6 preprints, 4 more Elsevier papers and 9 Nature/Springer papers; all rescored into
`enigma_publications_si_tables.tsv`. None of these adds field-site tables beyond those listed above (Deng 2016 has
Tables S1-S2 for the EVO injection). Not visited: two Science papers, Metallomics, Microbiology, FEMS Microbiology
Ecology, one Research Square preprint, and about 30 reviews, chapters and protocols.

Data held only by people (found through this survey): Putt 2022 (Front. Environ. Sci., CPT effects on shallow
hydrogeology) rests on Level TROLL 400 logs and a geochemistry logger in the Area 3 monitoring wells (FW024, FW103,
FW106, FW112, FW115, FW126-FW128) for October-November 2020. The paper has no supplementary files; the logs are not
on the Drive, in the EDR or in CORAL (monitoring bricks for those wells end in January 2020).

Compared against CORAL, 2026-12-07 (sync-20261125-134831, 834 current bricks):

| Paper | Table | Result |
|---|---|---|
| Carlson 2018 (ISME J, 10.1038/s41396-018-0328-1) | S6: growth relative to control for 194 isolates under 17 conditions, with inhibition calls | **new**; all 194 isolates are CORAL Strains; no inhibition brick exists |
| Carlson 2018 | S5: IC50 with 95% CI for 80 inorganic compounds x 11 strain/medium conditions (FW104-10B01, FW300-N2E2); S3 gives compound CAS numbers | **new** |
| Carlson 2018 | S1: 100 Well Survey ion concentrations and genus abundances (214 samples) | derivable from Brick0000010 and the 100WS OTU bricks |
| Ning 2024 (Nat Microbiol, 10.1038/s41564-023-01573-x) | per-sample stress index (MSI), iChao1, Shannon, assembly-process importance for 93 100WS samples | derived analysis of data already in CORAL; sample IDs match CORAL Samples; optional |
| Hunt 2024 (ES&T, 10.1021/acs.est.3c07972) | supplement is one PDF: well/adapter characteristics, measurement schedule, metagenome statistics | N2O and CO2 flux values are in figures only; flux data not in CORAL; held by the Stahl lab |
| Chakraborty 2026 preprint (10.21203/rs.3.rs-11225303/v1) | necromass exometabolomics for B. subtilis 168 and FW104-10B01; sorption to FW306 sediment | **new** |

Candidate row added to section 7d: **32** = published supplementary data not otherwise held (to be prioritized;
start with the field geochemistry, hydrology, amplicon and enrichment papers whose data is not already in CORAL).

---

## 9. Import priority list across all sources (2026-12-07)

Covers the team Drive (section 5), the My Drive copy (section 6), ipa and KBase (section 7) and published
supplementary data (section 8). Per-table results of the publication comparison: `data_catalog/enigma_publications_vs_coral.tsv`.
"New" means no current CORAL brick of that kind was found by name or description (834 bricks, sync-20261125-134831);
values were not compared.

### A. Ready to build now (nobody to ask, fits existing types)

| Rank | Data | Source | Size | Notes |
|---|---|---|---|---|
| A1 | Isolate inhibition by metals, nitrate and pH; IC50s for 80 inorganic compounds | Carlson 2018, Tables S5, S6 | 194 isolates x 17 conditions; 80 x 11 | all isolates are CORAL Strains |
| A2 | Link the 134 Arkin-lab metagenome read sets to samples and communities | CORAL records + Lauren Lui's description sheet (item 31) | 134 Reads | no new data; repairs provenance |
| A3 | Mercury resistance of isolates | Kothari 2019, Tables S1-S3 | 54 isolates | goes with ipa `mercury/` (item 25) |
| A4 | Tailocin sensitivity of isolates | Carim 2021, Table S21 | 117 isolates | |
| A5 | Growth in defined media (NLDM, soil defined media) | de Raad 2022; Jenkins 2017 | 109 and about 30 isolates | growth parameters first; curves and exometabolites second |
| A6 | Small items: Rhodanobacter growth by pH (Goff 2024); EcoFAB genomes, GW247 reads, B. cereus CPT56D genome, FW306 2016 assembly (item 29) | published SI; KBase | small | |
| A7 | Legacy FRC database exports (2019) | ipa `field/` (item 27) | 41 MB | compare with CORAL first; may hold pre-2015 field and lab data |
| A8 | 2009 EVO injection geochemistry, if Michael 2024 mmc5 adds it | Michael 2024 | 44 rows | check against Brick0002181 first |

### B. Needs a modelling decision

| Rank | Data | Source | Decision |
|---|---|---|---|
| B1 | Necromass exometabolomics and sediment sorption | Chakraborty 2026 preprint (Research Square) | treatments and sorbents as conditions; preprint status |
| B2 | Necromass-amended enrichments: metabolites, pH (16S at NCBI) | Finley 2025 | samples and communities for the enrichments |
| B3 | Nitrate-respiring enrichments on 94 carbon sources | Carlson 2020, Tables S1-S4 | community and condition records |
| B4 | Growth yields on carbon-source mixtures | Perry 2026 preprint | 45 of 76 strains are not ENIGMA isolates |
| B5 | Plasmids, plasmidomes, viral sequences, mobile elements | ipa `mercury/`, KBase 30804/39471/63776 (items 25, 30); Kothari 2019/2021; Goff 2024 | how to represent plasmids and viral contigs |
| B6 | Spatiotemporal filters and bug traps FW301/FW303/FW305 | ipa `spatiotemporal/`, KBase 29349 (item 26); Zelaya 2019 | demultiplex with the barcode sheet |
| B7 | PPI datasets; single-cell genomes | Drive `PPI data/`, ipa `ppi/` (item 15); KBase 54590 (item 28) | new data types |
| B8 | Ning 2024 per-sample stress and assembly statistics | published source data | whether derived analyses belong in CORAL |

### C. Waiting on people

| Data | Waiting on |
|---|---|
| EnCom M6 metagenomes; Torben's and Lauren's assemblies and bins; KBase 2017 pilot assemblies; Oklahoma and Wu 2023 MAGs (items 13, 22-24; Tian 2020 bins) | naming scheme (Lauren Lui, Alexey Kazakov; emailed 2026-12-04); Lauren's access to Torben's directory |
| RecycNec enrichment 16S (item 13) | Mingfei Chen |
| 2022 Discovery nitrifying reactors (item 11) | Kris Hunt (chemistry) |
| 2024 pilot TOC/TN and one IC run | Chakraborty lab |
| CPT47 depths | Jinwoo Im |
| Manual monitoring bricks after May 2026 | Fall 2026 campaign downloads |
| Walian EM images; three unsequenced-strain records (items 18, 20) | separate threads |

### D. Published but not obtainable from supplementary files

Hunt 2024 N2O/CO2 flux (Stahl lab); He 2018 100 Well Survey GeoChip matrix (Zhou lab); Putt 2022 Level TROLL logs
(not to be requested); in-field bioreactor chemistry (King 2017, Christensen 2018: PDF only); core-pilot sediment
tables in PDFs (Moon 2020, Thorgersen 2023, Ge 2018: low priority, transcription needed).

### Not candidates

Fitness (RB-TnSeq) papers: covered by the Fitness Browser and `enigma.fitprivate`. Model-organism transcriptomics,
proteomics and structures (Desulfovibrio, Methanococcus, Halobacterium, E. coli phage): outside CORAL's current scope.
Derived tables of data already in CORAL (Smith 2015, Thorgersen 2015, Hemme 2016, Fan 2025, Carlson 2018 Table S1).


## 10. Header-based review of every sheet (2026-12-22)

Sections 1-9 were built by reading folders and, in December, by matching numbers against CORAL. Both missed data:
later sheets of workbooks whose first sheet was loaded, compilations filed under another topic, and data stored in
other units. This section replaces that as the basis for the gap list.

Method: `drive_audit/04_headers.py` recorded the header rows of every sheet, Word table, delimited file and archive
member in five copies of the Drive (the `3. Data_ENIGMA` mirror, the six other team-drive folders, and "Shared
with me": 28,927 files, 63,645 sheets; 44,671 after removing copies). Folders that are not ENIGMA field or lab data
were set aside (34,321 sheets: `KBase Project`, `Deutschbauer_Lab_Documents`, `Sampling Mission Control`, reports,
proposals, meetings, other projects). Of the 10,350 in-scope sheets, 1,754 with measurement-like headers or numbers
absent from CORAL were grouped into 1,059 distinct tables, and each header was read and classified (what, lab,
campaign, units, kind, CORAL status, priority): 22 high, 56 medium, 530 low, 451 none. The high and several medium
items were then checked in the files. The 78 high and medium rows are in
`data_catalog/drive_header_review_20261222_high_medium.tsv`; the full table stays outside the repository
(`/scratch/jmc/drive_audit/dipa_results/review/all_reviewed.tsv`) because the low and none rows include paths of
personal and administrative documents.

**Not reviewed yet (to do):** 504 files in formats not read (`.doc`, `.rtf`, HTML, damaged zips), all PDFs, HDF5,
21 Word files whose download is disabled; the 34,321 sheets set aside by folder; the 8,596 in-scope sheets whose
headers did not look like measurements; and the 56 medium and 530 low rows, which rest on the first-pass reading
of headers cut to 600 characters.

### Priority list for loading

A. Confirmed gaps: primary measurements on samples CORAL has.

| # | Data | Source (sheet) | Notes |
| --- | --- | --- | --- |
| 1 | Core pilot total-digest metals, EB106 and EB271, about 55 isotopes, mean and SD per segment, mg/kg | `Campaigns_ENIGMA/2017 Field Sampling/Core Data/Metals_Adams/2018_ENIGMA_Total_Soil_Final_Charts.xlsm` (`EB106 Avg`, `EB106 SD`, `EB271 Avg`, `EB271 SD`, core-to-log depth sheets); "Shared with me" only | Adams lab workbook dated 2018-05-15. Equals the SI table's `Element (mg/kg)` for 336 of 392 checked values; uranium differs. `Arkin Prep (Kara)/…Total_Metals_mg_kg.txt` are reformatted copies; `Microwave Digestion Core Metals…xlsx` may be an earlier run |
| 2 | Core pilot soil-water anions, organic acids and cations (18 analytes) | `Borehole 106_32717/EB106-upload.xlsx`, `Borehole 271_32017/EB271-HPLC-updated 170718.xlsx`; also `XRFAll-in-one.xlsx` sheets `…Soil water chemistry-cell` | lab and units to confirm from the sheets' footnotes; the XRF sheets of the same workbook are loaded |
| 3 | CPT sediment geochemistry: moisture, pH, anions, 53 metals | `CPT Metadata FINAL/CPT_full_data.xlsx` (`SedimentMetadata`) | compilation; lab originals not found; load after the CPT depth corrections |
| 4 | 27 Well Survey field log: cell counts, DO % saturation, depth to water, purge and sampling times | `Hazen - Field Log and TROLL data/27Well_2019_Field_Log.xlsx` (`Master`); a 162-column copy is in the CPT folder | `hazen_troll_27ws` holds only the eight TROLL variables |
| 5 | 2019 daily weather summaries and daily rain, 2019-05-01 to 2019-12-30 | same workbook (`Weather Data`) | CORAL's station data stop 2019-07-23; rain is a separate gauge (labelled Y-12 tower) |
| 6 | Spring 2019 anions and organic acids, with SD | `Fields Lab/Spring2019_FieldSampling_DataCompilation.xlsx` (`Measurement`, `STDEV`) | compilation; the Hazen block; organic acids in uM |
| 7 | 27 Well Survey nitrous oxide: concentration, d15N, d18O, site preference | `Stahl - isotopes/…Isotopesanalyses_v3.xlsx` (`Nitrous oxide`; `Total data` has 153 rows against 107 loaded) | `stahl_stable_isotope_27ws` has nitrate, nitrite and water only |
| 8 | SSO manual depth to water: September 2023 onward; pilot time series before/after sampling (56 readings); KBr injection April 2026 | `SSO_DTW_2023.xlsx`, `SSO_manual_DTW_2023.xlsx`; `2024_Pilot Time Series_ Metadata.xlsx` (`Depth to Water`); `M5-VSZ_KBrInjection_20260410_Metadata.xlsx` (`DTW During Injection`) | no samples: Location-keyed is right here |
| 9 | Small core pilot tables: image-based porosity (23 rows, Walian); sulfate consumption per segment (two labs); silver-wire sulfide assay | `Image-based porosity.xlsx`; `Sulfate Disap and Ag Wire Assays_ELM_102017.xlsx` | |

B. To examine before deciding: FW106 borehole flowmeter profile; FW306 boring log (lithology); GenomeSPOT trait
predictions per isolate genome; compiled ASV counts with 1,315 sample columns (HTP isolation paper); a weather
station file with 59,771 rows against 36,886 loaded; Stahl pump-test summary sheet; core pilot untargeted
metabolomics tables; necromass metabolomics supplement; acetylene-block summary whose numbers differ from the brick;
"Pilot Study Data Compilation" (221 and 273 columns).

C. Queued by the user: historical Oak Ridge site records (`frc_nonmaip_labdat.csv`, `frc_nonmanip_fld.csv`,
`bc_select_fmdata.csv`, `uefpclab_describe.xlsx`).

Checked and not gaps: Adams 100 Well Survey nitrate and nitrite (in `adams_metals_100ws`); the conductivity,
temperature, DO, ORP and nitrate columns of the SSO pilot and pump-test metadata sheets (empty in the source);
the EB271 sequential-extraction workbook (loaded; CORAL holds the values to one decimal because the brick was built
from rounded CSV exports).
