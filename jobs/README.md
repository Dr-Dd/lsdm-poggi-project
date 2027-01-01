# Jobs

| Job | Reads | Writes | Owner |
|---|---|---|---|
| Loading | raw files | `processed.hands`, `processed.seats` | Antonio |
| Session enrichment (`sessions.py`) | `processed.seats` | `curated.sessions` | Leonardo |
| Fraud analysis: anomalous sessions (`anomalous_sessions.py`) | `curated.sessions` | `curated.anomalous_sessions` | Leonardo |
| Fraud analysis: win rate (`win_rate.py`) | `processed.seats` | `curated.win_rate` | Leonardo |
| Fraud analysis: collusion (`collusion.py`) | `processed.seats` | `curated.collusion` | Antonio |

The catalog is called `lake`. The two data sizes are kept in separate namespaces, for example `lake.reduced.processed.seats` and `lake.full.processed.seats`.

The jobs below take the size (`reduced` or `full`) as first argument, and each run replaces their table. The formulas are in [indicatori.md](../docs/dominio/indicatori.md).

## Sessions

```
docker compose exec coordinator submit.sh sessions.py reduced --pause 30
```

A pause longer than `--pause` minutes (default 30) starts a new session. `curated.sessions` has one row per session, all levels together:

| Column | Meaning |
|---|---|
| `site`, `player_id`, `session` | The key; `session` counts from 1 for each player |
| `started_at`, `ended_at` | Start of the first and of the last hand |
| `big_blind`, `levels` | Level with the most hands (the higher one if tied), and number of levels |
| `hands` | Number of hands |
| `duration_minutes` | From `started_at` to `ended_at` |
| `hands_per_hour` | Null if the duration is 0 |
| `tables` | Tables at the same time: different tables in each 5 minutes, averaged. Null on iPoker, which has no table names |
| `vpip` | Share of hands where the player put money in by choice before the flop |
| `blocks` | Complete blocks of 100 hands |
| `regularity` | `R` of formula 4: about 1 if the VPIP varies by chance, 0 if it never varies. Null with fewer than 2 blocks, or if `vpip` is 0 or 1 |

## Anomalous sessions

```
docker compose exec coordinator submit.sh anomalous_sessions.py reduced --min-hands 100 --min-blocks 5
```

Run it after `sessions.py`. Sessions with fewer than `--min-hands` hands are left out of the medians and of the ranking. Regularity counts only with at least `--min-blocks` blocks. `curated.anomalous_sessions` has the key, times, level, hands and attributes of each session, and:

| Column | Meaning |
|---|---|
| `duration_score`, `hands_per_hour_score`, `tables_score`, `regularity_score` | How far each attribute is from the median, on the suspicious side; 0 on the other side, null if the attribute is missing |
| `attributes` | How many of them are not null |
| `score` | Their mean |
| `group_sessions` | Sessions compared, same site and level. With few of them the score means little |
| `rank` | Position within site and level, 1 is the most anomalous; ties share it |

A high score means an anomalous session, not a bot: a professional who plays for hours on many tables also gets one. Constant play raises `score` only a little, so sort by `regularity_score` to look for it.

## Win rate

```
docker compose exec coordinator submit.sh win_rate.py reduced --min-hands 1000
```

`curated.win_rate` has one row per site and player with at least `--min-hands` hands where `invested` is known, the only ones used:

| Column | Meaning |
|---|---|
| `hands` | Hands used |
| `mean_net`, `std_net` | Mean and standard deviation of the profit, in big blinds per hand |
| `z` | Formula 5. Null if the standard deviation is 0 |

## Collusion

```
docker compose exec coordinator submit.sh collusion.py reduced --min-hands 200
```

`--min-hands` (default 200) is the minimum number of shared hands of a pair in the output; it does not change the scores. `curated.collusion` has one row per site and pair of players:

| Column | Meaning |
|---|---|
| `site`, `player_a`, `player_b` | The pair, with `player_a < player_b` |
| `shared_hands` | Hands played together |
| `known_hands` | Those with a known profit (`invested` not null), the only ones used for the money |
| `shared_tables`, `expected_tables` | Tables in common, counted per hour, and how many chance predicts. Null on iPoker, which has no table names |
| `net_flow` | Big blinds passed from `player_a` to `player_b`; negative in the other direction |
| `meeting_score` | Formula 1: the pair meets too often |
| `flow_score` | Formula 2: chips go in one direction. Same sign as `net_flow`; null if the two never exchanged chips |
| `joint_gain` | Formula 3: big blinds per hand the pair wins together, beyond what each wins without the other. Null if a player has no hands without the other |

To rank by chip flow in both directions, sort by `abs(flow_score)` descending.
