"""Finds the players who win improbably much: formula 5 of docs/dominio/indicatori.md.

    submit.sh win_rate.py reduced|full [--min-hands 1000]

Reads lake.<size>.processed.seats and replaces lake.<size>.curated.win_rate, with one row
per site and player.
"""

import argparse

from pyspark.sql import DataFrame, SparkSession
from pyspark.sql import functions as F


def win_rates(seats: DataFrame, min_hands: int) -> DataFrame:
    """The players with at least `min_hands` hands where `invested` is known. Amounts are in big blinds."""
    net = (F.col("winnings") - F.col("invested")) / F.col("big_blind")
    return (
        seats.where(F.col("invested").isNotNull())
        .select("site", "player_id", net.alias("net"))
        .groupBy("site", "player_id")
        .agg(
            F.count("*").alias("hands"),
            F.avg("net").alias("mean_net"),
            F.stddev_samp("net").alias("std_net"),
        )
        .where(F.col("hands") >= min_hands)
        # Null if the player always had the same profit.
        .withColumn("z", F.try_divide(F.sqrt("hands") * F.col("mean_net"), F.col("std_net")))
    )


def main():
    parser = argparse.ArgumentParser(description="Win rate of each player")
    parser.add_argument("size", choices=["reduced", "full"])
    parser.add_argument("--min-hands", type=int, default=1000, help="minimum hands of a player in the output")
    args = parser.parse_args()

    spark = SparkSession.builder.appName(f"win_rate {args.size}").getOrCreate()
    spark.sparkContext.setLogLevel("WARN")

    seats = spark.table(f"lake.{args.size}.processed.seats")
    spark.sql(f"CREATE NAMESPACE IF NOT EXISTS lake.{args.size}.curated")
    win_rates(seats, args.min_hands).writeTo(f"lake.{args.size}.curated.win_rate").createOrReplace()
    spark.stop()


if __name__ == "__main__":
    main()
