"""Tests of the HandHQ parser. Run with: python -m unittest discover tests

The files in tests/data hold real hands of the six sites, chosen for their
unusual cases and numbered again, from "A Dataset of Poker Hand Histories"
(https://doi.org/10.5281/zenodo.24632964, CC BY 4.0).
The last test reads a few whole files from DATA_DIR (default ../data) and is
skipped if the dataset is not there.
"""

import ast
import os
import random
import sys
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "jobs"))

import phh  # noqa: E402

EXCERPTS = ROOT / "tests" / "data"
DATASET = Path(os.environ.get("DATA_DIR", ROOT.parent / "data")) / "handhq"
FILES_PER_SITE = 2
UTC_OFFSETS = {"EDT": -4, "MDT": -6, "BRT": -3, "BST": 1, "CEST": 2, "MESZ": 2, "EEST": 3, "MSKS": 4, "ICT": 7}


def rows(columns):
    return [dict(zip(columns, values)) for values in zip(*columns.values())]


def wall_clock(microseconds):
    return datetime(1970, 1, 1) + timedelta(microseconds=microseconds)


def slow_invested(h):
    """What each player paid in, and whether by choice before the flop, one action at a time."""
    n = len(h["players"])
    blinds = [abs(b) for b in h["blinds_or_straddles"]]
    if n == 2:
        blinds = [max(blinds), min(blinds)]
    rounds = [dict(enumerate(blinds, 1))]  # the bets of each player, round by round
    vpip = set()
    for who, what, *rest in (a.split() for a in h["actions"]):
        if (who, what) == ("d", "db"):
            rounds.append(dict.fromkeys(range(1, n + 1), 0))
        if what not in ("cbr", "cc"):
            continue
        p, bets = int(who[1:]), rounds[-1]
        if what == "cbr":
            bet = float(rest[0])
        else:
            bet = max(bets.values())
            stack = h["starting_stacks"][p - 1]
            if stack is not None:
                bet = min(bet, stack - h["antes"][p - 1] - sum(r[p] for r in rounds[:-1]))
        if bet > bets[p]:
            bets[p] = bet
            if len(rounds) == 1:
                vpip.add(p)
    totals = [sum(r[p] for r in rounds) for p in range(1, n + 1)]
    called = sorted(totals)[-2]
    invested = [round(min(t, called) + ante, 2) for t, ante in zip(totals, h["antes"])]
    rake = sum(invested) - sum(h["winnings"])
    if not -0.01 <= round(rake, 4) <= 0.1 * sum(invested):
        invested = [None] * n
    return invested, [p in vpip for p in range(1, n + 1)]


def slow_parse(text, site):
    """The same result as phh.parse, as rows, obtained in the most literal way."""
    hands, seats = [], []
    for line in text.split("\n"):
        if line.startswith("["):
            hands.append({})
        elif line:
            key, value = line.split(" = ", 1)
            if key == "time":
                value = repr(value)
            elif key == "ante_trimming_status":
                continue
            hands[-1][key] = ast.literal_eval(value.replace("inf", "None") if "stacks" in key else value)

    hand_rows = []
    for h in hands:
        n, bb = len(h["players"]), h["min_bet"]
        actions = [a.split() for a in h["actions"]]
        dealt = {a[2]: a[3] for a in actions if a[:2] == ["d", "dh"]}
        played_at = datetime(h["year"], h["month"], h["day"], *map(int, h["time"].split(":")))  # pyright: ignore[reportArgumentType]
        if site == "PTY":
            played_at += timedelta(hours=UTC_OFFSETS["EDT"] - UTC_OFFSETS[h["time_zone_abbreviation"]])
        common = {
            "site": site,
            "hand_id": str(h["hand"]),
            "played_at": played_at,
            "table_name": None if site == "IPN" else h["table"],
            "big_blind": bb,
        }
        small = [b for b in h["blinds_or_straddles"][:2] if 0 < b < bb]
        hand_rows.append(
            common
            | {
                "time_zone": h.get("time_zone_abbreviation"),
                "small_blind": small[0] if small else None,
                "antes": round(sum(h["antes"]), 2),
                "num_players": n,
                "board": "".join(a[2] for a in actions if a[:2] == ["d", "db"]) or None,
                "showdown": any(a[1] == "sm" for a in actions),
            }
        )
        invested, vpip = slow_invested(h)
        for i in range(n):
            mine = [a[1] for a in actions if a[0] == f"p{i + 1}"]
            seats.append(
                common
                | {
                    "player_id": h["players"][i],
                    "seat": h["seats"][i],
                    "position": i + 1,
                    "starting_stack": h["starting_stacks"][i],
                    "winnings": h["winnings"][i],
                    "invested": invested[i],
                    "vpip": vpip[i],
                    "raises": mine.count("cbr"),
                    "calls": mine.count("cc"),
                    "folds": mine.count("f"),
                    "hole_cards": None if dealt[f"p{i + 1}"] == "????" else dealt[f"p{i + 1}"],
                }
            )
    return hand_rows, seats


class ParserTest(unittest.TestCase):
    maxDiff = None

    def check_file(self, path, site):
        data = path.read_bytes()
        # A real file must never need the slower reading, hand by hand.
        with mock.patch.object(phh, "_parse_one_by_one", side_effect=AssertionError("slow path used")):
            hands, seats, rejected = phh.parse(data)
        self.assertEqual(rejected, [])
        for columns, schema in (hands, phh.HANDS_SCHEMA), (seats, phh.SEATS_SCHEMA):
            self.assertEqual(list(columns), [c.split()[0] for c in schema.split(", ")])
            self.assertEqual(len({len(v) for v in columns.values()}), 1)

        # No hand lost, one seat per player, no player or seat taken twice.
        written = [line for line in data.decode().split("\n") if line.startswith("hand = ")]
        self.assertEqual(hands["hand_id"], [w[len("hand = ") :].strip("'") for w in written])
        self.assertEqual(len(set(hands["hand_id"])), len(written))
        self.assertEqual(sum(hands["num_players"]), len(seats["hand_id"]))
        for column in "player_id", "seat", "position":
            self.assertEqual(len(set(zip(seats["hand_id"], seats[column]))), len(seats["hand_id"]), column)
        self.assertLessEqual(max(seats["folds"]), 1)

        # Every value is the one found by the slow parser.
        for columns, expected in zip((hands, seats), slow_parse(data.decode(), site)):
            columns["played_at"] = [wall_clock(t) for t in columns["played_at"]]
            for name, values in columns.items():
                self.assertEqual(values, [row[name] for row in expected], name)
        return hands, seats

    def test_excerpts(self):
        for site in phh.SITES.values():
            with self.subTest(site=site):
                self.check_file(EXCERPTS / f"{site}.phhs", site)

    def test_known_hand(self):
        hands, seats, _ = phh.parse((EXCERPTS / "IPN.phhs").read_bytes())
        hand = rows(hands)[2]
        self.assertEqual(wall_clock(hand.pop("played_at")), datetime(2009, 7, 7, 0, 8, 51))
        self.assertEqual(
            hand,
            {
                "site": "IPN",
                "hand_id": "3427569956",
                "time_zone": None,
                "table_name": None,
                "small_blind": 5.0,
                "big_blind": 10.0,
                "antes": 0.0,
                "num_players": 5,
                "board": "2d2s8dAd6h",
                "showdown": True,
            },
        )
        fourth = [s for s in rows(seats) if s["hand_id"] == "3427569956"][3]
        self.assertEqual(wall_clock(fourth.pop("played_at")), datetime(2009, 7, 7, 0, 8, 51))
        self.assertEqual(
            fourth,
            {
                "site": "IPN",
                "hand_id": "3427569956",
                "table_name": None,
                "big_blind": 10.0,
                "player_id": "LF6oqOas7LLJ1+Sq5r3gDQ",
                "seat": 5,
                "position": 4,
                "starting_stack": 254.97,
                "winnings": 521.94,
                "invested": 254.97,
                "vpip": True,
                "raises": 1,
                "calls": 0,
                "folds": 0,
                "hole_cards": "9cAs",
            },
        )

    def test_tenth_player_is_not_the_first(self):
        _, seats, _ = phh.parse((EXCERPTS / "IPN.phhs").read_bytes())
        first, tenth = [s for s in rows(seats) if s["hand_id"] == "3427380776" and s["position"] in (1, 10)]
        self.assertEqual((first["raises"], first["folds"]), (0, 1))
        self.assertGreaterEqual(tenth["raises"], 1)

    def test_partypoker_times_are_converted_to_edt(self):
        hands, seats, _ = phh.parse((EXCERPTS / "PTY.phhs").read_bytes())
        self.assertEqual(set(hands["time_zone"]), set(UTC_OFFSETS))
        # Written as 02:26:36 of 14 July, Moscow summer time.
        for columns in hands, seats:
            moscow = columns["played_at"][columns["hand_id"].index("16481021884")]
            self.assertEqual(wall_clock(moscow), datetime(2009, 7, 13, 18, 26, 36))

    def test_unknown_partypoker_zone_is_rejected(self):
        good = (EXCERPTS / "PTY.phhs").read_text()
        hands, _, rejected = phh.parse(good.replace("'MSKS'", "'XYZ'").encode())
        self.assertEqual(len(hands["hand_id"]), good.count("\nhand = ") - 1)
        self.assertEqual(len(rejected), 1)
        self.assertIn("XYZ", rejected[0])

    def test_other_sites_keep_their_own_time(self):
        ongame = (EXCERPTS / "ONG.phhs").read_text()
        first = next(line for line in ongame.split("\n") if line.startswith("time = "))
        hands, _, _ = phh.parse(ongame.encode())
        self.assertEqual(str(wall_clock(hands["played_at"][0]).time()), first[len("time = ") :])

    def test_bad_hands_are_rejected_one_by_one(self):
        good = (EXCERPTS / "PS.phhs").read_text()
        total = good.count("\nhand = ")
        damages = {
            "missing key": ("winnings = ", "lost = "),
            "missing player": ("seats = [", "seats = [1, "),
            "wrong number": ("winnings = [", "winnings = [x"),
            "impossible date": ("month = 7", "month = 13"),
            "cards not dealt": ("'d dh p1 ", "'d xx p1 "),
            "no hand id": (next(x for x in good.split("\n") if x.startswith("hand = ")), "hand = ''"),
        }
        for name, (old, new) in damages.items():
            with self.subTest(name):
                hands, seats, rejected = phh.parse(good.replace(old, new, 1).encode())
                self.assertEqual(len(rejected), 1)
                self.assertTrue(rejected[0].startswith("[1] hand "), rejected)
                whole = phh.parse(good.encode())
                self.assertEqual(hands["hand_id"], whole.hands["hand_id"][1:])
                self.assertEqual(len(hands["hand_id"]), total - 1)
                self.assertEqual(sum(hands["num_players"]), len(seats["hand_id"]))

    def test_unexpected_layout_gives_the_same_result(self):
        for site in phh.SITES.values():
            good = (EXCERPTS / f"{site}.phhs").read_text()
            expected = phh.parse(good.encode())
            changed = {
                "Windows line ends": good.replace("\n", "\r\n"),
                "new key": good.replace("venue = ", "event = 'x'\nvenue = "),
                "no final newline": good.rstrip("\n"),
                "no blank lines": good.replace("\n\n", "\n"),
            }
            for name, text in changed.items():
                with self.subTest(name, site=site):
                    self.assertEqual(phh.parse(text.encode()), expected)

    def test_empty_file(self):
        hands, seats, rejected = phh.parse(b"")
        self.assertEqual((set(map(len, hands.values())), set(map(len, seats.values())), rejected), ({0}, {0}, []))

    @unittest.skipUnless(DATASET.is_dir(), "dataset not found")
    def test_sample_of_the_dataset(self):
        choice = random.Random(2009)
        for site in phh.SITES.values():
            folders = sorted(DATASET.glob(f"{site}-*"))
            self.assertTrue(folders, site)
            for folder in choice.sample(folders, FILES_PER_SITE):
                path = choice.choice(sorted(folder.glob("*/*.phhs")))
                with self.subTest(path=str(path.relative_to(DATASET))):
                    self.check_file(path, site)


if __name__ == "__main__":
    unittest.main()
