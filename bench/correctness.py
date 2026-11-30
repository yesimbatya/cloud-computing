"""Q1 correctness: run the pandas reference and the Spark batch job on the same data and compare every row.

    python -m bench.correctness --data data/edgar_20y --out results/edgar_20y/correctness.json
"""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time

import pandas as pd

KEY = ["accession_no", "item_code", "window_days"]


def run(cmd):
    start = time.monotonic()
    subprocess.run([sys.executable, "-m", *cmd], check=True)
    return round(time.monotonic() - start, 1)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--data", type=Path, default=Path("data/edgar_20y"))
    p.add_argument("--cores", type=int, default=2)
    p.add_argument("--out", type=Path, default=Path("results/edgar_20y/correctness.json"))
    args = p.parse_args(argv)
    tmp = Path(tempfile.mkdtemp(prefix="correctness-"))
    pandas_s = run(["runners.pandas_runner", "--data", str(args.data), "--out", str(tmp / "pandas")])
    spark_s = run(["runners.spark_batch", "--data", str(args.data), "--out", str(tmp / "spark"), "--cores", str(args.cores)])
    pc, sc = pd.read_parquet(tmp / "pandas" / "car_results.parquet"), pd.read_parquet(tmp / "spark" / "car_results")
    m = pc.merge(sc, on=KEY, how="outer", suffixes=("_pandas", "_spark"), indicator=True)
    both = m[m._merge == "both"]
    ps, ss = pd.read_parquet(tmp / "pandas" / "item_stats.parquet"), pd.read_parquet(tmp / "spark" / "item_stats")
    st = ps.merge(ss, on=["item_code", "window_days"], suffixes=("_pandas", "_spark"))
    result = {
        "data": str(args.data),
        "checked_at": pd.Timestamp.now(tz="UTC").isoformat(timespec="seconds"),
        "rows_pandas": len(pc), "rows_spark": len(sc), "rows_matched": len(both),
        "status_counts": {k: int(v) for k, v in pc.status.value_counts().items()},
        "status_identical": bool((both.status_pandas == both.status_spark).all()),
        "max_abs_car_difference": float((both.car_pandas - both.car_spark).abs().max()),
        "stats_rows_pandas": len(ps), "stats_rows_spark": len(ss),
        "stats_n_identical": bool((st.n_pandas == st.n_spark).all()),
        "stats_max_abs_mean_difference": float((st.mean_car_pandas - st.mean_car_spark).abs().max()),
        "seconds_pandas": pandas_s, "seconds_spark": spark_s, "spark_cores": args.cores,
    }
    result["all_rows_match"] = (result["rows_pandas"] == result["rows_spark"] == result["rows_matched"]
                                and result["status_identical"] and result["max_abs_car_difference"] < 1e-12)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=2))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
