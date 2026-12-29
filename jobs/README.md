# Jobs

| Job | Reads | Writes | Owner |
|---|---|---|---|
| Loading | raw files | `processed.hands`, `processed.seats` | Antonio |
| Session enrichment | `processed.seats` | `curated.sessions` | Leonardo |
| Fraud analysis: bot-like sessions | `curated.sessions` | `curated` indicators | Leonardo |
| Fraud analysis: collusion | `processed.seats` | `curated` indicators | Antonio |

The catalog is called `lake`. The two data sizes are kept in separate namespaces, for example `lake.reduced.processed.seats` and `lake.full.processed.seats`.
