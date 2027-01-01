"""Tests of the win rates, with results worked out by hand.

Reading and writing the Iceberg tables is not covered: the dev image has no Iceberg.
"""

import pytest

import win_rate


def hands(*nets, big_blind=1.0, **columns):
    """One hand for each profit in big blinds; None if the amount invested is unknown."""
    return [
        {
            "big_blind": big_blind,
            "winnings": (10 + (net or 0)) * big_blind,
            "invested": None if net is None else 10 * big_blind,
            **columns,
        }
        for net in nets
    ]


@pytest.fixture
def rates(make_seats):
    def rates(rows, min_hands=1):
        return win_rate.win_rates(make_seats(rows), min_hands).collect()

    return rates


def check_3131(row):
    assert row.hands == 4
    assert row.mean_net == pytest.approx(2)
    assert row.std_net == pytest.approx(1.1547, abs=0.0001)
    assert row.z == pytest.approx(3.4641, abs=0.0001)


def test_mean_deviation_and_z(rates):
    [row] = rates(hands(3, 1, 3, 1))
    check_3131(row)


def test_amounts_are_in_big_blinds(rates):
    [row] = rates(hands(3, 1) + hands(3, 1, big_blind=2.0))
    check_3131(row)


def test_unknown_invested_is_skipped(rates):
    [row] = rates(hands(3, 1, None, 3, 1))
    check_3131(row)


def test_minimum_hands(rates):
    rows = rates(
        hands(3, 1, 3, player_id="below")
        + hands(3, 1, 3, 1, player_id="exact")
        + hands(3, 1, 3, None, player_id="unknown"),
        min_hands=4,
    )
    assert [r.player_id for r in rows] == ["exact"]


def test_same_player_code_on_two_sites(rates):
    rows = rates(hands(3, 1, site="PS") + hands(-3, -1, site="FTP"))
    assert {(r.site, r.player_id): r.mean_net for r in rows} == {("PS", "A"): 2, ("FTP", "A"): -2}


def test_always_the_same_profit_has_no_z(rates):
    [row] = rates(hands(2, 2, 2))
    assert (row.mean_net, row.std_net) == (2, 0)
    assert row.z is None
