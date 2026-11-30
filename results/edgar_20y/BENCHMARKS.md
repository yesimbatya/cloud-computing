# Benchmarks on data/edgar_20y (300 companies, 2005–2026)

Two machines were used (details in `docs/ENVIRONMENT.md`):

1. **Machine A**, a 2-core Linux machine without Docker (15 Nov 2026): batch (section 1), file-source streaming (section 2b) and statistics queries to PostgreSQL (section 3).
2. **Machine B**, a laptop running the full Docker Compose stack (29 Nov 2026): the batch on 1–8 cores (section 1b) and all Kafka runs (sections 2a, 2c and 2e–2h).

The model and runners are the same on both. Charts: `charts/` (made by `charts/make_charts.py`).

## 1. Batch: pandas vs Spark across data sizes and cores

`python -m bench.batch --data data/edgar_20y --years 1 5 20 --cores 1 2 --partitions 16 --repeats 3`

Wall time per run includes Python and Spark start-up, the calculation, and writing results. Every run's output was checked against the first run (identical to 1e-9). Raw: `bench-batch/measurements.csv`.

| Data (last N years) | Filings | pandas | Spark, 1 core | Spark, 2 cores | Peak memory, pandas / Spark 2 cores |
|---|---|---|---|---|---|
| 1 year | 2,760 | 3.6 s | 21.9 s | 19.6 s | 0.16 / 1.07 GB |
| 5 years | 13,670 | 10.8 s | 29.0 s | 24.1 s | 0.23 / 1.10 GB |
| 20 years | 55,716 | 35.6 s | 55.7 s | 41.0 s | 0.35 / 1.80 GB |

Medians of 3 runs; the spread between runs was at most 2.3 s.

1. pandas is faster at every size we could test on 2 cores, but Spark's gap shrinks from 16.1 s (1 year) to 5.4 s (20 years).
2. A straight line through the three points gives:
   - pandas: about 2 s fixed cost plus 6.0 s per 10,000 filings
   - Spark on 2 cores: about 19 s fixed cost (start-up and task scheduling) plus 4.0 s per 10,000 filings
   - Spark on 1 core: about 20 s fixed cost plus 6.4 s per 10,000 filings
3. **Estimated** break-even for Spark on 2 cores is around 80,000–85,000 filings, about 1.5× the 20-year data (55,716 filings). This is an extrapolation, not a measurement.
4. Going from 1 to 2 cores makes Spark 1.36× faster on 20 years (55.7 s to 41.0 s). On 1 core Spark never catches pandas: it has the same per-filing cost plus the start-up.
5. Spark uses 5–7× more memory than pandas here (the JVM plus Python workers).

## 1b. E2: the batch on 1, 2, 4 and 8 cores (Machine B, Docker)

`make benchmark-cores` (`python -m bench.batch --years 1 5 20 --cores 1 2 4 8 --partitions 16 --repeats 3`), 29 Nov 2026. Raw: `bench-batch-laptop/measurements.csv`. Every run's output matched the first.

| Years | Filings | pandas | Spark 1 core | 2 cores | 4 cores | 8 cores |
|---|---|---|---|---|---|---|
| 1 | 2,760 | 5.5 s | 29.4 s | 21.0 s | 19.9 s | 20.7 s |
| 5 | 13,670 | 9.3 s | 25.0 s | 18.9 s | 16.8 s | 14.5 s |
| 20 | 55,716 | 27.8 s | 44.1 s | 29.5 s | 21.9 s | 18.6 s |

Medians of 3 runs. Speed-up over one-core Spark on 20 years: 1.5× (2 cores), 2.0× (4), 2.4× (8); at most 1.7× on smaller data. Peak memory on 20 years: pandas 0.38 GB, Spark 1.17 GB (1 core) to 2.26 GB (8 cores).

1. On 20 years, Spark on 4 or 8 cores is faster than pandas: the crossover that section 1 extrapolates for Machine A is measured here, on different hardware.
2. A straight line through the three sizes gives Spark about 18 s of fixed cost on 2, 4 and 8 cores; more cores shrink only the per-filing part. The fixed cost limits the speed-up on one machine.

## 2. Streaming: real filings replayed through Spark Structured Streaming

How latency is measured, for every run below:

1. **Messages:** the newest real EDGAR filing items, replayed at a fixed rate.
2. **Latency** runs from the producer's send time to the moment the alert row is first seen in PostgreSQL by a poller that checks every 0.1 s, so it includes the database commit. It excludes the dashboard's own refresh, which checks for alerts every 4 s.
3. **Each setting was repeated 3 times;** the tables show the median of the 3 runs, with the range of the p50 in brackets.

### 2a. Through Kafka (Machine B, Docker)

`make benchmark-stream`, which runs `python -m bench.stream_matrix --source kafka --repeats 3` inside the `tools` container. Each run uses a fresh Kafka topic. Raw: `bench-kafka/measurements.csv`; full log: `../laptop-run/kafka-benchmark.log`.

| Rate (items/s) | Batch interval | Messages | Typical latency (p50) | Slow end (p95) | Worst | Throughput | Received |
|---|---|---|---|---|---|---|---|
| 10 / s | 1 s | 300 | 1.4 s (1.35–1.38) | 2.8 s | 3.9 s | 9.6 / s | all |
| 100 / s | 1 s | 3,000 | 0.9 s (0.89–0.90) | 2.1 s | 3.0 s | 94.6 / s | all |
| 1,000 / s | 1 s | 10,000 | 1.1 s (0.97–1.21) | 3.1 s | 3.4 s | 869.5 / s | all |
| 100 / s | 10 s | 3,000 | 5.3 s (5.26–5.70) | 10.2 s | 11.4 s | 80.2 / s | all |

1. With 1-second batches, the typical alert lands in about 1 second and the slow end stays near 3 seconds, including at 1,000 filing items per second. All of EDGAR files roughly 1,300 8-Ks a week (our 229 companies about 50), far below these rates.
2. The runs are short: at 1,000 per second each run sends 10,000 items in 10 seconds, and the measured rate is 831–870 alerts per second. Part of the gap is the last batch finishing after sending stops (the 100/s runs measure 94–96/s for the same reason); the sustained run in 2e shows the job keeps up.
3. The batch interval, not the load, sets the delay: 10-second batches give about 5 s typical and 10 s at the slow end.
4. Every message produced exactly one alert in all 12 runs (`sent = unique_received`).

### 2b. File source, no Kafka (Machine A)

`make benchmark-stream-files`. Kept for comparison: these are the numbers shown in the presentation on 19 Nov, before the Kafka run. The file source reads at most 10 files per batch, so messages are written in files of trigger × rate / 10; that adds up to 0.1 × the trigger interval of buffering, which the latencies include. Raw: `bench-stream/measurements.csv`.

| Rate (items/s) | Batch interval | Messages | Typical latency (p50) | Slow end (p95) | Worst | Received |
|---|---|---|---|---|---|---|
| 10 / s | 1 s | 300 | 1.7 s (0.8–1.8) | 2.2 s | 2.3 s | all |
| 100 / s | 1 s | 3,000 | 1.8 s (1.0–1.8) | 2.3 s | 2.9 s | all |
| 1,000 / s | 1 s | 10,000 | 2.7 s (2.0–2.7) | 3.3 s | 3.4 s | all |
| 100 / s | 10 s | 3,000 | 6.1 s (5.9–6.7) | 10.3 s | 12.7 s | all |

The two sources were measured on different machines, so the gap between them (Kafka is 0.5–1.6 s faster at p50) mixes the source with the hardware. Both show the same pattern: the batch interval sets the delay.

### 2c. Restart test through Kafka (Machine B)

`make benchmark-restart`. Result: `bench-kafka/restart-test.json`.

1. 3,000 filing items sent through Kafka at 100 per second.
2. After 12 s the stream job was killed with SIGKILL, with 1,159 alerts stored.
3. It was restarted on the same checkpoint while the producer kept sending.
4. Final count: **3,000 alerts, 3,000 unique, 0 lost, 0 duplicated.**
5. The stream logs show 1,159 records processed before the kill (batches 0–10) and 1,841 after (batches 11–15), exactly 3,000. The kill fell between two batches, so no item was processed twice in this run: it shows that nothing is lost. That a replayed batch is absorbed by the unique key (accession_no, item_code) with `ON CONFLICT DO NOTHING` is shown by the integration test `test_replay_and_retry_are_idempotent`, which writes the same batch twice through the stream's write path against PostgreSQL.

### 2e. Sustained 1,000 per second through Kafka (Machine B)

`make benchmark-sustained` (`--plan 1000:1:75000 --repeats 1`), 29 Nov 2026. Raw: `bench-kafka-sustained/`.

75,000 real filing items sent at 1,000 per second for 75 s, one-second trigger. All 75,000 produced exactly one alert. Overall: p50 0.94 s, p95 1.50 s, max 3.43 s, 970 alerts/s over the run including start-up and the final batch. Latency by 15-second slice of the run:

| Seconds | Items | p50 | p95 | Max |
|---|---|---|---|---|
| 0–15 | 15,000 | 0.99 s | 3.00 s | 3.43 s |
| 15–30 | 15,000 | 0.88 s | 1.36 s | 1.64 s |
| 30–45 | 15,000 | 0.92 s | 1.40 s | 1.54 s |
| 45–60 | 15,000 | 0.91 s | 1.39 s | 1.56 s |
| 60–75 | 15,000 | 0.99 s | 1.51 s | 2.33 s |

Latency does not grow after warm-up, and the last alert was stored 2.2 s after the last item was sent, so the stream keeps up with 1,000 per second on this laptop.

### 2f. Duplicate test through Kafka (Machine B)

`make benchmark-duplicate`, 29 Nov 2026. Result: `bench-kafka/duplicate-test.json`.

The same 1,000 filing items were sent through Kafka twice (100 per second, the stream running throughout). The stream's log counts 2,000 records processed; the alerts table held 1,000 alerts after round 1 and still 1,000 after round 2. All 1,000 repeats were absorbed by the unique key: 0 stored twice, 0 lost.

### 2g. Ten random kills through Kafka (Machine B)

`make benchmark-kills`, 29 Nov 2026. Result: `bench-kafka/restart-test-10-kills.json`.

15,000 items sent at 100 per second; the stream was killed with SIGKILL ten times at random intervals of 3–8 s and restarted on the same checkpoint each time. Final: 15,000 alerts, 15,000 unique, 0 lost, 0 duplicated. At every kill the stored alerts equalled the records already logged as processed (`kills` in the JSON), and the logged records total 15,000: all ten kills fell between batches, so no batch was replayed. Each batch finishes in a small part of its one-second interval. Together with the single kill in 2c, 11 kills, none mid-batch: these runs show that nothing is lost after a crash; absorption of a replayed batch is shown by the duplicate test (2f) and `test_replay_and_retry_are_idempotent`.

### 2h. End-to-end check (Machine B)

With the full stack running, 10 recent real filings were sent through Kafka (the same two steps as `make replay-recent`: `scripts.make_recent_replay`, then `ingest.producer --kafka`); 10 alerts were stored (`../laptop-run/live-path-through-kafka.log`).

## 3. Statistics requests to PostgreSQL (E4): precomputed vs computed on demand

`python -m bench.queries --users 1 10 50 --requests 300` (3 runs)

1. PostgreSQL holds 233,145 reactions.
2. Each request opens a connection and reads the statistics for one event type and window. "Precomputed" reads the stored row. "On demand" computes it with SQL over the reactions.
3. Both modes return identical numbers (checked before timing).

Raw: `bench-queries/e4-r*.csv`.

| Users at once | Precomputed p95 | On demand p95 | Precomputed req/s | On demand req/s |
|---|---|---|---|---|
| 1 | 4.9 ms | 13.9 ms | 252 | 145 |
| 10 | 38.3 ms | 76.6 ms | 409 | 255 |
| 50 | 158.5 ms | 254.0 ms | 418 | 264 |

Medians of 3 runs. Precomputing cuts slow-end time by 38–65% and serves 1.6–1.7× more requests per second.

## 4. Limits of these measurements

1. They ran on single machines, not a cluster. Spark's advantage is meant to come from many machines, which we did not test.
2. Kafka ran as one broker with 4 partitions and no replication, inside Docker on a laptop. A production deployment would use several brokers.
3. There were 3 repetitions per setting. The run-to-run spread is reported, but there's no formal confidence interval.
4. The break-even point (about 80,000–85,000 filings on Machine A) is a straight-line estimate beyond the data we measured.
