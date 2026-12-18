#!/bin/bash
# Run the per-source isolate mapping against the EDR on dipa through SGE, submitting only while a few cluster
# slots stay open. Log: /scratch/jmc/isolate_mapping_20261218.log. Safe to stop: finished results are kept and a
# restart continues with what is missing.
EDR=/mnt/net/dipa.jmcnet/data/edr
APP=$EDR/genome_processing/local_apps/find_environmental
cd $EDR/shotgun_metagenomics/mapped_psl || exit 1     # jobs start in the submit directory; it must exist on every node
echo "$(date '+%F %T') starting the mapping (up to ${PARALLEL:-30} jobs, keeping ${KEEP_FREE:-8} slots open)"
/usr/bin/python3 $APP/map_shotgun_reads_to_indices.py --edr $EDR --sge --sge-parallel ${PARALLEL:-30} --sge-keep-free ${KEEP_FREE:-8} --sge-priority 0 --threads 4
echo "$(date '+%F %T') mapping driver exited with status $?"
