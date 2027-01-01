# Jobs

| Job | Reads | Writes | Owner |
|---|---|---|---|
| Loading | raw files | `processed.hands`, `processed.seats` | Antonio |
| Session enrichment | `processed.seats` | `curated.sessions` | Leonardo |
| Fraud analysis: bot-like sessions | `curated.sessions` | `curated` indicators | Leonardo |
| Fraud analysis: collusion (`collusion.py`) | `processed.seats` | `curated.collusion` | Antonio |

The catalog is called `lake`. The two data sizes are kept in separate namespaces, for example `lake.reduced.processed.seats` and `lake.full.processed.seats`.

## Collusion

```
docker compose exec coordinator submit.sh collusion.py reduced --min-hands 200
```

The size is `reduced` or `full`. `--min-hands` (default 200) is the minimum number of shared hands of a pair in the output; it does not change the scores. Each run replaces `curated.collusion`, which has one row per site and pair of players:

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

To rank by chip flow in both directions, sort by `abs(flow_score)` descending. The formulas are in [indicatori.md](../docs/dominio/indicatori.md).
