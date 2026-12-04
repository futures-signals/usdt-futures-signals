import random, json, sys
from backtest.runner import run_backtest
from strategies.breakout_retest import BreakoutRetestLong
H=3600000
def mk(seed,n=1200):
    r=random.Random(seed); p=100.0; cs=[]
    for i in range(n):
        o=p; c=o*(1+r.gauss(0.0003,0.007)); p=c
        cs.append([str(i*H),str(o),str(max(o,c)*(1+abs(r.gauss(0,0.002)))),str(min(o,c)*(1-abs(r.gauss(0,0.002)))),str(c),"1","1",str(5e6*(1+r.random())),"1"])
    return cs
out={}
for seed in (1,2,3):
    for tr in (1.5,3.0):
        t=run_backtest(mk(seed),BreakoutRetestLong(require_regime=None,target_r=tr),tick_size=1e-6,warmup_hours=240,start_ts=240*H)
        out["%d_%s"%(seed,tr)]=t
json.dump(out,open(sys.argv[1],"w"),sort_keys=True)
print({k:len(v) for k,v in out.items()})
