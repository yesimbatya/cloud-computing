"""Cut the last few weeks of real filings into a small folder the replay producer can send.

    python -m scripts.make_recent_replay --data data/edgar_20y --weeks 6 --out data/replay_recent
    python -m ingest.producer --data data/replay_recent --kafka kafka:19092 --rate 0.1

The filings are real; only the time they arrive is replayed. The dashboard labels them
with their real filing date and moves its demo clock forward as they arrive.
"""
from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

from storage.files import load_filings, write_parquet


def cut(data: Path, weeks: int, out: Path) -> pd.DataFrame:
    f = load_filings(data / "filing_items.parquet").dropna(subset=["ticker"])
    since = f.accepted_at.max() - pd.Timedelta(weeks=weeks)
    recent = f[f.accepted_at >= since].sort_values("accepted_at")
    out.mkdir(parents=True, exist_ok=True)
    write_parquet(recent, out / "filing_items.parquet")
    (out / "LABEL.txt").write_text(f"Replay: last {weeks} weeks of real filings from {data}")
    return recent


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--data", type=Path, default=Path("data/edgar_20y"))
    p.add_argument("--weeks", type=int, default=6)
    p.add_argument("--out", type=Path, default=Path("data/replay_recent"))
    a = p.parse_args(argv)
    r = cut(a.data, a.weeks, a.out)
    start = (r.day0.min() - pd.Timedelta(days=1)).date() if len(r) else None
    print(f"{len(r)} filing items from {r.accepted_at.min()} to {r.accepted_at.max()}")
    print(f"Tip: set the dashboard's demo date to {start} before starting the replay.")


if __name__ == "__main__":
    main()
