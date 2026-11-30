# Environment

Two machines produced the results. Every result file says which run it came from.

## Machine A: 2-core Linux workspace (no Docker)

Used for: E1 batch benchmark, E3 file-source benchmark and E4 query benchmark (15 Nov 2026); Q1 correctness (15 and 28 Nov 2026); Q3 raw vs adjusted (28 Nov 2026); local test run (`results/final-tests-local.txt`).

| Item | Value |
|---|---|
| CPU | Intel Xeon @ 2.10 GHz, 2 logical CPUs |
| RAM | 7.8 GB |
| OS | Ubuntu 24.04.5 LTS, Linux kernel 6.18 |
| Python | 3.13.18 |
| Java | OpenJDK 21.0.12 |
| Spark | PySpark 4.3.0, local mode (`local[1]`, `local[2]`), 16 shuffle partitions, Arrow enabled |
| PostgreSQL | 16.15 |
| Python packages | pandas 3.0.5, NumPy 2.5.3, PyArrow 26.0.1, psycopg 3.3.9, kafka-python 3.0.13, Streamlit 1.67.0 (as pinned in `requirements.txt`) |
| Kafka | not available on this machine (file-source streaming only; Kafka runs on Machine B) |

## Machine B: laptop with Docker Desktop

Used for: the Docker build and end-to-end run, the test run inside Docker (`results/final-tests.txt`), E2 (batch on 1–8 cores), the E3 Kafka benchmark and the Kafka restart tests (`results/edgar_20y/bench-kafka/`). Raw logs: `results/laptop-run/`.

| Item | Value |
|---|---|
| CPU | 13th Gen Intel Core i9-13900H, 14 cores, 20 logical CPUs |
| RAM | 31.8 GB |
| OS | Windows 11 Home |
| Docker | Docker Desktop 4.99.0, Engine 29.9.3, Compose v5.7.0 |
| Docker VM | WSL2 (kernel 6.18.58.1), 20 CPUs, 15.5 GB RAM available to containers |
| Software in containers | as in the table below; Python, Spark and package versions match Machine A because both install from the same `requirements.txt` |

Full output: `results/laptop-run/environment.log`.

## Containers (both machines use the same definitions)

| Service | Image | Role |
|---|---|---|
| postgres | `postgres:16` | Database |
| kafka | `apache/kafka:3.9.0` (KRaft, one broker) | Message queue, topic `filings`, 4 partitions |
| kafka-init | `apache/kafka:3.9.0` | Creates the topic |
| stream, ui, tools | built from `Dockerfile` (`python:3.13-slim-trixie`, OpenJDK 21, `requirements.txt`, Spark–Kafka connector 4.3.0) | Streaming job, dashboard, one-off jobs |
