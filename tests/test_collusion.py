"""Tests of the collusion scores on invented hands.

The expected values were worked out by hand from the formulas in docs/dominio/indicatori.md.
Reading and writing the Iceberg tables is not covered: the dev image has no Iceberg.
"""

import math
import sys
import unittest
from datetime import datetime
from itertools import count
from pathlib import Path

from pyspark.sql import SparkSession

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "jobs"))

import collusion  # noqa: E402
import phh  # noqa: E402

COLUMNS = [column.split()[0] for column in phh.SEATS_SCHEMA.split(", ")]
INVESTED = 20  # big blinds paid by every player in every hand
hand_ids = count(1)


def hand(nets, table: str | None = "T1", hour=0, site="PS", big_blind=1.0, known=True):
    """The seats of one hand, from the profit in big blinds of each player."""
    hand_id = str(next(hand_ids))
    seats = []
    for position, (player, net) in enumerate(nets.items(), 1):
        seat = dict.fromkeys(COLUMNS)
        seat.update(
            site=site,
            hand_id=hand_id,
            played_at=datetime(2009, 7, 1, hour, 30),
            table_name=table,
            big_blind=big_blind,
            player_id=player,
            seat=position,
            position=position,
            winnings=float((INVESTED + net) * big_blind),
            invested=float(INVESTED * big_blind) if known else None,
        )
        seats.append(tuple(seat[column] for column in COLUMNS))
    return seats


def others(table, hour=0, **options):
    """A hand of two players who are in no tested pair: it only makes the table active."""
    return hand({"X": 0, "Y": 0}, table, hour, **options)


class CollusionTest(unittest.TestCase):
    spark: SparkSession

    @classmethod
    def setUpClass(cls):
        cls.spark = (
            SparkSession.builder.master("local[2]")
            .appName("test_collusion")
            .config("spark.ui.enabled", "false")
            .config("spark.sql.shuffle.partitions", "2")
            .config("spark.sql.session.timeZone", "UTC")
            .getOrCreate()
        )

    @classmethod
    def tearDownClass(cls):
        cls.spark.stop()

    def rows(self, *hands, min_hands=1):
        seats = self.spark.createDataFrame([seat for h in hands for seat in h], phh.SEATS_SCHEMA)
        return collusion.score_pairs(seats, min_hands).collect()

    def pair(self, *hands, players=("A", "B")):
        """The only row of a pair."""
        [row] = [r for r in self.rows(*hands) if (r.player_a, r.player_b) == players]
        return row

    def check(self, row, **expected):
        for column, value in expected.items():
            with self.subTest(column=column):
                if value is None:
                    self.assertIsNone(row[column])
                else:
                    self.assertIsNotNone(row[column])
                    self.assertAlmostEqual(row[column], value)

    # Formula 1

    def test_pair_always_at_the_same_table(self):
        hands = []
        for hour in range(4):
            hands += [hand({"A": 0, "B": 0}, "T1", hour)]
            hands += [others(table, hour) for table in ("T2", "T3", "T4")]
        self.check(self.pair(*hands), shared_tables=4, expected_tables=1, meeting_score=3)

    def test_pair_that_meets_as_often_as_chance_predicts(self):
        hands = [hand({"A": 0, "B": 0}, "T1", 0)]
        hands += [others(table, 0) for table in ("T2", "T3", "T4")]
        for hour in (1, 2, 3):
            hands += [hand({"A": 0, "X": 0}, "T1", hour), hand({"B": 0, "Y": 0}, "T2", hour)]
            hands += [others(table, hour) for table in ("T3", "T4")]
        self.check(self.pair(*hands), shared_tables=1, expected_tables=1, meeting_score=0)

    def test_player_with_several_tables(self):
        row = self.pair(
            hand({"A": 0, "B": 0}, "T1"),
            hand({"A": 0, "B": 0}, "T1"),
            hand({"A": 0, "X": 0}, "T2"),
            others("T3"),
            others("T4"),
        )
        self.check(row, shared_tables=1, expected_tables=0.5, meeting_score=0.5 / math.sqrt(0.5))

    def test_levels_are_separate(self):
        hands = []
        for big_blind in (1.0, 2.0):
            hands += [hand({"A": 0, "B": 0}, "T1", big_blind=big_blind), others("T2", big_blind=big_blind)]
        self.check(self.pair(*hands), shared_tables=2, expected_tables=1, meeting_score=1)

    def test_same_table_and_hour_without_a_shared_hand(self):
        row = self.pair(
            hand({"A": 0, "X": 0}, "T1", 0),
            hand({"B": 0, "X": 0}, "T1", 0),
            others("T2", 0),
            hand({"A": 0, "B": 0}, "T1", 1),
            others("T2", 1),
        )
        self.check(row, shared_hands=1, shared_tables=1, expected_tables=1, meeting_score=0)

    def test_ipoker_has_no_meetings_but_has_the_money(self):
        row = self.pair(
            hand({"A": -10, "B": 10}, None, site="IPN"),
            hand({"A": -10, "B": 10}, None, site="IPN"),
            hand({"A": 0, "X": 0}, None, site="IPN"),
            hand({"B": 0, "X": 0}, None, site="IPN"),
        )
        self.check(row, shared_hands=2, shared_tables=None, expected_tables=None, meeting_score=None)
        self.check(row, flow_score=math.sqrt(2), joint_gain=0)

    # Formula 2

    def test_player_who_always_loses_to_the_same_partner(self):
        row = self.pair(*[hand({"A": -10, "B": 10}) for _ in range(4)])
        self.check(row, net_flow=40, flow_score=2)

    def test_sign_follows_the_order_of_the_pair(self):
        row = self.pair(*[hand({"A": 10, "B": -10}) for _ in range(4)])
        self.check(row, net_flow=-40, flow_score=-2)

    def test_hand_with_several_winners_and_losers(self):
        rows = self.rows(hand({"A": -6, "B": -2, "C": 4, "D": 2}))
        flows = {row.player_a + row.player_b: row.net_flow for row in rows}
        expected = {"AB": 0, "AC": 3, "AD": 1.5, "BC": 1, "BD": 0.5, "CD": 0}
        self.assertEqual(flows.keys(), expected.keys())
        for pair, flow in expected.items():
            with self.subTest(pair=pair):
                self.assertAlmostEqual(flows[pair], flow)

    def test_pair_that_never_exchanges_chips(self):
        row = self.pair(*[hand({"A": -3, "B": -2, "X": 5}) for _ in range(2)])
        self.check(row, known_hands=2, net_flow=0, flow_score=None)

    def test_amounts_are_in_big_blinds(self):
        for big_blind in (1.0, 2.0):
            with self.subTest(big_blind=big_blind):
                row = self.pair(
                    hand({"A": -6, "B": 8, "X": -2}, big_blind=big_blind),
                    hand({"A": 1, "X": -1}, big_blind=big_blind),
                    hand({"B": 3, "X": -3}, big_blind=big_blind),
                )
                self.check(row, net_flow=6, flow_score=1, joint_gain=-2)

    # Formula 3

    def test_chips_passed_inside_the_pair_cancel_out(self):
        row = self.pair(
            hand({"A": -10, "B": 10, "X": 0}),
            hand({"A": -10, "B": 10, "X": 0}),
            hand({"A": 4, "X": -4}),
            hand({"A": -4, "X": 4}),
            hand({"B": 0, "X": 0}),
        )
        self.check(row, net_flow=20, joint_gain=0)

    def test_pair_that_wins_from_the_others(self):
        row = self.pair(
            hand({"A": 5, "B": 5, "X": -10}),
            hand({"A": 5, "B": 5, "X": -10}),
            hand({"A": 1, "X": -1}),
            hand({"B": -2, "X": 2}),
        )
        self.check(row, joint_gain=11)

    def test_player_with_no_hands_without_the_partner(self):
        row = self.pair(hand({"A": -10, "B": 10}), hand({"A": 0, "X": 0}, hour=1))
        self.check(row, shared_tables=1, expected_tables=1, meeting_score=0)
        self.check(row, net_flow=10, flow_score=1, joint_gain=None)

    def test_player_whose_hands_without_the_partner_have_no_known_profit(self):
        row = self.pair(
            hand({"A": -10, "B": 10}),
            hand({"A": 0, "X": 0}),
            hand({"B": 0, "X": 0}, known=False),
        )
        self.check(row, net_flow=10, flow_score=1, joint_gain=None)

    # Null invested, output

    def test_shared_hand_with_null_invested_counts_only_for_the_meetings(self):
        row = self.pair(
            hand({"A": -10, "B": 10}, "T1", 0),
            others("T2", 0),
            hand({"A": -7, "B": 7}, "T1", 1, known=False),
            others("T2", 1),
            hand({"A": 1, "X": -1}, "T1", 2),
            hand({"B": 2, "X": -2}, "T1", 3),
        )
        self.check(row, shared_hands=2, known_hands=1, net_flow=10, flow_score=1, joint_gain=-3)
        self.check(row, shared_tables=2, expected_tables=1, meeting_score=1)

    def test_all_shared_hands_with_null_invested(self):
        row = self.pair(
            hand({"A": -10, "B": 10}, "T1", 0, known=False),
            others("T2", 0),
            hand({"A": 0, "X": 0}, "T1", 1),
            hand({"B": 0, "X": 0}, "T1", 2),
        )
        self.check(row, shared_hands=1, known_hands=0, net_flow=None, flow_score=None, joint_gain=None)
        self.check(row, shared_tables=1, expected_tables=0.5, meeting_score=0.5 / math.sqrt(0.5))

    def test_each_pair_appears_once_per_site(self):
        rows = self.rows(
            hand({"A": -1, "B": 1}),
            hand({"B": 1, "A": -1}),
            hand({"B": 1, "A": -1}, site="FTP"),
        )
        found = sorted((r.site, r.player_a, r.player_b, r.shared_hands) for r in rows)
        self.assertEqual(found, [("FTP", "A", "B", 1), ("PS", "A", "B", 2)])

    def test_min_hands_only_filters_the_output(self):
        hands = [hand({"A": -10, "B": 10}, hour=hour) for hour in range(3)]
        hands += [hand({"A": 2, "C": -2}, hour=hour) for hour in range(2)]
        hands += [hand({"B": 1, "C": -1}, "T2")]
        every_pair = self.rows(*hands)
        kept = self.rows(*hands, min_hands=3)
        self.assertEqual(sorted(r.player_a + r.player_b for r in every_pair), ["AB", "AC", "BC"])
        self.assertEqual(kept, [r for r in every_pair if r.shared_hands >= 3])
        self.assertEqual([r.player_a + r.player_b for r in kept], ["AB"])


if __name__ == "__main__":
    unittest.main()
