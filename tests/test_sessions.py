"""Tests of the session job on invented hands, with results worked out by hand.

Reading and writing the Iceberg tables is not covered: the dev image has no Iceberg.
"""

from datetime import datetime, timedelta

import pytest

import sessions

NOON = datetime(2009, 7, 1, 12)


def at(minutes, **columns):
    """A hand of player A, some minutes after noon."""
    return {"played_at": NOON + timedelta(minutes=minutes), **columns}


def blocks(*vpip_hands, size=100):
    """One hand every 10 seconds, in blocks where the first hands have VPIP."""
    played = [i < voluntary for voluntary in vpip_hands for i in range(size)]
    return [at(i / 6, vpip=vpip) for i, vpip in enumerate(played)]


@pytest.fixture
def find(make_seats):
    def find(hands, pause=30):
        rows = sessions.find_sessions(make_seats(hands), pause).collect()
        return sorted(rows, key=lambda r: (r.site, r.player_id, r.session))

    return find


def test_pause_up_to_the_limit_does_not_split(find):
    for pause in (timedelta(minutes=29, seconds=59), timedelta(minutes=30)):
        [session] = find([at(0), {"played_at": NOON + pause}])
        assert session.hands == 2


def test_pause_above_the_limit_splits(find):
    second = NOON + timedelta(minutes=30, seconds=1)
    rows = find([at(0), {"played_at": second}])
    assert [(r.session, r.started_at, r.ended_at, r.hands) for r in rows] == [
        (1, NOON, NOON, 1),
        (2, second, second, 1),
    ]


def test_pause_argument_is_used(find):
    hands = [at(0), at(15)]
    assert len(find(hands, pause=10)) == 2
    assert len(find(hands, pause=30)) == 1


def test_session_crosses_midnight(find):
    start, end = datetime(2009, 7, 1, 23, 50), datetime(2009, 7, 2, 0, 10)
    [session] = find([{"played_at": start}, {"played_at": end}])
    assert (session.started_at, session.ended_at, session.duration_minutes) == (start, end, 20)


def test_same_player_code_on_two_sites(find):
    # Together they would be one session: each site alone has a pause of 40 minutes.
    rows = find([at(0, site="PS"), at(20, site="FTP"), at(40, site="PS"), at(60, site="FTP"), at(61, site="FTP")])
    assert [(r.site, r.session, r.hands) for r in rows] == [("FTP", 1, 1), ("FTP", 2, 2), ("PS", 1, 1), ("PS", 2, 1)]


def test_duration_and_hands_per_hour(find):
    [session] = find([at(0), at(10), at(20), at(30)])
    assert session.duration_minutes == 30
    assert session.hands_per_hour == pytest.approx(8)


def test_session_of_one_hand(find):
    [session] = find([at(0)])
    assert session.duration_minutes == 0
    assert session.hands_per_hour is None
    assert session.regularity is None


def test_several_tables_at_once(find):
    [session] = find([at(minute, table_name=table) for minute in (0, 6, 12) for table in ("T1", "T2", "T3")])
    assert session.tables == 3


def test_change_of_table_is_not_two_tables_at_once(find):
    first = [at(minute, table_name="T1") for minute in (0, 6, 12)]
    second = [at(minute, table_name="T2") for minute in (14, 16)]
    [session] = find(first + second)
    assert session.tables == pytest.approx(1.25)


def test_ipoker_has_no_tables(find):
    [session] = find([{**hand, "site": "IPN", "table_name": None} for hand in blocks(20, 30)])
    assert session.tables is None
    assert session.duration_minutes == pytest.approx(199 / 6)
    assert session.hands_per_hour == pytest.approx(200 / (199 / 360))
    assert session.regularity == pytest.approx(0.005 / 0.001875)


def test_level_with_the_most_hands(find):
    low = [at(minute, big_blind=1.0) for minute in (0, 2, 4)]
    high = [at(minute, big_blind=2.0) for minute in (1, 3)]
    [session] = find(low + high)
    assert (session.big_blind, session.levels, session.hands) == (1, 2, 5)
    [tied] = find(low[:2] + high)
    assert (tied.big_blind, tied.levels) == (2, 2)


def test_constant_play_has_regularity_0(find):
    [session] = find(blocks(25, 25, 25, 25, 25))
    assert (session.blocks, session.vpip) == (5, 0.25)
    assert session.regularity == pytest.approx(0)


def test_normal_variation(find):
    [session] = find(blocks(20, 30, 20, 30, 25))
    assert session.vpip == pytest.approx(0.25)
    assert session.regularity == pytest.approx(4 / 3)


def test_incomplete_block_counts_only_in_the_vpip_of_the_session(find):
    last = [at(200 / 6 + i / 6, vpip=i < 25) for i in range(50)]
    [session] = find(blocks(20, 30) + last)
    assert (session.hands, session.blocks) == (250, 2)
    assert session.vpip == pytest.approx(0.3)
    assert session.regularity == pytest.approx(0.005 / 0.0021)


def test_one_block_has_no_regularity(find):
    [session] = find(blocks(20, 30)[:199])
    assert (session.hands, session.blocks) == (199, 1)
    assert session.regularity is None


def test_no_vpip_at_all_has_no_regularity(find):
    [session] = find(blocks(0, 0))
    assert (session.blocks, session.vpip) == (2, 0)
    assert session.regularity is None
