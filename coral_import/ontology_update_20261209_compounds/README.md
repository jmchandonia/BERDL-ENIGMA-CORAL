# Ontology update: compounds not in ChEBI (2026-12-09)

COMO (`context_measurement_ontology.obo/.txt`): 24 terms under `ME:0000365 molecules not in ChEBI`, ME:0000533-0000556,
for compounds of the 80-inorganic-ion array of Carlson et al. 2018 (list and links in `tools/carlson_2018_compounds.py`):

- eight metal-NTA complexes (aluminum, cadmium, chromium, cobalt, copper, manganese, nickel, zinc), each with `xref:` to the
  metal's ChEBI atom term (the terms the metals bricks use) and to nitrilotriacetic acid (CHEBI:44557);
- four hydrates whose anhydrous compound is in ChEBI (gold(III) chloride hydrate, lithium chloride hydrate, potassium tellurite
  hydrate, sodium perchlorate monohydrate), each with `xref:` to the anhydrous ChEBI term and its name as a related synonym;
- twelve compounds ChEBI lacks in any form.

Each term has the database spelling as an exact synonym and, where the paper gives one, `xref: CAS:<number>`. The sync
copies a term's xrefs to `sys_oterm_links` in the Lakehouse.

NOT YET INSTALLED. `baseline/` = files installed after `ontology_update_20261208_inhibition`; `production/` = files to install
on stout and coral-enigma (`/home/coral/prod/data_import/ontologies/`), followed by `toolx.upload_ontologies()`.
