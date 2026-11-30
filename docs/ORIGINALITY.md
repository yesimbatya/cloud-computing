# Reused components and our own work

## Reused (not written by us)

| Component | Version | What we use it for | Licence |
|---|---|---|---|
| Apache Spark (PySpark) | 4.3.0 | Batch job (`applyInPandas`, cogroup), Structured Streaming | Apache 2.0 |
| Spark–Kafka connector | `spark-sql-kafka-0-10_2.13:4.3.0` | Reading the Kafka topic in the streaming job | Apache 2.0 |
| Apache Kafka | 3.9.0 (`apache/kafka` image) | Message queue for new filings | Apache 2.0 |
| PostgreSQL | 16 (`postgres:16` image) | Serving store: reactions, statistics, alerts | PostgreSQL Licence |
| pandas, NumPy, PyArrow | 3.0.5, 2.5.3, 26.0.1 | Dataframes and Parquet | BSD / Apache 2.0 |
| Streamlit, Altair | 1.67.0, 6.3.0 | Dashboard framework | Apache 2.0 / BSD |
| psycopg | 3.3.9 | PostgreSQL client | LGPL 3.0 |
| kafka-python | 3.0.13 | Kafka producer and admin client | Apache 2.0 |
| yfinance | 1.8.0 | Downloading daily prices | Apache 2.0 |
| pytest, matplotlib, psutil | 9.1.1, 3.10.8, 7.2.2 | Tests, charts, memory sampling | MIT / PSF / BSD |
| Docker, Docker Compose | — | Packaging and running the stack | Apache 2.0 |
| Geist Sans and Geist Mono fonts | — | Dashboard typography (`app/adil/web/fonts/`) | SIL Open Font Licence |
| Phosphor Icons | — | 14 dashboard icons (`app/adil/web/icons/`) | MIT |
| SEC EDGAR data | — | 8-K filings (public domain US government data) | — |
| Yahoo Finance data | — | Daily adjusted prices, for this non-commercial course project | Yahoo terms of use |

No code was copied from other projects. The event-study method follows the standard textbook definition (MacKinlay, 1997).

## Our own work

Line counts are from `wc -l` on 29 Nov 2026 and include blank lines.

| Folder | Files | Lines | What we wrote |
|---|---|---|---|
| `core/` | 10 | 433 | The finance logic: trading calendar from SPY, day-0 rules, daily and abnormal returns, CAR with complete / pending / dropped status, statistics per item code, alert building, item names, co-reporting map |
| `runners/` | 4 | 313 | Spark batch job (cogroup by company, `applyInPandas`, regroup by item code), pandas reference runner, Spark Structured Streaming job (Kafka or file source, checkpoints, idempotent writes with retries), transactional publish to PostgreSQL |
| `ingest/` | 3 | 288 | Replay producer (Kafka or files, fixed rate), live refresh from EDGAR, price download |
| `storage/` | 2 | 147 | PostgreSQL schema and helpers (`COPY`, `ON CONFLICT DO NOTHING`), typed Parquet readers |
| `app/` | 10 | 1,859 | Streamlit dashboard, view model with no look-ahead, custom chart components (JavaScript/CSS), offline HTML shell |
| `bench/` | 6 | 640 | Experiments: correctness and independent recomputation (Q1), single-item robustness (Q2), raw vs adjusted (Q3), batch matrix (E1, E2), streaming matrix, sustained run, restart, ten-kill and duplicate tests (E3), query benchmark (E4) |
| `scripts/` | 4 | 430 | Dataset builder from SEC EDGAR and Yahoo, recent-filings replay cut, synthetic test data, offline HTML build |
| `tests/` | 20 | 965 | 101 unit and integration tests, including a hand-worked golden fixture |
| Build and run | — | — | `Dockerfile`, `docker-compose.yml` (6 services), `Makefile` |

Total: about 5,100 lines of our own Python, JavaScript, CSS and HTML.

## Use of AI tools

The group used AI assistants to help build the project and fix bugs. The group reviewed the code, ran every experiment, and checked every reported number against the saved results in `results/edgar_20y/`.
