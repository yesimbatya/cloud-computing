import pandas as pd, glob, matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt, numpy as np
from pathlib import Path
R=str(Path(__file__).resolve().parents[1])+"/"
C1,C2,C3="#2a78d6","#eb6834","#1baf7a"; INK="#0b0b0b"; INK2="#52514e"; GRID="#e6e5e1"
plt.rcParams.update({"font.size":13,"axes.edgecolor":GRID,"axes.labelcolor":INK2,"xtick.color":INK2,"ytick.color":INK2,"text.color":INK})
def style(ax):
    for s in ["top","right","left"]: ax.spines[s].set_visible(False)
    ax.yaxis.grid(True,color=GRID,lw=1); ax.set_axisbelow(True); ax.tick_params(length=0)
def bars(ax,groups,series,width=.26):
    x=np.arange(len(groups))
    for i,(name,vals,col,fmt) in enumerate(series):
        off=(i-(len(series)-1)/2)*width
        b=ax.bar(x+off,vals,width-.03,color=col,label=name,zorder=2)
        for r,v in zip(b,vals): ax.text(r.get_x()+r.get_width()/2,v,fmt.format(v),ha="center",va="bottom",fontsize=11,color=INK2)
    ax.set_xticks(x,groups)
# 1 batch
m=pd.read_csv(R+"bench-batch/measurements.csv")
g=m.groupby(["years","backend","cores"]).seconds.median()
fil=m.groupby("years").filings.first()
groups=[f"{y} year{'s' if y>1 else ''}\n{fil[y]:,} filings" for y in [1,5,20]]
fig,ax=plt.subplots(figsize=(10,5.6)); style(ax)
bars(ax,groups,[("pandas (1 core)",[g[y,"pandas",1] for y in [1,5,20]],C1,"{:.0f} s"),
                ("Spark, 1 core",[g[y,"spark",1] for y in [1,5,20]],C2,"{:.0f} s"),
                ("Spark, 2 cores",[g[y,"spark",2] for y in [1,5,20]],C3,"{:.0f} s")])
ax.set_ylabel("Run time, seconds (median of 3)")
ax.set_title("Spark's gap behind pandas shrinks from 16 s to 5 s as the data grows",loc="left",fontsize=15,fontweight="bold")
ax.legend(frameon=False,loc="upper left"); fig.text(0.01,0.01,"Batch job on real EDGAR data, one 2-core machine; includes start-up and writing results. Outputs identical in every run.",fontsize=9.5,color=INK2)
fig.tight_layout(rect=(0,.03,1,1)); fig.savefig(R+"charts/batch_runtime.png",dpi=200)
# 2 streaming
s=pd.read_csv(R+"bench-stream/measurements.csv")
sg=s.groupby(["rate_per_s","trigger_s"])[["visible_p50_ms","visible_p95_ms"]].median()/1000
keys=[(10,1),(100,1),(1000,1),(100,10)]
labels=["10 / s\n1-s batches","100 / s\n1-s batches","1,000 / s\n1-s batches","100 / s\n10-s batches"]
fig,ax=plt.subplots(figsize=(10,5.6)); style(ax)
bars(ax,labels,[("Typical (median)",[sg.loc[k,"visible_p50_ms"] for k in keys],C1,"{:.1f} s"),
                ("Slow end (95th percentile)",[sg.loc[k,"visible_p95_ms"] for k in keys],C2,"{:.1f} s")],width=.34)
ax.set_ylabel("Seconds from filing sent to alert in database")
ax.set_title("Alerts land in 2–3 s even at 1,000 items/s; the batch interval sets the delay",loc="left",fontsize=15,fontweight="bold")
ax.legend(frameon=False,loc="upper left"); fig.text(0.01,0.01,"Spark Structured Streaming, file source (not Kafka), real filing items replayed; median of 3 runs; every item produced exactly one alert.",fontsize=9.5,color=INK2)
fig.tight_layout(rect=(0,.03,1,1)); fig.savefig(R+"charts/stream_latency.png",dpi=200)
# 3 queries
q=pd.concat([pd.read_csv(f) for f in glob.glob(R+"bench-queries/e4-r*.csv")]).groupby(["users","mode"]).median(numeric_only=True)
fig,ax=plt.subplots(figsize=(10,5.6)); style(ax)
us=[1,10,50]
bars(ax,[f"{u} user{'s' if u>1 else ''} at once" for u in us],[("Precomputed statistics",[q.loc[(u,"precomputed"),"p95_ms"] for u in us],C1,"{:.0f} ms"),
     ("Computed on demand",[q.loc[(u,"on_demand"),"p95_ms"] for u in us],C2,"{:.0f} ms")],width=.34)
ax.set_ylabel("Slow-end response time, ms (95th percentile)")
ax.set_title("Precomputing statistics cuts slow responses by 38–65%",loc="left",fontsize=15,fontweight="bold")
ax.legend(frameon=False,loc="upper left"); fig.text(0.01,0.01,"PostgreSQL with 233,145 reactions; 300 requests per setting incl. connection; median of 3 runs. Both modes return identical numbers.",fontsize=9.5,color=INK2)
fig.tight_layout(rect=(0,.03,1,1)); fig.savefig(R+"charts/query_p95.png",dpi=200)
print(q[["p95_ms","requests_per_second"]].round(1))
# 4 streaming through Kafka (laptop, Docker)
k=pd.read_csv(R+"bench-kafka/measurements.csv")
kg=k.groupby(["rate_per_s","trigger_s"])[["visible_p50_ms","visible_p95_ms"]].median()/1000
fig,ax=plt.subplots(figsize=(10,5.6)); style(ax)
bars(ax,labels,[("Typical (median)",[kg.loc[kk,"visible_p50_ms"] for kk in keys],C1,"{:.1f} s"),
                ("Slow end (95th percentile)",[kg.loc[kk,"visible_p95_ms"] for kk in keys],C2,"{:.1f} s")],width=.34)
ax.set_ylabel("Seconds from filing sent to alert in database")
ax.set_title("Through Kafka, alerts land in about 1 s typically, 3 s at the slow end",loc="left",fontsize=15,fontweight="bold")
ax.legend(frameon=False,loc="upper left"); fig.text(0.01,0.01,"Kafka 3.9 -> Spark Structured Streaming -> PostgreSQL, Docker on a laptop; median of 3 runs; every item produced exactly one alert.",fontsize=9.5,color=INK2)
fig.tight_layout(rect=(0,.03,1,1)); fig.savefig(R+"charts/kafka_latency.png",dpi=200)
