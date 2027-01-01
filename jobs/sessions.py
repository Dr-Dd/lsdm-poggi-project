"""Groups the hands of each player into sessions, with the attributes of formula 4 of docs/dominio/indicatori.md.

    submit.sh sessions.py reduced|full [--pause 30]

Reads lake.<size>.processed.seats and replaces lake.<size>.curated.sessions, with one row
per session. The data does not contain sessions: one ends when the player pauses too long.
"""

import argparse

from pyspark.sql import DataFrame, SparkSession, Window
from pyspark.sql import functions as F

PLAYER = ["site", "player_id"]
SESSION = [*PLAYER, "session"]
TABLES_WINDOW = 5 * 60  # seconds; a table in use has at least one hand in each window
BLOCK = 100  # hands


def find_sessions(seats: DataFrame, pause_minutes: int) -> DataFrame:
    """One row per session. A pause longer than `pause_minutes` starts a new one."""
    return summarize(split(seats, pause_minutes))


def split(seats: DataFrame, pause_minutes: int) -> DataFrame:
    """The needed columns only, with the number of the session, from 1 for each player."""
    by_time = Window.partitionBy(*PLAYER).orderBy("played_at", "hand_id")
    pause = F.timestamp_diff("SECOND", F.lag("played_at").over(by_time), F.col("played_at"))
    starts = F.when(pause > pause_minutes * 60, 1).otherwise(0)
    return (
        seats.select(*PLAYER, "hand_id", "played_at", "table_name", "big_blind", F.col("vpip").cast("int"))
        .withColumn("starts", starts)
        .withColumn("session", (F.sum("starts").over(by_time) + 1).cast("int"))
        .drop("starts")
    )


def summarize(hands: DataFrame) -> DataFrame:
    """The attributes of each session. The windows and the aggregation reuse the partitioning by player."""
    session = Window.partitionBy(*SESSION)
    hands = (
        hands.withColumn("position", F.row_number().over(session.orderBy("played_at", "hand_id")))
        .withColumn("block", F.floor((F.col("position") - 1) / BLOCK))
        .withColumn("block_vpip", F.avg("vpip").over(Window.partitionBy(*SESSION, "block")))
        .withColumn("level_hands", F.count("*").over(Window.partitionBy(*SESSION, "big_blind")))
        .withColumn("seconds", F.timestamp_diff("SECOND", F.min("played_at").over(session), F.col("played_at")))
        .withColumn("window", F.floor(F.col("seconds") / TABLES_WINDOW))
    )
    has_table = F.col("table_name").isNotNull()
    ends_block = F.col("position") % BLOCK == 0
    # Averaging the tables of each window is the same as dividing these two counts.
    window_tables = F.size(F.collect_set(F.when(has_table, F.struct("window", "table_name"))))
    windows = F.size(F.collect_set(F.when(has_table, F.col("window"))))

    vpip = F.col("vpip")
    return (
        hands.groupBy(*SESSION)
        .agg(
            F.min("played_at").alias("started_at"),
            F.max("played_at").alias("ended_at"),
            F.max_by("big_blind", F.struct("level_hands", "big_blind")).alias("big_blind"),
            F.size(F.collect_set("big_blind")).alias("levels"),
            F.count("*").alias("hands"),
            (F.max("seconds") / 60).alias("duration_minutes"),
            F.try_divide(window_tables, windows).alias("tables"),
            F.avg("vpip").alias("vpip"),
            F.count_if(ends_block).alias("blocks"),
            # One value per complete block. Null with fewer than two.
            F.var_samp(F.when(ends_block, F.col("block_vpip"))).alias("variance"),
        )
        .select(
            *SESSION,
            "started_at",
            "ended_at",
            "big_blind",
            "levels",
            "hands",
            "duration_minutes",
            F.try_divide(F.col("hands") * 60, F.col("duration_minutes")).alias("hands_per_hour"),
            "tables",
            "vpip",
            "blocks",
            F.try_divide(F.col("variance"), vpip * (1 - vpip) / BLOCK).alias("regularity"),
        )
    )


def main():
    parser = argparse.ArgumentParser(description="Sessions of each player")
    parser.add_argument("size", choices=["reduced", "full"])
    parser.add_argument("--pause", type=int, default=30, help="minutes; a longer pause starts a new session")
    args = parser.parse_args()

    spark = SparkSession.builder.appName(f"sessions {args.size}").getOrCreate()
    spark.sparkContext.setLogLevel("WARN")

    seats = spark.table(f"lake.{args.size}.processed.seats")
    spark.sql(f"CREATE NAMESPACE IF NOT EXISTS lake.{args.size}.curated")
    find_sessions(seats, args.pause).writeTo(f"lake.{args.size}.curated.sessions").createOrReplace()
    spark.stop()


if __name__ == "__main__":
    main()
