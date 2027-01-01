"""Checks that Spark, the storage and the Iceberg catalog work together.

Writes a small invented table twice, then reads both versions back.
"""

from pyspark.sql import SparkSession
from pyspark.sql import functions as F

TABLE = "lake.smoke.processed.seats"
ROWS = 200_000


def seats(spark, first_hand):
    return spark.range(first_hand * 6, first_hand * 6 + ROWS).select(
        F.floor(F.col("id") / 6).alias("hand_id"),
        F.concat(F.lit("player"), F.col("id") % 997).alias("player"),
        F.element_at(F.array(F.lit("ps"), F.lit("ftp")), (F.col("id") % 2 + 1).cast("int")).alias("site"),
    )


def main():
    spark = SparkSession.builder.appName("smoke_test").getOrCreate()
    spark.sparkContext.setLogLevel("WARN")

    spark.sql("CREATE NAMESPACE IF NOT EXISTS lake.smoke")
    spark.sql("CREATE NAMESPACE IF NOT EXISTS lake.smoke.processed")
    seats(spark, 0).writeTo(TABLE).partitionedBy("site").createOrReplace()
    seats(spark, 1_000_000).writeTo(TABLE).append()

    snapshots = [
        r.snapshot_id
        for r in spark.sql(f"SELECT snapshot_id FROM {TABLE}.snapshots ORDER BY committed_at DESC LIMIT 2").collect()
    ]
    now = spark.table(TABLE).count()
    before = spark.sql(f"SELECT * FROM {TABLE} VERSION AS OF {snapshots[1]}").count()
    players = spark.table(TABLE).groupBy("player").count().count()
    location = spark.sql(f"SELECT file_path FROM {TABLE}.files LIMIT 1").collect()[0][0]

    assert (now, before, players) == (2 * ROWS, ROWS, 997), (now, before, players)
    print(f"OK: {now} rows now, {before} in the previous snapshot, {players} players")
    print(f"OK: data files such as {location}")
    spark.stop()


if __name__ == "__main__":
    main()
