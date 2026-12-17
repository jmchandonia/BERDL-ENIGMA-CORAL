#!/bin/bash
# Wait until none of the user's SCOP jobs are left on the cluster, then run the per-source isolate mapping
# against the EDR on dipa through SGE. Started by hand with nohup; safe to kill before it launches.
# Log: /scratch/jmc/isolate_mapping_20261217.log
EDR=/mnt/net/dipa.jmcnet/data/edr
APP=$EDR/genome_processing/local_apps/find_environmental
PARALLEL=${PARALLEL:-40}
while true; do
  n=$(qstat -u jmc 2>/dev/null | grep -c scop)
  [ "$n" = 0 ] && break
  echo "$(date '+%F %T') waiting: $n SCOP jobs still on the cluster"
  sleep 600
done
echo "$(date '+%F %T') SCOP jobs finished; starting the mapping ($PARALLEL jobs at a time)"
/usr/bin/python3 $APP/map_shotgun_reads_to_indices.py --edr $EDR --sge --sge-parallel $PARALLEL --sge-priority 0 --threads 4
echo "$(date '+%F %T') mapping driver exited with status $?"
