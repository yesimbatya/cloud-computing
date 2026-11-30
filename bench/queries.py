"""E4: statistics queries to PostgreSQL, precomputed statistics vs the same aggregates computed on demand.

python -m bench.queries --users 1 10 50 --requests 300 --out results/edgar_20y/bench-queries/e4.csv
Each request opens its own connection; the app cache is bypassed.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import time
import numpy as np
import pandas as pd
from storage import db

QUERY = '''SELECT item_code, window_days, count(*)::int AS n, avg(car) AS mean_car,
 percentile_cont(0.5) WITHIN GROUP (ORDER BY car) AS median_car,
 avg(abs(car)) AS mean_abs_car, avg((car>0)::int) AS pct_positive,
 avg(car)/NULLIF(stddev_samp(car)/sqrt(count(*)),0) AS t_stat,
 count(*)<30 AS small_sample, stddev_samp(car)/sqrt(count(*)) AS std_error,
 avg(car)-1.96*stddev_samp(car)/sqrt(count(*)) AS ci95_low,
 avg(car)+1.96*stddev_samp(car)/sqrt(count(*)) AS ci95_high
 FROM car_results WHERE status='complete' AND item_code=%s AND window_days=%s
 GROUP BY item_code, window_days'''


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--users',type=int,nargs='+',default=[1,10,50])
    p.add_argument('--requests',type=int,default=100)
    p.add_argument('--out',type=Path,default=Path('results/e4.csv'))
    args=p.parse_args(argv);args.out.parent.mkdir(parents=True,exist_ok=True)
    with db.connect() as c:
        keys=db.read_sql(c,'SELECT item_code,window_days FROM item_stats ORDER BY 1,2')
        size=int(db.read_sql(c,'SELECT count(*) n FROM car_results').n[0])
    if keys.empty:raise RuntimeError('Publish a dataset before benchmarking')
    def request(pair,mode):
        started=time.perf_counter()
        with db.connect() as c:
            result=db.read_sql(c, 'SELECT * FROM item_stats WHERE item_code=%s AND window_days=%s' if mode=='precomputed' else QUERY,pair)
        return (time.perf_counter()-started)*1000,result
    pairs=list(keys.itertuples(index=False,name=None))
    for pair in pairs:
        _,a=request(pair,'precomputed');_,b=request(pair,'on_demand')
        for col in ['n','mean_car','median_car','mean_abs_car','pct_positive','t_stat','std_error','ci95_low','ci95_high']:
            np.testing.assert_allclose(a[col].astype(float),b[col].astype(float),rtol=1e-8,atol=1e-12,equal_nan=True)
    rows=[]
    for users in args.users:
        for mode in ['precomputed','on_demand']:
            with db.connect() as c:
                before=db.read_sql(c,'SELECT blks_read,blks_hit,temp_bytes FROM pg_stat_database WHERE datname=current_database()').iloc[0]
            started=time.perf_counter()
            with ThreadPoolExecutor(max_workers=users) as pool:
                times=[x[0] for x in pool.map(lambda i: request(pairs[i%len(pairs)],mode), range(args.requests))]
            elapsed=time.perf_counter()-started
            with db.connect() as c:
                after=db.read_sql(c,'SELECT blks_read,blks_hit,temp_bytes FROM pg_stat_database WHERE datname=current_database()').iloc[0]
            rows.append({'mode':mode,'users':users,'car_rows':size,'requests':args.requests,'p50_ms':np.median(times),
                         'p95_ms':np.percentile(times,95),'requests_per_second':args.requests/elapsed,
                         **{k:int(after[k]-before[k]) for k in before.index}})
    pd.DataFrame(rows).to_csv(args.out,index=False)
    print(pd.DataFrame(rows).to_string(index=False))

if __name__=='__main__':main()
