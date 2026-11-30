"""E3 streaming benchmark: real EDGAR filing items replayed at fixed rates, through Kafka or the file source.

    python -m bench.stream_matrix --source kafka --bootstrap kafka:19092 --out results/edgar_20y/bench-kafka
    python -m bench.stream_matrix --source files --out results/edgar_20y/bench-stream

Each (rate, trigger, messages) run starts the unchanged runners.spark_stream job with a fresh checkpoint
(and, for Kafka, a fresh topic), replays the newest filing items and records two latencies:
  build_ms    producer send -> alert built inside Spark (the job's own latency_ms column)
  visible_ms  producer send -> alert row first seen in PostgreSQL by a 0.1 s poller
              (includes the database commit; excludes the dashboard's refresh interval)
With the file source, Spark reads at most 10 files per trigger, so messages are grouped into files of
trigger*rate/10; this adds at most trigger/10 s of buffering.

--restart-test runs the recovery check instead: messages are replayed, the stream process is killed
(SIGKILL) part-way through, restarted on the same checkpoint, and the stored alerts are counted.

--duplicate-test sends the same messages twice through the running stream and checks that the second
copy is processed (the stream's log counts every record) but stored only once.
"""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import threading
import time
import uuid

import pandas as pd

from ingest.producer import DirSink, KafkaSink, iter_messages, replay
from storage import db
from storage.files import load_filings


class Stream:
    def __init__(self, args, trigger, root, tag):
        self.root, self.tag = root, tag
        self.progress = root / "progress.jsonl"
        if args.source == "kafka":
            self.topic = f"bench-{uuid.uuid4().hex[:10]}"
            from kafka import KafkaAdminClient
            from kafka.admin import NewTopic

            admin = KafkaAdminClient(bootstrap_servers=args.bootstrap)
            admin.create_topics([NewTopic(self.topic, num_partitions=4, replication_factor=1)])
            admin.close()
            source = ["--source", "kafka", "--bootstrap", args.bootstrap, "--topic", self.topic]
        else:
            self.incoming = root / "input"
            self.incoming.mkdir()
            source = ["--source", "files", "--input", str(self.incoming)]
        self.cmd = [sys.executable, "-m", "runners.spark_stream", *source, "--checkpoint", str(root / "checkpoint"),
                    "--trigger-seconds", str(trigger), "--progress-log", str(self.progress)]
        self.args, self.trigger, self.proc, self.starts = args, trigger, None, 0

    def start(self, log_dir):
        ready = self.progress.with_suffix(".ready")
        ready.unlink(missing_ok=True)
        self.starts += 1
        log = (log_dir / f"{self.tag}-start{self.starts}.log").open("w")
        self.proc = subprocess.Popen(self.cmd, stdout=log, stderr=subprocess.STDOUT,
                                     env=dict(os.environ, SPARK_LOCAL_IP="127.0.0.1"))
        deadline = time.monotonic() + 300
        while not ready.exists():
            if self.proc.poll() is not None or time.monotonic() > deadline:
                raise RuntimeError(f"stream startup failed; see {log.name}")
            time.sleep(0.1)

    def sink(self, rate):
        if self.args.source == "kafka":
            return KafkaSink(self.args.bootstrap, self.topic)
        return DirSink(self.incoming, per_file=max(1, int(self.trigger * rate / 10)))

    def kill(self):
        self.proc.kill()
        self.proc.wait()

    def stop(self):
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=15)
            except subprocess.TimeoutExpired:
                self.kill()


def reset_alerts():
    with db.connect() as c:
        db.init_schema(c)
        with c.cursor() as cur:
            cur.execute("TRUNCATE alerts")
        c.commit()


def alert_counts():
    with db.connect() as c:
        r = db.read_sql(c, "SELECT count(*) n, count(DISTINCT (accession_no, item_code)) u FROM alerts")
    return int(r.n[0]), int(r.u[0])


def run_one(messages, args, rate, trigger, n, repeat):
    tag = f"{args.source}-rate{rate}-trigger{trigger}-r{repeat}"
    stream = Stream(args, trigger, Path(tempfile.mkdtemp(prefix="stream-matrix-")), tag)
    reset_alerts()
    seen, sent = {}, {}
    try:
        stream.start(args.out)
        sender = threading.Thread(target=lambda: sent.setdefault("n", replay(iter(messages[:n]), stream.sink(rate), rate=rate)))
        start = time.monotonic()
        sender.start()
        while True:
            with db.connect() as c:
                new = db.read_sql(c, "SELECT accession_no, item_code FROM alerts")
            now = pd.Timestamp.now(tz="UTC")
            for key in zip(new.accession_no, new.item_code):
                seen.setdefault(key, now)
            done = not sender.is_alive()
            if done and len(seen) >= sent.get("n", n):
                break
            if done and time.monotonic() - start > n / rate + 120:
                break
            time.sleep(0.1)
        elapsed = time.monotonic() - start
        with db.connect() as c:
            a = db.read_sql(c, "SELECT accession_no, item_code, sent_at, latency_ms FROM alerts")
    finally:
        stream.stop()
    a["seen"] = [seen.get(k) for k in zip(a.accession_no, a.item_code)]
    a["visible_ms"] = (pd.to_datetime(a.seen, utc=True) - pd.to_datetime(a.sent_at, utc=True)).dt.total_seconds() * 1000
    a.to_csv(args.out / f"{tag}-alerts.csv", index=False)
    return {"source": args.source, "repeat": repeat, "rate_per_s": rate, "trigger_s": trigger,
            "sent": sent.get("n"), "received": len(a), "unique_received": int(a[["accession_no", "item_code"]].drop_duplicates().shape[0]),
            "build_p50_ms": a.latency_ms.median(), "build_p95_ms": a.latency_ms.quantile(0.95),
            "visible_p50_ms": a.visible_ms.median(), "visible_p95_ms": a.visible_ms.quantile(0.95),
            "visible_max_ms": a.visible_ms.max(), "throughput_per_s": len(a) / elapsed}


def restart_test(messages, args, rate, n, kill_after, kills=1, seed=0):
    """Kill the stream `kills` times while messages arrive, restarting on the same checkpoint each time.

    A batch that was written to PostgreSQL but not yet committed in the checkpoint is replayed after the
    restart. Such batches are counted two ways: alerts stored at the kill but not yet logged as processed,
    and records logged more than once in total (logged, then killed before the offset commit)."""
    import random
    rng = random.Random(seed)
    tag = f"{args.source}-restart" if kills == 1 else f"{args.source}-restart{kills}"
    stream = Stream(args, 1, Path(tempfile.mkdtemp(prefix="stream-restart-")), tag)
    reset_alerts()
    sent, events, per_kill = {}, [], []
    log = lambda what, **kw: events.append({"t": pd.Timestamp.now(tz="UTC").isoformat(), "event": what, **kw}) or print(events[-1], flush=True)
    logged = lambda: sum(records_processed(args.out / f"{tag}-start{i}.log") for i in range(1, stream.starts + 1))
    try:
        stream.start(args.out)
        log("stream started")
        sender = threading.Thread(target=lambda: sent.setdefault("n", replay(iter(messages[:n]), stream.sink(rate), rate=rate)))
        sender.start()
        log("replay started", messages=n, rate_per_s=rate)
        for k in range(kills):
            time.sleep(kill_after if kills == 1 else rng.uniform(3, 8))
            stored = alert_counts()[0]
            done = logged()
            stream.kill()
            per_kill.append({"kill": k + 1, "alerts_stored": stored, "records_logged": done,
                             "written_not_logged": max(0, stored - done)})
            log("stream killed (SIGKILL)", alerts_stored=stored, records_logged=done)
            time.sleep(3)
            stream.start(args.out)
            log("stream restarted on the same checkpoint")
        sender.join()
        log("replay finished", sent=sent["n"])
        deadline = time.monotonic() + 180
        while alert_counts()[1] < sent["n"] and time.monotonic() < deadline:
            time.sleep(0.5)
        time.sleep(10)
        total, unique = alert_counts()
        log("final count", alerts=total, unique=unique)
    finally:
        stream.stop()
    before = per_kill[0]["alerts_stored"]
    processed = logged()
    replayed = (processed - sent.get("n", 0)) + sum(k["written_not_logged"] for k in per_kill)
    result = {"source": args.source, "rate_per_s": rate, "sent": sent.get("n"), "kills": kills,
              "alerts_when_killed": before, "alerts_after_restart": total, "unique_alerts": unique,
              "lost": sent.get("n", 0) - unique, "duplicates": total - unique,
              "records_logged_total": processed, "records_replayed": replayed,
              "kills_with_replay": sum(1 for k in per_kill if k["written_not_logged"] > 0)}
    if kills == 1:
        result["kill_after_s"] = kill_after
    name = "restart-test.json" if kills == 1 else f"restart-test-{kills}-kills.json"
    (args.out / name).write_text(json.dumps({"result": result, "kills": per_kill, "events": events}, indent=2))
    return result


def records_processed(log_path: Path) -> int:
    return sum(int(n) for n in re.findall(r"records=(\d+)", log_path.read_text(errors="replace")))


def duplicate_test(messages, args, rate, n):
    tag = f"{args.source}-duplicate"
    stream = Stream(args, 1, Path(tempfile.mkdtemp(prefix="stream-duplicate-")), tag)
    reset_alerts()
    events = []
    log = lambda what, **kw: events.append({"t": pd.Timestamp.now(tz="UTC").isoformat(), "event": what, **kw}) or print(events[-1], flush=True)

    def send_and_wait(round_no):
        sent = replay(iter([dict(m) for m in messages[:n]]), stream.sink(rate), rate=rate)
        deadline = time.monotonic() + 120
        while alert_counts()[1] < n and time.monotonic() < deadline:
            time.sleep(0.5)
        time.sleep(10)  # let any batch still in flight finish
        total, unique = alert_counts()
        log(f"round {round_no} sent", sent=sent, alerts=total, unique=unique,
            records_processed=records_processed(args.out / f"{tag}-start1.log"))
        return sent, total, unique

    try:
        stream.start(args.out)
        log("stream started")
        sent1, total1, unique1 = send_and_wait(1)
        sent2, total2, unique2 = send_and_wait(2)
    finally:
        stream.stop()
    processed = records_processed(args.out / f"{tag}-start1.log")
    result = {"source": args.source, "rate_per_s": rate, "messages_per_round": n, "sent_total": sent1 + sent2,
              "records_processed_by_stream": processed, "alerts_after_round_1": total1,
              "alerts_after_round_2": total2, "unique_alerts": unique2,
              "repeats_absorbed": processed - unique2, "duplicates_stored": total2 - unique2, "lost": n - unique2}
    (args.out / "duplicate-test.json").write_text(json.dumps({"result": result, "events": events}, indent=2))
    return result


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--source", choices=["kafka", "files"], default="files")
    p.add_argument("--bootstrap", default="kafka:19092")
    p.add_argument("--data", type=Path, default=Path("data/edgar_20y"))
    p.add_argument("--out", type=Path, default=Path("results/edgar_20y/bench-stream"))
    p.add_argument("--plan", default="10:1:300,100:1:3000,1000:1:10000,100:10:3000", help="rate:trigger_seconds:messages, comma separated")
    p.add_argument("--repeats", type=int, default=3)
    p.add_argument("--restart-test", action="store_true")
    p.add_argument("--restart-messages", type=int, default=3000)
    p.add_argument("--kill-after", type=float, default=12)
    p.add_argument("--kills", type=int, default=1, help="restart test: number of kills at random moments (3-8 s apart)")
    p.add_argument("--duplicate-test", action="store_true")
    p.add_argument("--duplicate-messages", type=int, default=1000)
    args = p.parse_args(argv)
    args.out.mkdir(parents=True, exist_ok=True)
    messages = list(iter_messages(load_filings(args.data / "filing_items.parquet")))[::-1]
    if args.duplicate_test:
        print(json.dumps(duplicate_test(messages, args, 100, args.duplicate_messages)))
        return
    if args.restart_test:
        print(json.dumps(restart_test([dict(m) for m in messages], args, 100, args.restart_messages, args.kill_after, args.kills)))
        return
    rows = []
    for repeat in range(args.repeats):
        for spec in args.plan.split(","):
            rate, trigger, n = (int(x) for x in spec.split(":"))
            rows.append(run_one([dict(m) for m in messages], args, rate, trigger, n, repeat))
            pd.DataFrame(rows).to_csv(args.out / "measurements.csv", index=False)
            print(json.dumps(rows[-1], default=float), flush=True)


if __name__ == "__main__":
    main()
