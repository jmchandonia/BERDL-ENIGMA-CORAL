# Run on the CORAL hub after installing coral_import/ontology_update_20261208_inhibition (toolx.upload_ontologies()) and copying every file in
# files_to_import.txt to /home/coral/prod/data_import/data/ on coral-enigma.
toolx.update_core('Protocol_additions_carlson_2018_ion_sensitivity_20261208.tsv', 'Protocol')
toolx.upload_brick('carlson_isolate_ion_sensitivity_2018.json')
toolx.upload_brick('carlson_inorganic_ion_ic50_2018.json')
toolx.upload_process('Assay Growth', 'process_assay_growth_carlson_2018_isolate_screen_20261208.tsv')
toolx.upload_process('Assay Growth', 'process_assay_growth_carlson_2018_ic50_20261208.tsv')
