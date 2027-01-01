"""Ranks the sessions that differ most from the others: formula 4 of docs/dominio/indicatori.md.

    submit.sh anomalous_sessions.py reduced|full [--min-hands 100] [--min-blocks 5]

Reads lake.<size>.curated.sessions and replaces lake.<size>.curated.anomalous_sessions, with
one row per session. A high score means an anomalous session, not that a program was playing.
"""

import argparse

from pyspark.sql import DataFrame, SparkSession, Window
from pyspark.sql import functions as F

GROUP = ["site", "big_blind"]  # where the sessions are compared
# Name of the score of each attribute, and the side that is suspicious: 1 high, -1 low.
ATTRIBUTES = {
    "duration_minutes": ("duration_score", 1),
    "hands_per_hour": ("hands_per_hour_score", 1),
    "tables": ("tables_score", 1),
    "regularity": ("regularity_score", -1),
}
# Both estimate the standard deviation of normal data.
MAD_SCALE = 1.4826
MEAN_DEVIATION_SCALE = 1.2533


def score_sessions(sessions: DataFrame, min_hands: int, min_blocks: int) -> DataFrame:
    """The ranking of the sessions with at least `min_hands` hands.

    Regularity counts only in those with at least `min_blocks` blocks.
    """
    enough_blocks = F.col("blocks") >= min_blocks
    sessions = sessions.where(F.col("hands") >= min_hands).withColumn(
        "regularity", F.when(enough_blocks, F.col("regularity"))
    )
    return with_total(with_attribute_scores(sessions))


def with_attribute_scores(sessions: DataFrame) -> DataFrame:
    """Adds the score of each attribute, null where the attribute is, and the size of the group."""
    medians = sessions.groupBy(*GROUP).agg(
        F.count("*").alias("group_sessions"),
        *[F.median(attribute).alias(f"{attribute}_median") for attribute in ATTRIBUTES],
    )
    sessions = sessions.join(medians, GROUP).withColumns(
        {
            f"{attribute}_deviation": side * (F.col(attribute) - F.col(f"{attribute}_median"))
            for attribute, (_, side) in ATTRIBUTES.items()
        }
    )

    scales = []
    for attribute in ATTRIBUTES:
        size = F.abs(f"{attribute}_deviation")
        mad = F.median(size)
        # The MAD is 0 when more than half of the sessions have the same value.
        scale = F.when(mad > 0, MAD_SCALE * mad).otherwise(MEAN_DEVIATION_SCALE * F.avg(size))
        scales.append(scale.alias(f"{attribute}_scale"))
    sessions = sessions.join(sessions.groupBy(*GROUP).agg(*scales), GROUP)

    scores = {}
    for attribute, (name, _) in ATTRIBUTES.items():
        deviation = F.col(f"{attribute}_deviation")
        # If a deviation is positive, so is the scale.
        scores[name] = F.when(deviation <= 0, 0.0).when(deviation > 0, deviation / F.col(f"{attribute}_scale"))
    return sessions.withColumns(scores)


def with_total(sessions: DataFrame) -> DataFrame:
    """The output columns, with the mean of the scores that are not null and the rank."""
    names = [name for name, _ in ATTRIBUTES.values()]
    total = sum((F.coalesce(name, F.lit(0.0)) for name in names), F.lit(0.0))
    count = sum((F.col(name).isNotNull().cast("int") for name in names), F.lit(0))
    best_first = Window.partitionBy(*GROUP).orderBy(F.desc("score"))
    return (
        sessions.withColumn("attributes", count)
        .withColumn("score", F.try_divide(total, F.col("attributes")))
        .select(
            "site",
            "player_id",
            "session",
            "started_at",
            "ended_at",
            "big_blind",
            "hands",
            *ATTRIBUTES,
            *names,
            "attributes",
            "score",
            "group_sessions",
            F.rank().over(best_first).alias("rank"),
        )
    )


def main():
    parser = argparse.ArgumentParser(description="Ranking of the anomalous sessions")
    parser.add_argument("size", choices=["reduced", "full"])
    parser.add_argument("--min-hands", type=int, default=100, help="minimum hands of a session in the ranking")
    parser.add_argument("--min-blocks", type=int, default=5, help="minimum blocks of 100 hands to use regularity")
    args = parser.parse_args()

    spark = SparkSession.builder.appName(f"anomalous_sessions {args.size}").getOrCreate()
    spark.sparkContext.setLogLevel("WARN")

    sessions = spark.table(f"lake.{args.size}.curated.sessions")
    ranking = score_sessions(sessions, args.min_hands, args.min_blocks)
    ranking.writeTo(f"lake.{args.size}.curated.anomalous_sessions").createOrReplace()
    spark.stop()


if __name__ == "__main__":
    main()
