# Q1: pandas vs Spark on data/edgar_20y

`make correctness` (or `python -m bench.correctness --data data/edgar_20y --cores 2`) runs the pandas reference and the Spark batch job on the same data and joins the outputs on (accession_no, item_code, window_days). Raw result: `correctness.json`.

Latest run: 28 Nov 2026, on the final code (2-core Linux machine, see `docs/ENVIRONMENT.md`).

1. Rows: pandas 233,145, Spark 233,145, matched 233,145. None missing on either side.
2. Status identical on every row: 229,761 complete, 2,907 dropped (2,160 missing price, 747 under $1), 477 pending.
3. Largest absolute CAR difference: 0.0.
4. Statistics: 81 rows on both sides, identical counts; largest difference in a mean CAR 1.7e-18 (floating-point rounding).
5. Time: pandas 50.5 s, Spark (local[2]) 49.4 s, each including start-up and writing Parquet.

The same result was obtained on 15 Nov 2026 before the code cleanup, so the cleanup did not change any reaction.

The automated tests check the same property on synthetic data and on a hand-worked golden fixture (`tests/integration/test_spark_batch.py`, `tests/unit/test_pipeline.py`).

## Separate check of the formula

Both runners call the same per-company function, so the comparison above shows that the distributed execution is correct, not that the formula is. `make robustness` (`bench/robustness.py`) therefore recomputes CAR for 500 randomly drawn complete reactions (seed 1) straight from the raw adjusted closes with plain pandas, using none of the pipeline's code. Result (29 Nov 2026, `robustness.json`): 500 of 500 match, largest absolute difference 0.0.
