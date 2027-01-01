"""Tests of the columns `invested` and `vpip` of the HandHQ parser.

The expected values were worked out by hand from the actions in tests/data.
"""

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "jobs"))

import phh  # noqa: E402

EXCERPTS = ROOT / "tests" / "data"


def read(site):
    return (EXCERPTS / f"{site}.phhs").read_text()


def column(seats, hand_id, name):
    """The values of a column for the players of one hand, in order of position."""
    return [value for hand, value in zip(seats["hand_id"], seats[name]) if hand == hand_id]


class InvestedTest(unittest.TestCase):
    def check_hand(self, site, hand_id, name, expected):
        seats = phh.parse(read(site).encode()).seats
        self.assertEqual(column(seats, hand_id, name), expected)

    def test_bets_of_all_rounds_add_up(self):
        self.check_hand("PS", "61002100506", "invested", [168, 168, 0, 0, 20])

    def test_uncalled_bet_is_returned(self):
        self.check_hand("PS", "61002010942", "invested", [5, 5])

    def test_all_in_call_stops_at_the_stack_and_dead_blind_counts_once(self):
        self.check_hand("FTP", "26997662312", "invested", [5, 10, 554, 559, 0])

    def test_blind_paid_out_of_turn_is_a_bet(self):
        self.check_hand("PS", "61004273384", "invested", [40, 40, 10, 0])

    def test_heads_up_blinds_in_the_wrong_order(self):
        self.check_hand("IPN", "3427574136", "invested", [10, 10])

    def test_every_hand_adds_up_to_the_winnings_and_the_rake(self):
        for site in phh.SITES.values():
            hands, seats, _ = phh.parse(read(site).encode())
            for hand_id in hands["hand_id"]:
                with self.subTest(site=site, hand=hand_id):
                    pot = sum(column(seats, hand_id, "invested"))
                    rake = pot - sum(column(seats, hand_id, "winnings"))
                    self.assertGreaterEqual(rake, -0.001)
                    self.assertLessEqual(rake, 0.05 * pot)

    def test_vpip_is_true_for_raises_and_calls_only(self):
        self.check_hand("PS", "61002100506", "vpip", [True, True, False, False, True])

    def test_vpip_is_false_for_blinds_that_only_check(self):
        self.check_hand("PTY", "16446619570", "vpip", [False, False, False, False])

    def test_hand_that_does_not_add_up_has_no_invested(self):
        good = read("PS")
        whole = phh.parse(good.encode())
        for winnings in "[999, 0, 0, 0, 0]", "[100, 0, 0, 0, 0]":  # more than the pot, and far less
            with self.subTest(winnings):
                damaged = good.replace("winnings = [354, 0, 0, 0, 0]", f"winnings = {winnings}")
                self.assertNotEqual(damaged, good)
                hands, seats, rejected = phh.parse(damaged.encode())
                self.assertEqual(rejected, [])
                self.assertEqual(hands, whole.hands)
                expected = [
                    None if hand == "61002100506" else value
                    for hand, value in zip(whole.seats["hand_id"], whole.seats["invested"])
                ]
                self.assertEqual(seats["invested"], expected)


if __name__ == "__main__":
    unittest.main()
