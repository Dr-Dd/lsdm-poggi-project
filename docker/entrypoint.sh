#!/bin/bash
# Starts the processes of one node: entrypoint.sh coordinator | worker | baseline
set -euo pipefail

case "${1:-}" in
  coordinator)
    if [ ! -d /hdfs/name/current ]; then
      hdfs namenode -format -nonInteractive
    fi
    hdfs namenode &
    spark-class org.apache.spark.deploy.master.Master \
      --host "$(hostname)" --port 7077 --webui-port 8080 &
    ;;
  worker)
    hdfs datanode &
    spark-class org.apache.spark.deploy.worker.Worker \
      --host "$(hostname)" --cores "$WORKER_CORES" --memory "$EXECUTOR_MEMORY" \
      --work-dir /scratch/work --webui-port 8081 \
      spark://coordinator:7077 &
    ;;
  baseline)
    # No daemons: Spark runs in local mode when a job is submitted
    sleep infinity &
    ;;
  *)
    exec "$@"
    ;;
esac

# If either process of the node dies, the whole node goes down
trap 'kill $(jobs -p) 2>/dev/null' TERM INT
wait -n
