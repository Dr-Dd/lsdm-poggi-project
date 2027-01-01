"""Tests of the anomalous session scores, with results worked out by hand.

Reading and writing the Iceberg tables is not covered: the dev image has no Iceberg.
"""

from datetime import datetime, timedelta

import pytest

import anomalous_sessions
import sessions

START = datetime(2009, 7, 1, 12)
SCHEMA = (
    "site string, player_id string, session int, started_at timestamp_ntz, ended_at timestamp_ntz, "
    "big_blind double, levels int, hands int, duration_minutes double, hands_per_hour double, "
    "tables double, vpip double, blocks int, regularity double"
)
COLUMNS = [column.split()[0] for column in SCHEMA.split(", ")]
DURATIONS = (60.0, 80.0, 100.0, 120.0, 300.0)  # median 100, MAD 20
LONGEST = 200 / (1.4826 * 20)  # score of the last one: 6.745


def session(player, **columns):
    """An ordinary session, apart from the given columns."""
    row = {
        "site": "PS",
        "player_id": player,
        "session": 1,
        "started_at": START,
        "ended_at": START,
        "big_blind": 1.0,
        "levels": 1,
        "hands": 500,
        "duration_minutes": 100.0,
        "hands_per_hour": 60.0,
        "tables": 1.0,
        "vpip": 0.25,
        "blocks": 5,
        "regularity": 1.0,
        **columns,
    }
    return tuple(row[column] for column in COLUMNS)


def group(column, values, prefix="", **columns):
    """One session for each value, of players 0, 1, 2..."""
    return [session(f"{prefix}{i}", **{column: value}, **columns) for i, value in enumerate(values)]


@pytest.fixture
def score(spark):
    def score(rows, min_hands=100, min_blocks=5):
        frame = spark.createDataFrame(rows, SCHEMA)
        scored = anomalous_sessions.score_sessions(frame, min_hands, min_blocks).collect()
        return {r.player_id: r for r in scored}

    return score


def test_longest_session(score):
    rows = score(group("duration_minutes", DURATIONS))
    assert [rows[p].duration_score for p in "012"] == [0, 0, 0]
    assert rows["3"].duration_score == pytest.approx(20 / 29.652)
    assert rows["4"].duration_score == pytest.approx(LONGEST)
    assert LONGEST == pytest.approx(6.745, abs=0.001)
    assert rows["4"].score == pytest.approx(LONGEST / 4)
    assert (rows["4"].attributes, rows["4"].group_sessions) == (4, 5)


def test_low_regularity_is_the_suspicious_side(score):
    rows = score(group("regularity", (0.2, 0.8, 1.0, 1.2, 1.4)))
    assert rows["0"].regularity_score == pytest.approx(0.8 / 0.29652)
    assert rows["1"].regularity_score == pytest.approx(0.2 / 0.29652)
    assert [rows[p].regularity_score for p in "234"] == [0, 0, 0]


def test_mad_equal_to_0_uses_the_mean_deviation(score):
    rows = score(group("tables", (1.0, 1.0, 1.0, 1.0, 6.0)))
    assert rows["4"].tables_score == pytest.approx(5 / 1.2533)
    assert [rows[p].tables_score for p in "0123"] == [0, 0, 0, 0]


def test_all_values_equal(score):
    for row in score(group("tables", (2.0, 2.0, 2.0))).values():
        assert (row.duration_score, row.hands_per_hour_score, row.tables_score, row.regularity_score) == (0, 0, 0, 0)
        assert row.score == 0


def test_ipoker_is_scored_on_the_other_attributes(score):
    rows = score(group("duration_minutes", DURATIONS, site="IPN", tables=None))
    assert rows["4"].tables_score is None
    assert rows["4"].attributes == 3
    assert rows["4"].score == pytest.approx(LONGEST / 3)
    assert rows["0"].score == 0


def test_too_few_blocks_leave_regularity_out(score):
    regular = group("regularity", (0.2, 0.8, 1.0, 1.2, 1.4))
    short = session("short", blocks=4, regularity=0.0, hands_per_hour=90.0)
    rows = score([*regular, short])
    assert rows["short"].regularity_score is None
    assert rows["short"].attributes == 3
    # Rates 60 five times and 90 once: MAD 0, mean deviation 5.
    assert rows["short"].score == pytest.approx(30 / (1.2533 * 5) / 3)
    assert rows["0"].regularity_score == pytest.approx(0.8 / 0.29652)


def test_short_sessions_are_left_out(score):
    ordinary = group("duration_minutes", DURATIONS)
    rows = score([*ordinary, session("short", hands=99, duration_minutes=1.0)])
    assert "short" not in rows
    assert rows["4"].duration_score == pytest.approx(LONGEST)
    assert rows["4"].group_sessions == 5
    assert "enough" in score([*ordinary, session("enough", hands=100)])


def test_sessions_are_compared_within_site_and_level(score):
    rows = score(
        group("duration_minutes", DURATIONS, "a")
        + group("duration_minutes", [10 * d for d in DURATIONS], "b", big_blind=2.0)
        + group("duration_minutes", [100 * d for d in DURATIONS], "c", site="FTP")
    )
    for prefix in "abc":
        assert rows[f"{prefix}0"].duration_score == 0
        assert rows[f"{prefix}4"].duration_score == pytest.approx(LONGEST)
        assert rows[f"{prefix}4"].group_sessions == 5


def test_rank_within_site_and_level(score):
    rows = score(group("duration_minutes", DURATIONS, "a") + group("duration_minutes", DURATIONS, "b", big_blind=2.0))
    for prefix in "ab":
        assert [rows[f"{prefix}{i}"]["rank"] for i in range(5)] == [3, 3, 3, 2, 1]


def test_constant_play_ranks_first(make_seats):
    def hands(player, *vpip_hands):
        played = [i < voluntary for voluntary in vpip_hands for i in range(100)]
        return [
            {"player_id": player, "played_at": START + timedelta(seconds=10 * i), "vpip": vpip}
            for i, vpip in enumerate(played)
        ]

    seats = make_seats(
        hands("constant", 25, 25, 25, 25, 25)
        + hands("normal", 20, 30, 25, 25, 25)
        + hands("variable", 20, 30, 20, 30, 25)
    )
    scored = anomalous_sessions.score_sessions(sessions.find_sessions(seats, 30), 100, 5).collect()
    rows = {r.player_id: r for r in scored}
    assert rows["constant"].regularity_score == pytest.approx(0.6745, abs=0.0001)
    assert rows["constant"]["rank"] == 1
    assert rows["normal"].score == pytest.approx(0)
    assert rows["variable"].score == pytest.approx(0)
