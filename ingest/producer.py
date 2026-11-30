"""Replay producer: sends historical filings as a live stream, at a chosen rate.

    # into Kafka (Docker):
    python -m ingest.producer --data data/sample --kafka kafka:19092 --rate 20
    # into JSON files, for the local file-source stream:
    python -m ingest.producer --data data/sample --out-dir data/stream_in --rate 0
"""
from __future__ import annotations

import argparse
import json
import os
import time
import uuid
from pathlib import Path

import pandas as pd

from storage.files import load_filings

FIELDS = ["accession_no", "cik", "ticker", "item_code", "accepted_at"]


def iter_messages(filings: pd.DataFrame):
    """One message per filing item, in the order the filings were accepted."""
    ordered = filings.dropna(subset=["ticker"]).sort_values(["accepted_at", "accession_no", "item_code"])
    for row in ordered[FIELDS].itertuples(index=False):
        msg = dict(zip(FIELDS, row))
        msg["accepted_at"] = pd.Timestamp(msg["accepted_at"]).isoformat()
        yield msg


class KafkaSink:
    def __init__(self, bootstrap: str, topic: str):
        from kafka import KafkaProducer

        self.topic = topic
        self.pending = []
        self.producer = KafkaProducer(
            bootstrap_servers=bootstrap,
            value_serializer=lambda m: json.dumps(m).encode(),
            key_serializer=lambda k: k.encode(),
        )

    def send(self, msg: dict):
        self.pending.append(self.producer.send(self.topic, key=msg["ticker"], value=msg))
        if len(self.pending) >= 1000:
            self._confirm()

    def _confirm(self):
        for future in self.pending:
            future.get(timeout=30)
        self.pending.clear()

    def close(self):
        self.producer.flush()
        self._confirm()
        self.producer.close()


class DirSink:
    """Writes JSON-lines files. Each file appears atomically, as Spark's file source requires."""

    def __init__(self, out_dir: Path, per_file: int = 50):
        self.out_dir, self.per_file, self.buffer = Path(out_dir), per_file, []
        self.out_dir.mkdir(parents=True, exist_ok=True)

    def send(self, msg: dict):
        self.buffer.append(msg)
        if len(self.buffer) >= self.per_file:
            self._flush()

    def _flush(self):
        if not self.buffer:
            return
        name = f"{time.time_ns()}-{uuid.uuid4().hex[:6]}.json"
        tmp = self.out_dir / f".{name}.tmp"
        tmp.write_text("\n".join(json.dumps(m) for m in self.buffer) + "\n")
        os.replace(tmp, self.out_dir / name)
        self.buffer = []

    def close(self):
        self._flush()


def replay(messages, sink, rate: float, limit: int | None = None) -> int:
    """Send messages at `rate` per second (0 = as fast as possible). Adds the send time to each one."""
    start = time.perf_counter()
    sent = 0
    for msg in messages:
        if limit is not None and sent >= limit:
            break
        if rate > 0:
            wait = start + sent / rate - time.perf_counter()
            if wait > 0:
                time.sleep(wait)
        msg["sent_at"] = pd.Timestamp.now(tz="UTC").isoformat()
        sink.send(msg)
        sent += 1
    sink.close()
    return sent


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--data", type=Path, default=Path("data/sample"))
    p.add_argument("--rate", type=float, default=20.0, help="messages per second; 0 = no limit")
    p.add_argument("--limit", type=int)
    p.add_argument("--kafka", help="bootstrap servers, e.g. kafka:19092")
    p.add_argument("--topic", default="filings")
    p.add_argument("--out-dir", type=Path, help="write JSON files instead of Kafka")
    args = p.parse_args(argv)

    sink = KafkaSink(args.kafka, args.topic) if args.kafka else DirSink(args.out_dir or Path("data/stream_in"))
    n = replay(iter_messages(load_filings(args.data / "filing_items.parquet")), sink, args.rate, args.limit)
    print(f"sent {n:,} messages")


if __name__ == "__main__":
    main()
