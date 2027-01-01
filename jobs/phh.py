"""Parser for the HandHQ files (.phhs): the bytes of one file in, columns out.

    hands, seats, rejected = parse(data)

`hands` has one entry per hand and `seats` one per player per hand, both as
{column: list of values}, normalized across the six sites. `rejected` lists the
hands that could not be read, so that none disappears silently.

Every file writes the same keys in the same order, apart from a few optional
ones. One regular expression therefore reads the whole file, and the values of
all its hands are converted together. Only a file with something unexpected is
read again hand by hand, which is slower but isolates the bad hands.
"""

import re
from datetime import date, time
from functools import lru_cache
from itertools import chain, repeat
from math import inf
from typing import NamedTuple

# Spark types of the columns. `played_at` holds microseconds since 1970-01-01 in
# the local time of the site, so it is the content of an Arrow timestamp("us").
# PartyPoker mixes several time zones, even in one file: its times are all
# converted to EDT, while `time_zone` keeps the label found in the file.
HANDS_SCHEMA = (
    "site string, hand_id string, played_at timestamp_ntz, time_zone string, table_name string, "
    "small_blind double, big_blind double, antes double, num_players int, board string, showdown boolean"
)
# `position` is the N of the player pN in the file, the order of play after the
# flop: the last one has the button. With more than two players 1 is normally the
# small blind and 2 the big blind. With two, 1 is the big blind.
# `winnings` is what the player collected from the pot and `invested` what they paid
# into it, antes included: the profit is the difference. `invested` is null in the
# hands where the two do not add up. `vpip` tells whether the player put money in by
# choice before the flop: blinds and checks do not count.
SEATS_SCHEMA = (
    "site string, hand_id string, played_at timestamp_ntz, table_name string, big_blind double, "
    "player_id string, seat int, position int, starting_stack double, winnings double, "
    "invested double, vpip boolean, raises int, calls int, folds int, hole_cards string"
)

SITES = {
    "Absolute Poker": "ABS",
    "Full Tilt Poker": "FTP",
    "iPoker Network": "IPN",
    "Ongame Network": "ONG",
    "PokerStars": "PS",
    "PartyPoker": "PTY",
}
# Hours to subtract from the PartyPoker times to obtain EDT, checked on the data:
# hand ids grow with time, so hands with close ids were played together.
PARTY_HOURS_AHEAD = {"EDT": 0, "MDT": -2, "BRT": 1, "BST": 5, "CEST": 6, "MESZ": 6, "EEST": 7, "MSKS": 8, "ICT": 11}
UNKNOWN_TABLE = "HandHQ"  # iPoker gives this name to every table
UNKNOWN_CARDS = "????"

FIELDS = (
    "antes", "blinds_or_straddles", "min_bet", "starting_stacks", "actions", "venue", "time", "day", "month",
    "year", "hand", "seats", "table", "players", "winnings", "time_zone_abbreviation",
)  # fmt: skip
HAND = re.compile(
    r"""\[\d+\]
variant = .*
ante_trimming_status = .*
antes = (.*)
blinds_or_straddles = (.*)
min_bet = (.*)
starting_stacks = (.*)
actions = (.*)
venue = (.*)
time = (.*)
day = (.*)
month = (.*)
year = (.*)
hand = (.*)
seats = (.*)
(?:seat_count = .*\n)?table = (.*)
players = (.*)
(?:finishing_stacks = .*\n)?winnings = (.*)
(?:currency = .*\n)?currency_symbol = .*
(?:time_zone_abbreviation = (.*)\n)?(?:\n|\Z)"""
)
HEADER = re.compile(r"^\[\d+\]\s*$", re.MULTILINE)
HOLE_CARDS = re.compile(r"'d dh p\d+ ([^']*)'")
BOARD_CARDS = re.compile(r"'d db ([^']*)'")
# A raise (player, amount), a call or check (player, ""), or new cards on the board ("", "").
BETS = re.compile(r"'(?:p(\d+) c(?:br ([^' ]+)|c)|d db )")

ROUNDING = 0.01  # by how much the winnings may exceed the pot
MAX_RAKE = 0.1  # share of the pot; above it, the hand was not understood

MAX_PLAYERS = 10
POSITIONS = [range(1, n + 1) for n in range(MAX_PLAYERS + 1)]
RAISE, CALL, FOLD = ([[f"'p{p} {action}" for p in r] for r in POSITIONS] for action in ("cbr ", "cc'", "f'"))

HOUR = 3_600_000_000
DAY = 24 * HOUR
EPOCH = date(1970, 1, 1).toordinal()


class Parsed(NamedTuple):
    hands: dict
    seats: dict
    rejected: list  # one message per hand


def parse(data):
    """Returns the hands and the seats contained in the bytes of a .phhs file."""
    text = data.decode("utf-8", "replace")
    rows = HAND.findall(text)
    if len(rows) == text.count("\n[") + text.startswith("["):  # each hand begins with a line "[n]"
        try:
            return Parsed(*_columns(rows), [])
        except ValueError:
            pass
    return _parse_one_by_one(text)


def _parse_one_by_one(text):
    rows, rejected = [], []
    starts = [m.start() for m in HEADER.finditer(text)]
    for start, end in zip(starts, starts[1:] + [len(text)]):
        lines = text[start:end].split("\n")
        values = dict(line.strip().split(" = ", 1) for line in lines if " = " in line)
        row = tuple(values.get(field, "") for field in FIELDS)
        try:
            _columns([row])
            rows.append(row)
        except ValueError as error:
            rejected.append(f"{lines[0].strip()} hand {values.get('hand')}: {error}")
    return Parsed(*_columns(rows), rejected)


def _columns(rows):
    """Converts the raw values of many hands. Raises ValueError if any of them is wrong."""
    (antes, blinds, min_bets, stacks, actions, venues, times, days, months, years, ids, seat_numbers, tables,
     players, winnings, zones) = zip(*rows) if rows else [()] * len(FIELDS)  # fmt: skip

    counts = [p.count(",") + 1 for p in players]
    if max(counts, default=0) > MAX_PLAYERS:
        raise ValueError("too many players")
    for name, values in (
        ("stacks", stacks),
        ("seats", seat_numbers),
        ("winnings", winnings),
        ("blinds", blinds),
        ("antes", antes),
    ):
        if [v.count(",") + 1 for v in values] != counts:
            raise ValueError(f"{name} and players differ in number")
    if [a.count("'d dh ") for a in actions] != counts:
        raise ValueError("cards dealt and players differ in number")

    site = [SITES.get(_text(v), _text(v)) for v in venues]
    hand_id = [i.strip("'") for i in ids]
    time_zone = [z[1:-1] or None for z in zones]
    played_at = [
        _day(y, m, d) + _time(t) - _ahead(s, z) for y, m, d, t, s, z in zip(years, months, days, times, site, time_zone)
    ]
    table = [_table(t) for t in tables]
    big_blind = [_number(b) for b in min_bets]
    if not all(hand_id):
        raise ValueError("no hand id")

    hands = {
        "site": site,
        "hand_id": hand_id,
        "played_at": played_at,
        "time_zone": time_zone,
        "table_name": table,
        "small_blind": list(map(_small_blind, blinds, big_blind)),
        "big_blind": big_blind,
        "antes": [_total(a) for a in antes],
        "num_players": counts,
        "board": ["".join(BOARD_CARDS.findall(a)) if "'d db " in a else None for a in actions],
        "showdown": [" sm" in a for a in actions],
    }

    raises, calls, folds = [], [], []
    for a, n in zip(actions, counts):
        count = a.count
        raises += map(count, RAISE[n])
        calls += map(count, CALL[n])
        folds += map(count, FOLD[n])

    all_stacks, all_winnings = list(map(float, _items(stacks))), list(map(float, _items(winnings)))
    invested, vpip = [], []
    start = 0
    for a, n, blind, ante in zip(actions, counts, blinds, antes):
        end = start + n
        paid, by_choice = _invested(a, _numbers(blind), _numbers(ante), all_stacks[start:end], all_winnings[start:end])
        invested += paid
        vpip += by_choice
        start = end

    def per_seat(values):
        return list(chain.from_iterable(map(repeat, values, counts)))

    seats = {
        "site": per_seat(site),
        "hand_id": per_seat(hand_id),
        "played_at": per_seat(played_at),
        "table_name": per_seat(table),
        "big_blind": per_seat(big_blind),
        "player_id": [p[1:-1] for p in _items(players)],
        "seat": list(map(int, _items(seat_numbers))),
        "position": list(chain.from_iterable([POSITIONS[n] for n in counts])),
        "starting_stack": [None if s == inf else s for s in all_stacks],
        "winnings": all_winnings,
        "invested": invested,
        "vpip": vpip,
        "raises": raises,
        "calls": calls,
        "folds": folds,
        "hole_cards": [None if c == UNKNOWN_CARDS else c for c in HOLE_CARDS.findall("".join(actions))],
    }
    if len({len(column) for column in seats.values()}) != 1:
        raise ValueError("incomplete seats")
    return hands, seats


def _invested(actions, blinds, antes, stacks, winnings):
    """What each player of a hand paid into the pot, and whether by choice before the flop."""
    n = len(stacks)
    bets = [abs(b) for b in blinds]  # of the current round; a negative blind was paid out of turn
    if n == 2:
        bets.sort(reverse=True)  # some files write the two blinds in the wrong order
    left = [s - a for s, a in zip(stacks, antes)]  # at the start of the round
    totals = [0.0] * n  # of the previous rounds
    vpip = [False] * n
    highest = max(bets)
    before_flop = True
    for player, amount in BETS.findall(actions):
        if not player:
            totals = [t + b for t, b in zip(totals, bets)]
            left = [s - b for s, b in zip(left, bets)]
            bets = [0.0] * n
            highest = 0.0
            before_flop = False
            continue
        i = int(player) - 1
        if not 0 <= i < n:
            raise ValueError(f"action of unknown player p{player}")
        bet = float(amount) if amount else min(highest, left[i])
        if bet > bets[i]:
            bets[i] = bet
            highest = max(highest, bet)
            if before_flop:
                vpip[i] = True

    totals = [t + b for t, b in zip(totals, bets)]
    called = sorted(totals)[-2] if n > 1 else 0.0  # nobody matched more than this
    invested = [round(min(t, called) + a, 2) for t, a in zip(totals, antes)]
    pot = sum(invested)
    if not -ROUNDING <= round(pot - sum(winnings), 4) <= MAX_RAKE * pot:
        return [None] * n, vpip
    return invested, vpip


def _items(lists):
    """All the elements of many lists written as text, such as "[1, 2]" and "[3]"."""
    return ", ".join([v[1:-1] for v in lists]).split(", ") if lists else []


# The same few values come back in most hands, so their conversion is cached.


@lru_cache(maxsize=1024)
def _text(value):
    return value[1:-1]


@lru_cache(maxsize=1024)
def _table(value):
    name = value[1:-1]
    return None if name == UNKNOWN_TABLE else name or None


@lru_cache(maxsize=1024)
def _number(value):
    return float(value)


@lru_cache(maxsize=1024)
def _numbers(values):
    return tuple(map(float, values[1:-1].split(", ")))


@lru_cache(maxsize=1024)
def _total(values):
    return round(sum(map(float, values[1:-1].split(", "))), 2)


@lru_cache(maxsize=1024)
def _small_blind(blinds, big_blind):
    """The small blind, or None if nobody posted it. Negative amounts are blinds paid out of turn."""
    first_two = map(float, blinds[1:-1].split(", ")[:2])
    return next((b for b in first_two if 0 < b < big_blind), None)


@lru_cache(maxsize=1024)
def _day(year, month, day):
    return (date(int(year), int(month), int(day)).toordinal() - EPOCH) * DAY


@lru_cache(maxsize=86_400)
def _time(value):
    t = time.fromisoformat(value)
    return (t.hour * 3600 + t.minute * 60 + t.second) * 1_000_000


@lru_cache(maxsize=1024)
def _ahead(site, time_zone):
    """How far the clock of the hand is ahead of the common time of its site."""
    if site != "PTY":
        return 0
    if time_zone not in PARTY_HOURS_AHEAD:
        raise ValueError(f"unknown PartyPoker time zone {time_zone}")
    return PARTY_HOURS_AHEAD[time_zone] * HOUR
