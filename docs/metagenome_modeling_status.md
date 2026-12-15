# Metagenome Modelling: Status (as of 2026-12-11)

The convention is `skills/coral-data-modeling/references/domains/metagenomes.md`
(linked as `docs/metagenome_naming_convention.md`). This file is project state:
what has been decided for specific data, how existing objects map onto the
convention, and what is open. Nothing has been renamed, moved or registered yet.

## Decisions about specific data

- **`T_water` is excluded entirely.** It was a co-assembly of all water samples
  that proved too contaminated. Its assemblies, bins and derived genomes
  (CORAL has `T_water_bin_312_finished`) are not registered, moved or named.
- KBase bins: Dylan Chivian's "HQ" bins are MAGs; "MQ" bins are not.
- Whole-assembly gene calls (Torben Nielsen's Prodigal calls, KBase
  AnnotatedMetagenomeAssembly objects) are kept as files only.
- CheckM and GTDB-Tk are rerun on all bins as for genomes; originators'
  results are kept.

## 2017 water samples (FW106, FW115-24, GW271): what the campaign records show

- CORAL has eleven Samples per well and date (aliquots, each from its own Sampling process), no Community, and
  Reads with no producing process. The only reads-to-sample link is the EDR table
  `raw_sequencing_archive_files/scripts/metadata_arkin_2018.tsv` (Fields-lab libraries on aliquot `-11`,
  Arkin-lab libraries on aliquot `-2`); confirmed correct by the user 2026-12-15.
- The campaign's measurement list (Drive sheet "2_2017_0112_ENIGMA_List of Measurements", linked from the draft
  field test plan "Sediment Nitrate Sulfate Campaign Phase I Field Test Plan") explains the two aliquots:
  item 12/13, DNA and RNA for 16S (Zhou, sharing with Fields): 5 L of groundwater "onto 0.2um filter, capture 0.2um
  flowthrough onto 0.1um filter"; item 23, "Metagenomics, enrichments, interspecific interactions" (Arkin): 2 L
  unfiltered. So the 0.1 um fraction is what passed the 0.2 um filter, filtered on site, and the Arkin-lab water
  was shipped unfiltered and filtered at LBNL (matching "Onsite" and "LBNL" in Lauren Lui's README).
- Needed in CORAL: a Community per aliquot and fraction, with the filter step and a sequencing process to the Reads.

## Existing data under the convention

| Today | Under the convention |
| --- | --- |
| Torben Nielsen's `FW106.contigs` (2019; 0.2 um fraction of FW106-06-09-14) | `FW106-06-09-14-F02.a1` |
| His bin `FW106_bin_11` (MetaBAT2, contigs >= 2,500 bp) | `FW106-06-09-14-F02.a1.bset1.bin11` |
| Lauren Lui's re-binning of the same contigs (>= 1,000 bp), `bin.11` | `FW106-06-09-14-F02.a1.bset2.bin11` |
| `FW106-02`, `FW106-10`; `FW301-02`, `FW301-10` | `FW106-061015-F02.a1`, `FW106-061015-F10.a1`; `FW301-061015-F02.a1`, `FW301-061015-F10.a1` |
| `AA_WF_D-U` (FW106 2017, Arkin-lab sample, 0.2 um) | `FW106-04-05-17-2-F02.a1`; Dylan Chivian's KBase assembly of the same reads `.a2` |
| `AA_WF_A-C-Q`, `AA_WF_B-O` (FW106 2017, Fields-lab sample, 0.2 and 0.1 um) | `FW106-04-05-17-11-F02.a1`, `FW106-04-05-17-11-F01.a1` |
| `AA_WF_G-H-W`, `AA_WF_E-F-T` (FW115-24 2017) | `FW115-24-04-05-17-2-F02.a1`, `FW115-24-04-05-17-11-F02.a1` |
| `HL1M-N`, `HL1H` (EB271 sediment, June 2018 test run) | `EB271-02-03.a<n>`, `EB271-03-01.a<n>` |
| Finished genome `FW602_bin_15_finished` (sequence matches the bin now called `FW602_bin_55`) | MAG `FW602-26-06-10-14-F02.mag1`, genome `.mag1.1` |
| EnCom M6: NLDM, SGW and combined Flye assemblies; 41 anvi'o bins | `SSOM6SED-NLDM.a1`, `SSOM6SED-SGW.a1`, `SSOM6SED.a1` (made from the other two); `SSOM6SED.a1.bset1.bin1` ... `bin41`; no MAGs until someone promotes bins |

The fraction of each single-fraction sample above was first taken from CORAL's
community names; confirm each against the owner's records (open point 1)
before anything is registered.

## Open points

1. Decided (user, 2026-12-11): for these metagenome datasets, **assume the
   provenance now in CORAL is wrong**. Build the new records from the source
   evidence (the data owners' own records such as Lauren Lui's archive README
   and library sheet, KBase narratives, file contents). Existing CORAL static
   objects and processes for them are deprecated or updated in place later,
   in one pass, once a significant amount of the data has been processed; do
   not patch them one at a time, and do not use them to settle a question.
   A disagreement between CORAL and a source is listed for that pass.
   Disagreements found so far: the reads of sample FW106-06-09-14 are recorded
   in CORAL as sequenced from both the 0.2 um and 10 um filter communities,
   while the owner's README gives 0.2 um only (so the assembly stays
   `FW106-06-09-14-F02.a1`); Refine Bin Process0011430 names the wrong source
   bin for `FW602_bin_15_finished`.
2. The new "Promote Bin" process term.
3. The 134 Arkin-lab metagenome read sets in CORAL have no producing process
   and their 2017 water filters have no Community records; both are needed
   before assemblies can be linked.
4. Who decides promotion for each bin set (EnCom: the 41 bins; Torben's 623).
5. A pore size that does not fit two digits unambiguously (a 1.0 um filter
   would collide with `F10`).
6. Scheduling `run_all.sh` for these areas on niya and the dipa-to-niya sync.
7. Still to obtain from Lauren Lui: the assembly contigs of the three FW106
   2017-04-05 co-assemblies whose bins we hold (`AA_WF_A-C-Q`, `AA_WF_B-O`,
   `AA_WF_D-U`). Checked 2026-12-11: no KBase workspace holds them. Nothing
   else is requested: her other re-binnings are not needed unless she offers
   them, GW271 and FW115-24 are taken from KBase (narratives 106152, 54707),
   and test runs are not imported.
8. Approach (user, 2026-12-11): import the data we hold, KBase-released
   metagenomes first; ask a lab member only for data needed to import
   something we already hold.
