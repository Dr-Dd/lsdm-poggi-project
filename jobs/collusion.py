"""Ranks the pairs of players who may be colluding: formulas 1, 2 and 3 of docs/dominio/indicatori.md.

    submit.sh collusion.py reduced|full [--min-hands 200]

Reads lake.<size>.processed.seats and replaces lake.<size>.curated.collusion, with one
row per site and pair of players (player_a < player_b).

The self-join on the hand produces about 14 rows per hand, so its rows never leave their
partition: `seats` is partitioned by table and hour, which keeps each hand in one place,
and the pairs are added up there before the next shuffle.
"""

import argparse

from pyspark.sql import Column, DataFrame, SparkSession, Window
from pyspark.sql import functions as F

# A table in one hour. It is the partitioning of the self-join. It leaves out big_blind,
# because Spark does not recognize a partitioning by a double.
TABLE_HOUR = ["site", "day", "hour", "table_name"]
CELL = ["site", "big_blind", "day", "hour"]  # where formula 1 compares the players
PAIR = ["site", "player_a", "player_b"]
NO_TABLE = ""  # instead of null, which would not match in the join


def score_pairs(seats: DataFrame, min_hands: int) -> DataFrame:
    """The scores of the pairs with at least `min_hands` shared hands."""
    seats = with_profit(seats)
    # Kept in memory because it is read twice, and computing it includes the self-join.
    pairs = shared_hands(seats).where(F.col("shared_hands") >= min_hands).persist()
    meetings = expected_tables(seats, pairs)
    return with_scores(pairs.join(meetings, PAIR, "left"), player_totals(seats))


def with_profit(seats: DataFrame) -> DataFrame:
    """The needed columns only. `net` is in big blinds, and null where `invested` is."""
    return seats.select(
        "site",
        "big_blind",
        F.to_date("played_at").alias("day"),
        F.hour("played_at").alias("hour"),
        "table_name",
        "hand_id",
        "player_id",
        ((F.col("winnings") - F.col("invested")) / F.col("big_blind")).alias("net"),
    )


def shared_hands(seats: DataFrame) -> DataFrame:
    """One row per pair that shared a hand, with the sums over the shared hands."""
    hand = [*TABLE_HOUR, "hand_id"]
    seats = seats.fillna(NO_TABLE, ["table_name"]).repartition(*TABLE_HOUR)
    a = seats.withColumn("lost", F.sum(_loss("net")).over(Window.partitionBy(*hand)))
    a = a.withColumnsRenamed({"player_id": "player_a", "net": "net_a"})
    b = seats.select(*hand, F.col("player_id").alias("player_b"), F.col("net").alias("net_b"))

    # D of formula 2. Null if the profits are, 0 if nobody lost.
    a_to_b = _gain("net_b") * _loss("net_a")
    b_to_a = _gain("net_a") * _loss("net_b")
    flow = F.when(F.col("lost") == 0, 0.0).otherwise((a_to_b - b_to_a) / F.col("lost"))

    by_table = (
        a.join(b, hand)
        .where("player_a < player_b")
        .withColumn("flow", flow)
        .groupBy(*TABLE_HOUR, "big_blind", "player_a", "player_b")
        .agg(
            F.count("*").alias("shared_hands"),
            F.count("flow").alias("known_hands"),
            F.sum("net_a").alias("net_a"),
            F.sum("net_b").alias("net_b"),
            F.sum("flow").alias("net_flow"),
            F.sum(F.col("flow") * F.col("flow")).alias("squared_flow"),
        )
    )
    sums = ["shared_hands", "known_hands", "net_a", "net_b", "net_flow", "squared_flow"]
    return by_table.groupBy(*PAIR).agg(
        *[F.sum(column).alias(column) for column in sums],
        F.count_if(F.col("table_name") != NO_TABLE).alias("shared_tables"),
    )


def expected_tables(seats: DataFrame, pairs: DataFrame) -> DataFrame:
    """E of formula 1, over all the hours when both players are active, even if they never meet.

    Pairs of a site without table names have no row.
    """
    seats = seats.where(F.col("table_name").isNotNull())
    active = seats.groupBy(*CELL).agg(F.count_distinct("table_name").alias("active"))
    used = seats.groupBy(*CELL, "player_id").agg(F.count_distinct("table_name").alias("tables"))
    used_a = used.withColumnsRenamed({"player_id": "player_a", "tables": "tables_a"})
    used_b = used.withColumnsRenamed({"player_id": "player_b", "tables": "tables_b"})
    return (
        pairs.select(*PAIR)
        .join(used_a, ["site", "player_a"])
        .join(used_b, [*CELL, "player_b"])
        .join(active, CELL)
        .groupBy(*PAIR)
        .agg(F.sum(F.col("tables_a") * F.col("tables_b") / F.col("active")).alias("expected_tables"))
    )


def player_totals(seats: DataFrame) -> DataFrame:
    """Hands with known profit, and their total profit, of each player."""
    known = seats.where(F.col("net").isNotNull())
    return known.groupBy("site", "player_id").agg(F.count("*").alias("hands"), F.sum("net").alias("total"))


def with_scores(pairs: DataFrame, totals: DataFrame) -> DataFrame:
    """The output columns, from the sums of each pair and the totals of each player."""
    for side in ("a", "b"):
        names = {"player_id": f"player_{side}", "hands": f"hands_{side}", "total": f"total_{side}"}
        pairs = pairs.join(totals.withColumnsRenamed(names), ["site", f"player_{side}"], "left")

    expected = F.col("expected_tables")
    together = _ratio(F.col("net_a") + F.col("net_b"), F.col("known_hands"))
    return pairs.select(
        *PAIR,
        "shared_hands",
        "known_hands",
        F.when(expected.isNotNull(), F.col("shared_tables")).alias("shared_tables"),
        "expected_tables",
        "net_flow",
        ((F.col("shared_tables") - expected) / F.sqrt(expected)).alias("meeting_score"),
        _ratio(F.col("net_flow"), F.sqrt("squared_flow")).alias("flow_score"),
        (together - _average_without_partner("a") - _average_without_partner("b")).alias("joint_gain"),
    )


def _average_without_partner(side: str) -> Column:
    """w of formula 3: the totals of the player minus the shared hands."""
    return _ratio(F.col(f"total_{side}") - F.col(f"net_{side}"), F.col(f"hands_{side}") - F.col("known_hands"))


def _ratio(numerator: Column, denominator: Column) -> Column:
    """Null, instead of an error, if the denominator is 0."""
    return F.when(denominator != 0, numerator / denominator)


# F.greatest skips nulls, so an unknown profit needs its own case.


def _gain(net: str) -> Column:
    return F.when(F.col(net).isNotNull(), F.greatest(F.col(net), F.lit(0.0)))


def _loss(net: str) -> Column:
    return F.when(F.col(net).isNotNull(), F.greatest(-F.col(net), F.lit(0.0)))


def main():
    parser = argparse.ArgumentParser(description="Scores of the pairs of players who may be colluding")
    parser.add_argument("size", choices=["reduced", "full"])
    parser.add_argument("--min-hands", type=int, default=200, help="minimum shared hands of a pair in the output")
    args = parser.parse_args()

    spark = (
        SparkSession.builder.appName(f"collusion {args.size}")
        # Without this, Spark shuffles both sides of the self-join and its rows again.
        .config("spark.sql.requireAllClusterKeysForCoPartition", "false")
        .getOrCreate()
    )
    spark.sparkContext.setLogLevel("WARN")

    seats = spark.table(f"lake.{args.size}.processed.seats")
    spark.sql(f"CREATE NAMESPACE IF NOT EXISTS lake.{args.size}.curated")
    score_pairs(seats, args.min_hands).writeTo(f"lake.{args.size}.curated.collusion").createOrReplace()
    spark.stop()


if __name__ == "__main__":
    main()
