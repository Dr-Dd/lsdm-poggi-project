#!/bin/bash
# Runs a job with the settings of the current configuration (cluster or baseline),
# which compose.yaml passes as environment variables. The job code is the same.
# Usage: submit.sh [spark-submit options] job.py [job arguments]
set -euo pipefail

exec spark-submit \
  --master "$SPARK_MASTER" \
  --driver-memory "$DRIVER_MEMORY" \
  --conf spark.executor.memory="${EXECUTOR_MEMORY:-1g}" \
  --conf spark.sql.catalog.lake.uri="$CATALOG_URI" \
  --conf spark.sql.catalog.lake.warehouse="$WAREHOUSE" \
  "$@"
