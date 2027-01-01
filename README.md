# Poker fraud lake

Distributed enrichment and fraud analysis of online poker hand histories.
Project for Large-Scale Data Management, Sapienza, A.Y. 2026/2027, by Antonio Turco and Leonardo Idone.

Three Spark jobs move the hands through a data lake on HDFS (raw files, processed tables, curated results) and rank the sessions that look automated and the pairs of players who may be colluding. Processed and curated data are Iceberg tables.

## Project phases

The phases follow the project proposal (revised on 28 December 2026).

| # | Phase | Result | Owner | Status |
|---|---|---|---|---|
| 1 | **Infrastructure.** HDFS and Spark on three worker nodes, Iceberg catalog, resource limits, single-node baselines | A cluster that starts with one command | Antonio (HDFS, catalog), Leonardo (Spark, limits, baselines) | Set up |
| 2 | **Dataset.** Download of the HandHQ hands, reduced size (100NL, 5.2 GB) and full size (27.8 GB) | Raw layer on HDFS | Antonio | In progress |
| 3 | **Loading job** (raw to processed). Parse the hands, normalize them across the six sites, consolidate the small files | `hands` and `seats` tables, partitioned by site and day | Antonio | To do |
| 4 | **Session enrichment job** (processed to curated). Group the hands of each player, order them in time, start a new session after a long pause | `sessions` table | Leonardo | To do |
| 5 | **Fraud analysis job** (to curated). Rank the sessions far from the typical values of their site and stakes, and the pairs of players who meet more often than chance predicts | Fraud indicators | Leonardo (bots), Antonio (collusion) | To do |
| 6 | **Pilot run** on the reduced size | Final resource limits and time requirement, now 45 minutes | Both | To do |
| 7 | **Experiments.** Baselines and cluster at both sizes; partitioned or unpartitioned tables; replication factor 2 or 3; loss of one worker | Measurements against the two requirements, time and availability | Leonardo (configurations), Antonio (the others) | To do |
| 8 | **Report and presentation**, with a slide on the AI tools used | Exam material | Both | To do |

If time allows: serving the results from MongoDB, labelling the most suspicious sessions with Jev, and injecting artificial frauds to check the analyses.

## Requirements

- Docker with Compose. The containers of the cluster can use up to 16 GB of memory in total. On Windows, WSL must be allowed at least that much: set `memory=20GB` under `[wsl2]` in `%UserProfile%\.wslconfig`, then run `wsl --shutdown` and restart Docker Desktop.
- The dataset, outside this repository (see below).

## Start the cluster

```
docker compose build
docker compose up -d
docker compose exec coordinator submit.sh smoke_test.py
```

The last command writes and reads a small invented table, and prints two lines starting with `OK`.

| Page | Address |
|---|---|
| HDFS | http://localhost:9870 |
| Spark master | http://localhost:8088 |
| Running job | http://localhost:4040 |

`docker compose down` stops the cluster and keeps the data. Adding `-v` also deletes everything stored on HDFS and in the catalog.

## Nodes

| Container | Runs | CPUs | Memory |
|---|---|---|---|
| `worker-1`, `worker-2`, `worker-3` | HDFS DataNode, Spark worker | 2 each | 4 GB each |
| `coordinator` | HDFS NameNode, Spark master, driver | 1.75 | 3.5 GB |
| `catalog` | PostgreSQL, used by the Iceberg JDBC catalog | 0.25 | 0.5 GB |
| `baseline-a` | Spark in local mode, on local disk | 2 | 4 GB |
| `baseline-b` | Spark in local mode, on local disk | 6 | 12 GB |

`coordinator` and `catalog` together are the coordinator node of the proposal. To change the limits of the cluster, copy `.env.example` to `.env`.

The baselines start only by name. Stop the cluster first, so that they do not share the machine:

```
docker compose stop coordinator worker-1 worker-2 worker-3
docker compose up -d baseline-a
docker compose exec baseline-a submit.sh smoke_test.py
```

`submit.sh` gives each job the master, memory, catalog and warehouse of the container it runs in, so the same code runs in every configuration.

## Versions

| Component | Version |
|---|---|
| Spark | 4.1.4 (Java 17, Scala 2.13) |
| Iceberg | 1.12.0 |
| Hadoop | 3.5.0 |
| PostgreSQL | 17.12 |

Spark stays on 4.1 because Iceberg 1.12.0 has no runtime for Spark 4.2.

## Dataset

The hands come from the HandHQ part of [A Dataset of Poker Hand Histories](https://doi.org/10.5281/zenodo.24632964) (CC BY 4.0). The whole archive is 13.9 GB and expands to 256 GB, but the HandHQ files are all in its last 1.9 GB. This script downloads only that part and extracts 27.8 GB:

```
pip install py7zr
python scripts/fetch_handhq.py ../data
```

The files are small (36,210 files of about 0.8 MB), which makes HDFS slow. Merge them before loading them:

```
python scripts/pack_raw.py ../data/handhq ../data/packed
```

Docker mounts the folder in `DATA_DIR`, `../data` by default, on `/data`.

## Where the data is

Two independent choices, both internal by default: the folder the hands are read from, and the place where HDFS and the baselines store their data. Stop the cluster before changing them.

```
python scripts/use_storage.py --data D:/poker-fraud-lake/data
python scripts/use_storage.py --storage D:/poker-fraud-lake/storage
python scripts/use_storage.py --data internal --storage internal
```

Without options, the script shows the current choice and checks that Docker sees the folders. Run it after connecting a drive: Docker shows an empty folder, with no error, if the drive was connected after Docker started.

Each storage folder is a separate lake with its own catalog. Storage on a Windows folder is slower than Docker volumes, so never compare times measured in different places.

## Check

The tests, type check, lint and format check run in a dev image with the same Spark, Java and Python as the cluster. Their settings are in `pyproject.toml`, their versions in `requirements-dev.txt`.

```
docker build -t poker-fraud-lake:check -f docker/dev/Dockerfile .
docker run --rm -v "${PWD}:/repo:ro" poker-fraud-lake:check pytest
docker run --rm -v "${PWD}:/repo:ro" poker-fraud-lake:check pyright
docker run --rm -v "${PWD}:/repo:ro" poker-fraud-lake:check ruff check --no-cache
docker run --rm -v "${PWD}:/repo:ro" poker-fraud-lake:check ruff format --check --no-cache
```

One test reads whole files of the dataset, and is skipped if they are not mounted: add `-v <dataset folder>:/data:ro` to run it.

## Folders

- `docker/`: image of the nodes, HDFS and Spark settings; `docker/dev/` is the image of the check
- `jobs/`: Spark jobs
- `scripts/`: download and preparation of the dataset
- `experiments/`: plan and results of the measurements
- `docs/`: domain, design choices, preliminary benchmarks and course material
- `events/`: Spark event logs, not in git

## Local workflow files

Custom workflow files — agent instructions, tool config, helper scripts, notes — go in
`.git/info/exclude`, separately from the project-global excludes in `.gitignore`.

```gitignore
# .git/info/exclude
AGENTS.md
```
