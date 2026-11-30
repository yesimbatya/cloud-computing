# 8-K Impact Engine

COMP4651 Cloud Computing and Big Data Systems, HKUST, Fall 2026 · Group 9 · Wide route

When a US company files a Form 8-K (quarterly results, a new CEO, a major deal), its share price often moves the next day. This system measures the market-adjusted reaction to every 8-K filed since 2005 by 300 large US-listed companies (60,792 filings from the 229 that file 8-Ks; the other 71 are foreign companies that report on Form 6-K), and puts each new filing in that context within seconds: "filings like this usually move a stock ±3.5% in a week; this one moved more than 19 in 20 past cases".

![Dashboard](docs/screenshots/2-overview.png)

## Architecture

```mermaid
flowchart LR
    subgraph H["History: once, in batch"]
        A["data/edgar_20y<br/>SEC 8-Ks + daily prices"] --> B["Spark batch job<br/>split by company, regroup by kind of news"]
    end
    subgraph L["New filings: every second"]
        D["Replay producer<br/>(real filings)"] --> E["Kafka<br/>topic: filings"] --> F["Spark Structured Streaming<br/>1-second micro-batches"]
    end
    B -->|"233,145 reactions,<br/>81 statistics"| C[("PostgreSQL")]
    C -->|"reads statistics"| F
    F -->|"writes alerts<br/>(unique key)"| C
    C --> G["Streamlit dashboard<br/>localhost:8501"]
```

The stream never recalculates history: it looks up the stored statistics for the filing's kind of news, so an alert is stored about one second after a filing enters Kafka.

| Technology | Role |
|---|---|
| Apache Spark 4.3 (PySpark) | Batch job: map by company (`cogroup` + `applyInPandas`), shuffle by item code, reduce to 81 statistics rows |
| Apache Kafka 3.9 | Durable, ordered queue for new filings; lets the stream resume after a crash |
| Spark Structured Streaming | Reads Kafka in 1-second micro-batches, joins each filing to its statistics, writes alerts; checkpointed |
| PostgreSQL 16 | Serving store: reactions, statistics, alerts (`ON CONFLICT DO NOTHING` on the alert key) |
| Streamlit | Investor dashboard; checks for new alerts every 4 s |
| Docker Compose | Starts all six services with one command |
| pandas | Single-process reference for the Spark job (correctness check and baseline) |

## Requirements

1. Docker Desktop (or Docker Engine with Compose v2), with at least 6 GB of memory for Docker.
2. About 5 GB of free disk for the images.
3. Free ports 5432 (PostgreSQL), 8501 (dashboard) and 9092 (Kafka).
4. Internet for the first `docker compose build` (Python packages and the Spark–Kafka connector are downloaded into the image). After that, everything runs offline.
5. `make` is optional. Every target is a `docker compose` command; Windows commands are listed below.

## Quick start

```bash
make demo            # build, start PostgreSQL + Kafka + streaming job + dashboard, load the 2005-2026 results
# open http://localhost:8501
make reset-alerts    # empty the alert feed
make replay-recent   # send the last 6 weeks of real filings through Kafka, one every 10 s; pop-ups appear
make test            # 101 tests inside Docker
make down            # stop
```

Windows PowerShell without `make`:

```
docker compose up -d --build postgres kafka stream ui
docker compose run --rm tools python -m runners.spark_batch --data data/edgar_20y --cores 4 --db
docker compose exec postgres psql -U impact -c "TRUNCATE alerts"
docker compose run --rm tools python -m scripts.make_recent_replay --data data/edgar_20y --weeks 6 --out data/replay_recent
docker compose run --rm tools python -m ingest.producer --data data/replay_recent --kafka kafka:19092 --rate 0.1
docker compose run --rm tools python -m pytest -q -rs
```

Without Docker: open `dist/8k-impact-engine-offline.html` in a browser. It is one file with the same data and charts, and needs no server.

### Demo walkthrough

The dashboard opens on 30 Oct 2026, a busy day of quarterly results.

1. A briefing shows the most unusual recent moves. Close it.
2. Three real filings from that day (Starbucks, Meta, Chevron) arrive as pop-ups over the next 30 seconds; a fourth (ExxonMobil) arrives when you press **Simulate the newest filing arriving**.
3. Open a company: its price chart with clickable filings, "How the market reacted to this news before", and how unusual the latest move was.
4. For the real Kafka path, pick an earlier **Demo date** in the sidebar, then run `make reset-alerts` and `make replay-recent`.

## Reproduce every number

All results come from `data/edgar_20y` (frozen on 15 Nov 2026). Integration tests replace the PostgreSQL tables with test data, so run `make batch-real` again after `make test`.

| Command | Output | Supports |
|---|---|---|
| `make batch-real` | PostgreSQL tables | 233,145 reactions (229,761 complete, 2,907 dropped, 477 pending), 81 statistics rows; `results/edgar_20y/item_stats.csv` |
| `make correctness` | `results/edgar_20y/correctness.json` | Q1: pandas = Spark on all 233,145 rows (largest difference 0.0) |
| `make robustness` | `results/edgar_20y/robustness.json`, `robustness.csv` | Q1: CAR recomputed from raw prices for 500 random reactions (all match); Q2: item overlap with results filings, single-item statistics, company-clustered t |
| `python -m bench.raw_vs_adjusted` | `results/edgar_20y/raw_vs_adjusted.csv` | Q3: raw price changes vs market-adjusted reactions |
| `make benchmark-batch` | `results/edgar_20y/bench-batch/measurements.csv` | E1: pandas vs Spark (1 and 2 cores) on 1, 5 and 20 years |
| `make benchmark-stream` | `results/edgar_20y/bench-kafka/measurements.csv` | E3: through Kafka with 1-s batches, typical latency 0.9–1.4 s and slow end (p95) at most 3.1 s at up to 1,000 filing items/s; every item produced exactly one alert |
| `make benchmark-restart` | `results/edgar_20y/bench-kafka/restart-test.json` | E3: stream killed after 1,159 of 3,000 alerts and restarted: 3,000 alerts, 0 lost, 0 duplicated |
| `make benchmark-sustained` | `results/edgar_20y/bench-kafka-sustained/measurements.csv` | E3: 75,000 filing items at 1,000/s for 75 s: p50 0.94 s, p95 1.50 s, no growing backlog |
| `make benchmark-duplicate` | `results/edgar_20y/bench-kafka/duplicate-test.json` | E3: same 1,000 filing items sent twice: 2,000 processed, 1,000 alerts stored |
| `make benchmark-cores` | `results/edgar_20y/bench-batch-laptop/measurements.csv` | E2: Spark on 1–8 cores; on 20 years 8-core Spark 18.6 s vs pandas 27.8 s |
| `make benchmark-kills` | `results/edgar_20y/bench-kafka/restart-test-10-kills.json` | E3: ten random kills, 15,000 of 15,000 alerts, 0 lost, 0 duplicated (all kills fell between batches) |
| `make benchmark-stream-files` | `results/edgar_20y/bench-stream/measurements.csv` | E3 without Kafka (Spark file source), for comparison |
| `make benchmark-queries` | `results/edgar_20y/bench-queries/e4-r*.csv` | E4: statistics requests to PostgreSQL, precomputed vs on demand, 1/10/50 users |
| `make test` | `results/final-tests.txt` | 101 tests passed, 0 skipped |
| `make charts` | `results/edgar_20y/charts/*.png` | Charts drawn from the CSV files above |

`make benchmarks` runs all experiments in order (about 2 hours). Results, run settings and the machine for each are in [results/edgar_20y/BENCHMARKS.md](results/edgar_20y/BENCHMARKS.md) and [docs/ENVIRONMENT.md](docs/ENVIRONMENT.md).

## Code map

| Folder | What it does |
|---|---|
| `core/` | Finance logic in pandas: trading calendar, day 0, returns, CAR, statistics, alerts. Shared by the pandas runner and the Spark job |
| `runners/` | `spark_batch.py` (batch job), `pandas_runner.py` (reference), `spark_stream.py` (streaming job), `publish.py` (transactional load into PostgreSQL) |
| `ingest/` | `producer.py` (replay into Kafka or files), `refresh_live.py` (bring data up to today), `download_data.py` (prices) |
| `storage/` | PostgreSQL schema and helpers; Parquet readers |
| `app/` | `adil_app.py` (Streamlit dashboard), `adil/data.py` (view model, no look-ahead), `adil/web/` (charts, offline shell, fonts, icons) |
| `bench/` | Experiments: `correctness.py` (Q1), `robustness.py` (Q1, Q2), `raw_vs_adjusted.py` (Q3), `batch.py` (E1), `stream_matrix.py` (E3), `queries.py` (E4) |
| `scripts/` | `fetch_edgar_dataset.py` (build the data), `make_recent_replay.py`, `make_sample_data.py` (synthetic test data), `build_offline_html.py` |
| `tests/` | 101 unit and integration tests, including a hand-worked golden fixture |
| `data/` | `edgar_20y/` (real data, 11 MB), `sample/` (synthetic, tests only) |
| `results/edgar_20y/` | Every measurement behind the report, with raw logs |
| `docs/` | [METHODOLOGY.md](docs/METHODOLOGY.md) (finance method and data rules), [ORIGINALITY.md](docs/ORIGINALITY.md) (reused vs our work), [ENVIRONMENT.md](docs/ENVIRONMENT.md) (machines and versions) |

## Data

1. **Filings:** SEC EDGAR submissions API (`data.sec.gov`), every Form 8-K by our companies from 3 Jan 2005 to 13 Nov 2026: 60,792 filings, 77,715 filing items, 27 item codes. SEC data is public.
2. **Prices:** Yahoo Finance through `yfinance`, daily adjusted close to 13 Nov 2026, for 300 companies and SPY. Used here for non-commercial coursework under Yahoo's terms.
3. **Rebuild:** `make fetch-edgar SEC_USER_AGENT="Your Name your.email@example.com"` (about an hour; needs internet). `make refresh-data` adds new filings up to today in `data/live/`, which the dashboard reads when it exists.

## Tests

```bash
make test                 # in Docker, PostgreSQL up: 101 passed, 0 skipped
PYTHONPATH=. python -m pytest -q -rs    # locally, needs PostgreSQL on localhost:5432 (DATABASE_URL)
```

Without PostgreSQL the integration tests are skipped, and `-rs` lists them.

## Known limitations

1. **Single machines:** Spark runs in local mode (up to 8 cores); we did not measure a multi-node cluster or a cloud deployment.
2. **Survivorship bias:** today's 300 large companies and their current tickers.
3. **Simple market adjustment:** stock return minus SPY return (no per-stock beta).
4. **Daily prices:** no intraday reactions.
5. **Kind of news only:** the filing text is not read.
6. **Replay, not a live feed:** the demo replays real filings; `make refresh-data` fetches new ones but does not poll continuously.
7. **No causal claim:** a move after a filing is not proof the filing caused it.

## Troubleshooting

1. **No pop-ups:** with an empty alert feed the app plays the newest filings itself. For the Kafka path run `make reset-alerts`, then `make replay-recent`.
2. **Kafka address:** containers use `kafka:19092`; programs on your computer use `localhost:9092`. Logs: `docker compose logs kafka stream`.
3. **Dashboard shows test data after `make test`:** run `make batch-real`.
4. **Spark cannot bind:** set `SPARK_LOCAL_IP=127.0.0.1`.
