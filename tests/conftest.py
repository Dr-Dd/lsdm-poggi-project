"""Local Spark and invented seats, shared by the tests of the jobs."""

from datetime import datetime
from itertools import count

import pytest
from pyspark.sql import SparkSession

import phh


@pytest.fixture(scope="module")
def spark():
    session = (
        SparkSession.builder.master("local[2]")
        .appName("tests")
        .config("spark.ui.enabled", "false")
        .config("spark.sql.shuffle.partitions", "2")
        .config("spark.sql.session.timeZone", "UTC")
        .getOrCreate()
    )
    yield session
    session.stop()


@pytest.fixture
def make_seats(spark):
    """Builds `seats` from the columns that matter to a test; the others have a default."""
    columns = [column.split()[0] for column in phh.SEATS_SCHEMA.split(", ")]
    hand_ids = count(1)

    def make(rows):
        seats = []
        for row in rows:
            seat = {
                **dict.fromkeys(columns),
                "site": "PS",
                "hand_id": f"{next(hand_ids):06}",
                "played_at": datetime(2009, 7, 1, 12),
                "table_name": "T1",
                "big_blind": 1.0,
                "player_id": "A",
                "winnings": 0.0,
                "invested": 0.0,
                "vpip": False,
                **row,
            }
            assert len(seat) == len(columns), "unknown column"
            seats.append(tuple(seat[column] for column in columns))
        return spark.createDataFrame(seats, phh.SEATS_SCHEMA)

    return make
