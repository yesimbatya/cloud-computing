"""E1/E2: batch matrix. Each backend runs in a fresh child process.

python -m bench.batch --data data/edgar_20y --years 1 5 20 --cores 1 2 4 --partitions 16 --repeats 3
Times include interpreter, Spark startup, calculation and equivalent Parquet writes.
Memory is sampled aggregate RSS of the process tree (shared pages may count twice).
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import pandas as pd
import psutil
from storage.files import load_filings, load_prices, write_parquet


def measure(cmd, log):
    start = time.perf_counter()
    peak = 0
    cpu = {}
    env = dict(os.environ, SPARK_LOCAL_IP=os.environ.get('SPARK_LOCAL_IP','127.0.0.1'))
    with log.open('w') as out:
        p = subprocess.Popen(cmd, stdout=out, stderr=subprocess.STDOUT, env=env)
        while p.poll() is None:
            rss = 0
            try:
                processes = [psutil.Process(p.pid), *psutil.Process(p.pid).children(recursive=True)]
                for proc in processes:
                    try:
                        rss += proc.memory_info().rss
                        t = proc.cpu_times()
                        cpu[proc.pid] = max(cpu.get(proc.pid,0), t.user+t.system)
                    except psutil.Error: pass
            except psutil.Error: pass
            peak = max(peak, rss)
            time.sleep(.05)
    elapsed = time.perf_counter()-start
    return {'seconds':elapsed, 'peak_tree_rss_mb':peak/1024**2,
            'tree_cpu_seconds':sum(cpu.values()), 'cpu_equivalents':sum(cpu.values())/elapsed,
            'exit_code':p.returncode}


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--data',type=Path,required=True)
    p.add_argument('--out',type=Path,default=Path('results/batch'))
    p.add_argument('--years',type=int,nargs='+',default=[1,5,20])
    p.add_argument('--cores',type=int,nargs='+',default=[1,2,4,8])
    p.add_argument('--partitions',type=int,nargs='+',default=[4,16])
    p.add_argument('--repeats',type=int,default=3)
    args=p.parse_args(argv);args.out.mkdir(parents=True,exist_ok=True)
    f=load_filings(args.data/'filing_items.parquet'); rows=[]
    (args.out/'config.json').write_text(json.dumps({'args':{k:str(v) for k,v in vars(args).items()},
        'python':sys.version,'platform':__import__('platform').platform(),'logical_cpus':os.cpu_count(),
        'data_sha256':{name:hashlib.sha256((args.data/name).read_bytes()).hexdigest() for name in ['filing_items.parquet','prices.parquet']},
        'method':'fresh processes, end-to-end wall time incl startup and writes; sampled tree RSS, 50ms'},indent=2))
    snapshot_path=args.data/'SNAPSHOT.json'
    snapshot=json.loads(snapshot_path.read_text()) if snapshot_path.exists() else {}
    end=pd.Timestamp(snapshot['end'],tz='UTC')+pd.Timedelta(days=1) if snapshot else f.accepted_at.max().normalize()+pd.Timedelta(days=1)
    coverage_start=pd.Timestamp(snapshot['start'],tz='UTC') if snapshot else f.accepted_at.min()

    for years in args.years:
        begin=end-pd.DateOffset(years=years)
        if coverage_start > begin+pd.Timedelta(days=10):
            print(f'SKIP {years} years: insufficient input coverage');continue
        part=f[f.accepted_at >= begin]
        data=args.out/f'input-{years}y';data.mkdir(exist_ok=True)
        write_parquet(part,data/'filing_items.parquet')
        target=data/'prices.parquet'
        if target.is_symlink(): target.unlink()
        prices=load_prices(args.data/'prices.parquet')
        lo=(begin-pd.Timedelta(days=14)).tz_localize(None)
        hi=(end+pd.Timedelta(days=60)).tz_localize(None)
        write_parquet(prices[(prices.date>=lo) & (prices.date<hi)],target)
        configs=[('pandas',1,1)]+[('spark',c,n) for c in args.cores for n in args.partitions]
        reference=None
        for repeat in range(args.repeats):
            for backend,cores,partitions in configs:
                tag=f'{years}y-{backend}-{cores}c-{partitions}p-r{repeat}'
                out=args.out/tag
                module='runners.pandas_runner' if backend=='pandas' else 'runners.spark_batch'
                cmd=[sys.executable,'-m',module,'--data',str(data),'--out',str(out)]
                if backend=='spark':cmd+=['--cores',str(cores),'--partitions',str(partitions)]
                m=measure(cmd,args.out/(tag+'.log'))
                if m['exit_code']==0:
                    file=out/('car_results.parquet' if backend=='pandas' else 'car_results')
                    got=pd.read_parquet(file).sort_values(['accession_no','item_code','window_days']).reset_index(drop=True)
                    got['day0']=pd.to_datetime(got.day0).astype('datetime64[ns]')
                    got['drop_reason'] = got.drop_reason.astype(object).where(got.drop_reason.notna(), None)
                    if reference is None:reference=got
                    else:pd.testing.assert_frame_equal(got,reference,check_dtype=False,rtol=1e-9,atol=1e-12)
                rows.append({'backend':backend,'years':years,'cores':cores,'partitions':partitions,'repeat':repeat,
                    'filings':part.accession_no.nunique(),'filing_items':len(part),
                    'filings_per_second':part.accession_no.nunique()/m['seconds'],**m})
                pd.DataFrame(rows).to_csv(args.out/'measurements.csv',index=False)
                print(tag,m,flush=True)

if __name__=='__main__':main()
