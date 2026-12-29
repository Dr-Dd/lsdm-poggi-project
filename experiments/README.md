# Experiments

Requirements at the full size: the pipeline completes within 45 minutes (provisional, to be fixed after a pilot run on the reduced size), and it survives the loss of one worker.

| Experiment | Configurations | Size | Owner |
|---|---|---|---|
| Single-node and distributed | baseline A, baseline B, cluster | reduced, full | Leonardo |
| Table layout | partitioned by site and day, not partitioned | full | Antonio |
| Replication factor | 2, 3 (processed and curated layers) | full | Antonio |
| Failure | one worker stopped during session enrichment | full | Antonio |

Runs of the first experiment are repeated three times and the median is reported. Time and shuffle volume of each job come from the event logs in `events/`.
