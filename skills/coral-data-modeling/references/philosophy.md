# The CORAL Paradigm

Source: Novichkov PS, Chandonia JM, Arkin AP. "CORAL: A framework for rigorous
self-validated data modeling and integrative, reproducible data analysis."
GigaScience 11 (2022), giac089. In the repository under `docs/coral_paper/`:
the article and supplement as PDF, and markdown conversions `giac089.md`
(article) and `supinfo.md` (supplement). This file summarises the ideas the modelling
rules rest on; section names in parentheses point into the paper.

## The problem it solves

A fully specified schema makes data interoperable and reusable but is slow and
costly to change. Free-form files are cheap but become undocumented "data
islands". CORAL keeps the rigour and removes most of the schema cost with two
design principles.

## Principle 1: a small static core, everything else dynamic

("Static and dynamic data types")

- **Static core types** are the few object types fundamental to the project
  (for ENIGMA: Location, Sample, Community, Taxon, OTU, Reads, Assembly, Bin,
  Genome, Gene, Strain, Condition, Protocol, Image, TnSeq and DubSeq
  libraries). They are defined in advance, change rarely, and form the
  backbone. Roughly a tenth of all data types.
- **Dynamic types** are defined by whoever has the data, on the fly: a simple
  mathematical structure plus formal context. CORAL implements the
  N-dimensional array. One dataset of a dynamic type is a **data brick**.

Consequence for modelling: do not ask for a new static type because a dataset
is unfamiliar. Ask first whether it is measurements *on* core objects (a
brick), a new *instance* of a core object, or a *step* between objects (a
process). A new core type is justified only when many datasets need to point at
the same new kind of thing.

## Principle 2: all data are linked by provenance

("Data provenance")

Every object must link to a core object, directly or through another dynamic
object that does. Static and dynamic objects form a directed graph whose edges
are the **processes** by which one object was derived from another. A brick
that cannot be traced to a sample, strain, location or similar is not finished.

Consequence: provenance is modelled as processes between objects, not as text
in a description. One real step, one process.

## The vocabulary: microtypes and contextons

("Microtypes and self-validated contextons", "Details of microtype structure",
"Details of contextons", "Compound contextons")

- A **microtype** is an atomic concept that fits in one scalar: a gene name, a
  carbon source, an optical density, a pH. It has a name that is an ontology
  term, a definition (without units), one scalar type, permitted units, an
  optional validator, and optional synonyms. The set of microtypes plus the
  ontologies they draw values from is the *language* of an instance.
- A **contexton** is an instantiated microtype: microtype + value(s) + unit.
  Because the microtype carries its own validator and unit list, a contexton
  can be validated on its own, wherever it is used.
- Values should be ontology terms or references to objects wherever possible,
  not free text. Units must be ontology terms.
- A **compound contexton** expresses a concept that needs more than one
  microtype: a *primary* contexton names the main property (concentration) and
  further contextons modify it (the molecule is nitrate; the series is
  technical replicates). See `microtypes-and-contextons.md`.

Consequence: describing data is choosing from a limited, defined vocabulary.
The limitation is the point. It removes synonyms and spelling variants and
makes data searchable by concept.

## Where context goes in a brick

("Dynamic types")

Contextons are required in three places:

1. **The whole array** (scalar contextons): data category, name, and anything
   constant for the dataset (instrument, campaign, method).
2. **Each dimension** (1-dimensional contextons): what varies along the axis.
   These are normally the independent variables. Each dimension needs at least
   one *informative* contexton; a free-text comment alone does not document a
   dimension.
3. **The values** (N-dimensional contextons): what was measured and in what
   unit. These are the dependent variables. Several value sets with different
   microtypes and units may share the same dimensions.

Shape follows experimental design: a full factorial design usually gets one
dimension per independent variable; a sparse set of conditions is better as
one dimension with several contextons describing each point. Nulls are
allowed and mean "no value".

## FAIR, concretely

Findable through ontology labels and links; Accessible through permanent
identifiers for every object, microtype and term; Interoperable and Reusable
because context is formal, validated and complete. Community-standard
ontologies are preferred over local ones so that other systems can read the
result.

## The paper's supplement

The supplementary information (`docs/coral_paper/supinfo.md`) lists the
ontologies and core types of the ENIGMA instance as first deployed, sketches
how other domains would choose theirs, and documents the interface and API.
Its figure S6 is the worked example of a compound contexton (concentration of
nitrate). The point to carry over: choosing the core types and ontologies is
the expensive, deliberate step; after that, new data types need only small
additions to the vocabulary.

## How this repository extends the paradigm

The paper describes CORAL itself. This project adds a second representation
and a file store, and the modelling has to hold in all three:

- **CORAL** holds the authoritative objects, bricks and processes.
- **The ENIGMA Data Repository (EDR)** holds the files (reads, assemblies,
  images, raw instrument files). CORAL objects link to them.
- **The BERDL Lakehouse** (`enigma.coral`) is a tabular mirror: one table per
  static type, one per current brick, with the context carried in table and
  column comments and in system tables. See `berdl-representation.md`.

Projects that have no CORAL instance use the same ideas directly in tabular
form with the BERVO ontology; see `bervo-tabular.md`.
