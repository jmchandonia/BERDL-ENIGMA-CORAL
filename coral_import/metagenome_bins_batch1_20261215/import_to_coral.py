# prerequisite: the in-place renames in rename/rename_map.tsv have been applied (the processes name assemblies by new name)
toolx.update_core('Protocol_metagenome_binning_20261215.tsv', 'Protocol')
toolx.update_core('Bin_lui_2019_rebinning_20261215.tsv', 'Bin')
toolx.upload_process('Binning', 'process_binning_lui_2019_rebinning_20261215.tsv')
