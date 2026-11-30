"""Speed layer on Spark Structured Streaming. Stateless.

Each micro-batch of new filings is joined to the precomputed `item_stats`
table and written to `alerts`. No future prices are needed, so there is no
state and no watermark.

    # in Docker, reading Kafka:
    python -m runners.spark_stream --source kafka --bootstrap kafka:19092 --topic filings
    # locally, reading JSON files written by the producer:
    python -m runners.spark_stream --source files --input data/stream_in --once
"""
from __future__ import annotations

import argparse
import logging
import time
import psycopg
import pyspark
from pathlib import Path
from pyspark.sql.streaming import StreamingQueryListener

import pandas as pd
from pyspark.sql import SparkSession
from pyspark.sql import functions as F

from core.alerts import build_alerts
from storage import db

MESSAGE_SCHEMA = (
    "accession_no string, cik string, ticker string, item_code string, accepted_at string, sent_at string"
)
SPARK_VERSION = pyspark.__version__  # must match the installed pyspark version
KAFKA_PACKAGE = f"org.apache.spark:spark-sql-kafka-0-10_2.13:{SPARK_VERSION}"


def handle_batch(messages: pd.DataFrame, load_stats, write_alerts) -> int:
    """One micro-batch: pure apart from the two functions passed in. Returns the number of alerts."""
    if messages.empty:
        return 0
    alerts = build_alerts(messages, load_stats(), processed_at=pd.Timestamp.now(tz="UTC"))
    write_alerts(alerts)
    return len(alerts)


def _load_stats():
    with db.connect() as conn:
        return db.read_sql(conn, "SELECT * FROM item_stats")


def _write_alerts(alerts: pd.DataFrame):
    for attempt in range(3):
        try:
            with db.connect() as conn:
                db.append_rows(conn, "alerts", alerts)
            return
        except psycopg.OperationalError:
            logging.exception("Alert write failed, attempt %s/3", attempt + 1)
            if attempt == 2:
                raise  # Spark must not checkpoint a failed batch.
            time.sleep(0.25 * 2 ** attempt)


def build_stream(spark: SparkSession, args):
    if args.source == "kafka":
        raw = (
            spark.readStream.format("kafka")
            .option("kafka.bootstrap.servers", args.bootstrap)
            .option("subscribe", args.topic)
            .option("startingOffsets", "earliest")
            .option("maxOffsetsPerTrigger", args.max_events)
            .load()
        )
        return raw.select(F.from_json(F.col("value").cast("string"), MESSAGE_SCHEMA).alias("m")).select("m.*")
    return spark.readStream.schema(MESSAGE_SCHEMA).option("maxFilesPerTrigger", 10).json(args.input)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source", choices=["kafka", "files"], default="kafka")
    p.add_argument("--bootstrap", default="kafka:19092")
    p.add_argument("--topic", default="filings")
    p.add_argument("--input", default="data/stream_in")
    p.add_argument("--checkpoint", default="data/checkpoints/stream")
    p.add_argument("--cores", type=int, default=2)
    p.add_argument("--trigger-seconds", type=float, default=1.0, help="micro-batch interval (experiment E3)")
    p.add_argument("--once", action="store_true", help="process what is available, then stop (tests)")
    p.add_argument("--max-events", type=int, default=10000, help="Kafka records per batch; bounds driver collection")
    p.add_argument("--progress-log", type=Path, help="append Spark progress JSON for E3 offsets/throughput")
    args = p.parse_args(argv)
    logging.basicConfig(level=logging.INFO)

    builder = SparkSession.builder.master(f"local[{args.cores}]").appName("impact-stream")
    if args.source == "kafka":
        builder = builder.config("spark.jars.packages", KAFKA_PACKAGE)
    spark = builder.config("spark.sql.shuffle.partitions", 4).getOrCreate()

    with db.connect() as conn:
        db.init_schema(conn)

    def consume(batch, batch_id):
        try:
            n = handle_batch(batch.toPandas(), _load_stats, _write_alerts)
            logging.info("batch=%s records=%s", batch_id, n)
        except Exception:
            logging.exception("batch=%s failed; checkpoint will not advance", batch_id)
            raise

    writer = build_stream(spark, args).writeStream.foreachBatch(
        consume
    ).option("checkpointLocation", args.checkpoint)
    writer = writer.trigger(availableNow=True) if args.once else writer.trigger(processingTime=f"{args.trigger_seconds} seconds")
    if args.progress_log:
        args.progress_log.parent.mkdir(parents=True, exist_ok=True)
        class Progress(StreamingQueryListener):
            def onQueryStarted(self, event):
                args.progress_log.with_suffix(".ready").write_text(str(event.id))
            def onQueryProgress(self, event):
                with args.progress_log.open("a") as f:
                    f.write(event.progress.json + "\n")
            def onQueryTerminated(self, event):
                logging.info("query terminated: %s", event.exception)
            def onQueryIdle(self, event):
                pass
        spark.streams.addListener(Progress())
    query = writer.start()
    try:
        query.awaitTermination()
    finally:
        spark.stop()


if __name__ == "__main__":
    main()
