# 8-K Impact Engine (COMP4651 Group 9). Run `make help` for the list of targets.
DATA ?= data/edgar_20y
RATE ?= 10
RUN  = docker compose run --rm tools

.PHONY: help demo up batch-real batch reset-alerts replay-recent replay down test test-local sample \
        refresh-data fetch-edgar offline-html benchmarks benchmark-batch benchmark-queries \
        benchmark-stream benchmark-stream-files benchmark-restart benchmark-sustained benchmark-duplicate benchmark-cores benchmark-kills charts correctness robustness

help:           ## show this list
	@grep -E '^[a-z-]+:.*##' Makefile | sed 's/:.*## /\t/'

demo: up batch-real  ## full demo: start the stack, load the 2005-2026 results, dashboard at http://localhost:8501


up:             ## start PostgreSQL, Kafka, the streaming job and the dashboard
	docker compose up -d --build postgres kafka stream ui

batch-real:     ## Spark batch on data/edgar_20y: every reaction and the 81 statistics, loaded into PostgreSQL
	$(RUN) python -m runners.spark_batch --data data/edgar_20y --cores 4 --db

batch:          ## Spark batch on DATA (default data/edgar_20y)
	$(RUN) python -m runners.spark_batch --data $(DATA) --cores 4 --db

reset-alerts:   ## clear the alert feed before a demo
	docker compose exec postgres psql -U impact -c "TRUNCATE alerts"

replay-recent:  ## replay the last 6 weeks of real filings into Kafka, one every 10 s
	$(RUN) python -m scripts.make_recent_replay --data $(or $(ADIL_DATA),data/edgar_20y) --weeks 6 --out data/replay_recent
	$(RUN) python -m ingest.producer --data data/replay_recent --kafka kafka:19092 --rate 0.1

replay:         ## send 300 filings from DATA into Kafka at RATE per second
	$(RUN) python -m ingest.producer --data $(DATA) --kafka kafka:19092 --rate $(RATE) --limit 300

down:           ## stop everything
	docker compose down

test:           ## all tests inside Docker (unit + Spark + PostgreSQL)
	docker compose up -d postgres
	$(RUN) python -m pytest -q -rs

test-local:     ## tests on your own Python (needs PostgreSQL on localhost:5432)
	PYTHONPATH=. python -m pytest -q -rs

sample:         ## rebuild the SYNTHETIC test dataset in data/sample
	docker compose run --rm --no-deps --build tools python scripts/make_sample_data.py --out data/sample

refresh-data:   ## download new 8-Ks and prices up to today into data/live (internet; set SEC_USER_AGENT)
	docker compose run --rm -e SEC_USER_AGENT="$(SEC_USER_AGENT)" tools python -m ingest.refresh_live --base data/edgar_20y --out data/live

fetch-edgar:    ## rebuild data/edgar_20y from SEC EDGAR and Yahoo Finance (internet; set SEC_USER_AGENT)
	docker compose run --rm --no-deps tools python -m scripts.fetch_edgar_dataset --ua "$(SEC_USER_AGENT)"

offline-html:   ## build the one-file offline copy of the dashboard into dist/
	docker compose run --rm --no-deps -v ./dist:/app/dist tools python -m scripts.build_offline_html

benchmarks: correctness benchmark-batch benchmark-queries benchmark-stream benchmark-restart charts  ## run every experiment (about 2 h)

correctness:    ## Q1: pandas reference vs Spark on every row of data/edgar_20y
	$(RUN) python -m bench.correctness --data data/edgar_20y --out results/edgar_20y/correctness.json

robustness:     ## Q1/Q2: CAR recomputed from raw prices; item overlap; single-item filings; clustered t
	$(RUN) python -m bench.robustness --data data/edgar_20y --results results/edgar_20y

benchmark-batch: ## E1: pandas vs Spark on the last 1/5/20 years, 3 repeats
	$(RUN) python -m bench.batch --data $(DATA) --years 1 5 20 --cores 1 2 4 --partitions 16 --repeats 3 --out results/edgar_20y/bench-batch

benchmark-queries: ## E4: statistics queries, precomputed vs on demand, 1/10/50 users (after batch-real)
	$(RUN) python -m bench.queries --users 1 10 50 --requests 300 --out results/edgar_20y/bench-queries/e4.csv

benchmark-stream: ## E3: streaming through Kafka at 10/100/1,000 filing items/s, 1 s and 10 s batches, 3 repeats
	docker compose up -d postgres kafka
	docker compose stop stream
	$(RUN) python -m bench.stream_matrix --source kafka --bootstrap kafka:19092 --data $(DATA) --repeats 3 --out results/edgar_20y/bench-kafka

benchmark-restart: ## E3: kill the stream job mid-run, restart it, check no alert is lost or doubled (Kafka)
	docker compose up -d postgres kafka
	docker compose stop stream
	$(RUN) python -m bench.stream_matrix --source kafka --bootstrap kafka:19092 --data $(DATA) --restart-test --out results/edgar_20y/bench-kafka

benchmark-sustained: ## E3: 75,000 filings through Kafka at 1,000/s for 75 s, to check the stream keeps up
	docker compose up -d postgres kafka
	docker compose stop stream
	$(RUN) python -m bench.stream_matrix --source kafka --bootstrap kafka:19092 --data $(DATA) --plan 1000:1:75000 --repeats 1 --out results/edgar_20y/bench-kafka-sustained

benchmark-cores: ## E2: the batch with Spark on 1, 2, 4 and 8 cores, 1/5/20 years, 3 repeats
	$(RUN) python -m bench.batch --data $(DATA) --years 1 5 20 --cores 1 2 4 8 --partitions 16 --repeats 3 --out results/edgar_20y/bench-batch-laptop

benchmark-kills: ## E3: kill the stream ten times at random moments while 15,000 items arrive through Kafka
	docker compose up -d postgres kafka
	docker compose stop stream
	$(RUN) python -m bench.stream_matrix --source kafka --bootstrap kafka:19092 --data $(DATA) --restart-test --kills 10 --restart-messages 15000 --out results/edgar_20y/bench-kafka

benchmark-duplicate: ## E3: send the same 1,000 filing items twice through Kafka; the second copy must be absorbed
	docker compose up -d postgres kafka
	docker compose stop stream
	$(RUN) python -m bench.stream_matrix --source kafka --bootstrap kafka:19092 --data $(DATA) --duplicate-test --out results/edgar_20y/bench-kafka

benchmark-stream-files: ## E3 without Kafka: Spark reads files (no Kafka needed)
	$(RUN) python -m bench.stream_matrix --source files --data $(DATA) --repeats 3 --out results/edgar_20y/bench-stream

charts:         ## redraw the charts in results/edgar_20y/charts from the CSV files
	$(RUN) python results/edgar_20y/charts/make_charts.py
