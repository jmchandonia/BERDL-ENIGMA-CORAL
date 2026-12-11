# Metagenome Assemblies, Bins and MAGs: Naming and Modelling Convention

Status (2026-12-11): the object chain and names were agreed by John-Marc
Chandonia with Lauren Lui and Alexey Kazakov (whiteboard, 2026-12-09) and
refined with John-Marc on 2026-12-11. The EDR layout, manifest rows and helper
scripts were worked out with John-Marc on 2026-12-11. Nothing has been renamed,
moved or registered yet. Section 8 lists what is still open.

## 1. Object chain

```
Location -> Sample -> Community -> Reads -> Reads        already modelled; unchanged
                                              |
                                           Assembly      = contigs
                                              |
                                             Bin         = one or more of that assembly's contigs
                                              |  refine bin / promote bin
                                           Assembly      = "MAG"
                                              |
                                            Genome       = assembly with gene calls
```

- Location through Reads (raw reads, then processed reads) already exist in
  the EDR and keep their names and layout.
- An **assembly** is a set of contigs. It is made from reads, or from other
  assemblies (for example Flye's subassembly mode merging two assemblies).
- A **bin** is a subset of one assembly's contigs.
- A **MAG** is an assembly made from a bin, by one of two processes:
  - **Refine Bin**: assumed to change the contigs (reassembly, circularising,
    trimming, removing contamination);
  - **Promote Bin**: the bin's contigs are taken unchanged.
- **Not every bin is a MAG.** Promotion is a deliberate decision by someone
  that a bin is good enough. Low-quality or short bins are never promoted and
  are not called MAGs in ENIGMA, even though some outside conventions call
  every bin a MAG. Where bins carry quality tags, high quality (HQ) means MAG
  and medium quality (MQ) means not a MAG.
- In CORAL an assembly plus gene calls is a **genome**. A MAG with gene calls
  is a genome, versioned like isolate genomes.
- Gene calls on a whole metagenome assembly are kept as files beside the
  assembly; they are not registered as a genome.
- **`T_water` is excluded entirely.** It was a co-assembly of all water samples
  that proved too contaminated. Its assemblies, bins and derived genomes are
  not registered, moved or named.

## 2. Names

| Object | Name | Example |
| --- | --- | --- |
| Assembly | `<source>.a<n>` | `FW106-06-09-14-F02.a1` |
| Bin set | `<source>.a<n>.bset<m>` | `FW106-06-09-14-F02.a1.bset1` |
| Bin | `<source>.a<n>.bset<m>.bin<k>` | `FW106-06-09-14-F02.a1.bset1.bin11` |
| MAG (assembly) | `<source>.mag<j>` | `FW106-06-09-14-F02.mag1` |
| MAG genome | `<source>.mag<j>.<v>` | `FW106-06-09-14-F02.mag1.1` |

### The source

`<source>` is a compact name with no spaces for what was sequenced. It is a
sample-like name, never a sequencing-library code (not `AA_WF_A-C-Q`, not
`HL1M-N`).

- **A sample with size fractions** (water collected on filters): the sample
  name plus the fraction, `<sample>-F<pore>`. The fraction is part of the name
  whenever the assembly used one fraction only, including when only one
  fraction of that sample was ever sequenced.
  - `F01` = 0.1 um filter, `F02` = 0.2 um filter, `F10` = 10 um filter.
    (`F01` and `F02` are defined in the KBase narrative "ENIGMA metagenomic
    sequence data from Arkin Lab".)
- **Fractions pooled in one assembly**: the sample name alone. `X-F02` pooled
  with `X-F10` is `X`.
- **A sample with no fractions** (sediment): the sample name.
- **Replicate libraries of one community** pooled together are simply that
  community; replicate, DNA amount and sequencing date are not in the name.
- **Enrichments**: an assembly of one enrichment sample is named for that
  sample; a pool of a campaign's enrichments is named for the campaign
  (`SSOM6SED`); a pool by condition adds the one or two conditions that define
  it (`SSOM6SED-NLDM`, `SSOM6SED-SGW`). If no short meaningful name exists,
  discuss it; do not invent a code.
- What exactly was pooled is recorded in the process inputs, not in the name.

### The numbers

- **`a<n>`**: assemblies of one source, numbered 1, 2, 3 in the order they are
  registered; within one batch, by library date and then library name, so the
  order is reproducible. A different assembler, parameter set, read subset,
  library, or a length-filtered version of another assembly each get a number.
- **`bset<m>`**: bin sets of one assembly, in order. Re-binning the same
  contigs (another tool, another minimum contig length) is a new bin set, not
  a new assembly. A filtered subset of an existing bin set (for example "high
  quality bins") is not a bin set; it is a promotion list.
- **`bin<k>`**: the number the binning tool gave the bin, without padding
  (`Bin.001`, `Bin_1`, `bin.1` are all `bin1`). If the tool's labels are not
  numbers, number them in the tool's listing order and keep the label as an
  attribute. Bin numbers are unique only within a bin set.
- **`mag<j>`**: MAGs of one source, numbered in the order they are promoted.
  The name does not carry the assembly, bin set or bin; that lineage is the
  Refine Bin or Promote Bin process.
- **`.<v>`**: gene-call version of the MAG, from 1, as for isolate genomes
  (`<strain>.1`, `<strain>.2`).

Earlier names (`FW106_bin_11`, `FW602_bin_15_finished`, a tool's `bin.11`,
library codes) and public accessions are kept as searchable attributes.

## 3. Files in the EDR

Existing and unchanged: `shotgun_metagenomics/<sample>/reads/<technology>/`
and `enrichments/<campaign>/reads/<technology>/`.

New, in a folder named as for isolates:

```
shotgun_metagenomics/<source>/assembliesAndAnnotations/     one folder per source
enrichments/<campaign>/assembliesAndAnnotations/            one folder per campaign, many sources inside

  <source>.a1/
    <source>.a1_contigs.fasta.gz
    whole-assembly gene calls and per-contig coverage, where they exist (files only)
    <source>.a1.bset1/
      <source>.a1.bset1.bins.tsv               generated index: bin, contig
      original/                                what the originator delivered (logs, CheckM,
                                               GTDB-Tk, anvi'o databases and summaries)
      <source>.a1.bset1.bin11/
        <source>.a1.bset1.bin11_contigs.fasta
        checkm2/, gtdbtk/, summaries           written by the area's scripts, as for genomes
  <source>.mag1.1/
    <source>.mag1_contigs.fasta
    gene calls (version 1), then the same script outputs
  <source>.mag1.2/                             a later gene-call version of the same MAG
```

- Every bin has its own folder and contigs file, as raw bins are stored
  everywhere else (one FASTA per bin from MetaBAT2, a folder per bin from
  anvi'o) and as the genome scripts expect. `bins.tsv` is a generated index
  that supplies CORAL's contig lists.
- Read mappings (BAM files) and assembler intermediates are not stored.
- A pooled source has no `reads/` of its own; its reads are named in the
  manifest.
- New files are written on dipa (`/data/edr`) and synced to niya, never
  overwriting a file changed on niya.

## 4. Manifest

Same six columns as now (ID, Date, Data Type, File Name, Method, Inputs).

| Data Type | One row per | File Name | Inputs |
| --- | --- | --- | --- |
| Reads | read file | as now | as now |
| Assembly | assembly; MAG assembly | the contigs file | the reads or assemblies used; for a MAG, the bin's contigs file and "refined" or "promoted" |
| Bin | bin | the bin's contigs file | the assembly's contigs file |
| Genome | MAG genome version | the gene-call file | the MAG's contigs file |

- ID is the source. Date is when the object was made, not when it was copied.
- Method is the registration script that placed the file. Tools and settings
  belong in the CORAL protocol.
- Inputs carry the provenance: every CORAL process in the chain can be
  generated from a manifest row. Data from KBase is cited as
  `KBase: <workspace>/<object>/<version>`, as for isolates.

## 5. Helper scripts

In each area's `scripts/`, run in order by that area's `run_all.sh`, each
doing only what is missing:

| Script | Does |
| --- | --- |
| `count_reads.pl` | read count beside each read file (exists) |
| `assembly_stats.pl` | contig count, total length, N50 per assembly |
| `check_bin_set.pl` | every binned contig is in the assembly and in one bin only; writes `bins.tsv` and per-bin sizes |
| `check_mag.pl` | compares a MAG with the bin it claims to come from: identical (promoted), changed (refined), or no shared sequence (wrong bin) |
| `check_manifest.pl` | files exist, primary files are listed, names fit the convention, Inputs resolve |
| genome scripts | gene and contig counts, CheckM2, GTDB-Tk and the rest of the isolate set, run on bins and MAGs. CheckM2 and GTDB-Tk are run once per bin set as a batch and the results split into the bin folders |
| `withdraw.pl` | moves withdrawn data to the `_withdrawn` area (exists) |

Separate from these: one registration script per batch brought in (it is the
manifest's Method), and the builder in this repository that reads the manifest
and writes the CORAL records and processes.

Bin quality and taxonomy are always rerun with the same tools and versions as
for genomes, so they are comparable across bin sets; the originator's results
are kept under `original/`.

## 6. CORAL and the Lakehouse

| From | Process | To | Notes |
| --- | --- | --- | --- |
| Reads or Assemblies | Metagenome Assembly | Assembly `<source>.a<n>` | no strain; link is the EDR contigs file |
| Assembly | Binning | Bins of one bin set | one process per bin set; Bin = name, assembly, contig list |
| Bin | Refine Bin | Assembly `<source>.mag<j>` | contigs may differ |
| Bin | Promote Bin *(new process type)* | Assembly `<source>.mag<j>` | contigs identical |
| Assembly (MAG) | Genome Annotation | Genome `<source>.mag<j>.<v>` | one per gene-call version |

- There is no bin-set object type. A bin set is the name component, the EDR
  folder, and the Binning process (person, date, protocol with tool and
  parameters).
- Bin quality and taxonomy go in bricks with a bin dimension.
- A process's person is whoever did that step.
- Each filter fraction sequenced is a Community of its Sample; reads are
  produced from the Community by a sequencing process.
- Lakehouse: no new tables. Rows of `sdt_assembly`, `sdt_bin`, `sdt_genome`;
  the chain through `sys_process_input` and `sys_process_output`. Names are
  the join keys, and the systematic names make lineage readable: a bin's name
  begins with its assembly's name, a MAG genome's with its MAG's.

## 7. Data from KBase

- A KBase "BinnedContigs" object is a bin set, unless it is a filtered subset
  of another (then it is a promotion list).
- KBase stores an extracted bin as an "Assembly". Register it as a bin. It is a
  MAG only where the owner selected it (an "HQ" set); "MQ" bins are not MAGs.
- An annotated extracted bin that is a MAG becomes `<source>.mag<j>.1`.
- Several per-library assemblies of one sample are `.a1`, `.a2` ... of that
  source.
- A length-filtered assembly (for example contigs >= 2,000 bp) is its own
  assembly; where the unfiltered one is held, it is derived from it.
- "AnnotatedMetagenomeAssembly" objects are whole-assembly gene calls: files.

## 8. Existing data under the convention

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

The fraction of each single-fraction sample above is taken from CORAL's
community names and must be confirmed per sample before anything is renamed.

## 9. Open points

1. Whether existing CORAL names are corrected in place, and where the old
   names are recorded.
2. The new "Promote Bin" process term.
3. The 134 Arkin-lab metagenome read sets in CORAL have no producing process
   and their 2017 water filters have no Community records; both are needed
   before assemblies can be linked.
4. Who decides promotion for each bin set (EnCom: the 41 bins; Torben's 623).
5. A pore size that does not fit two digits unambiguously (a 1.0 um filter
   would collide with `F10`).
6. Scheduling `run_all.sh` for these areas on niya and the dipa-to-niya sync.
7. Still to obtain: contigs of the three FW106 2017 co-assemblies; Lauren's
   bin sets for the 2019 samples; whether GW271 was assembled.
