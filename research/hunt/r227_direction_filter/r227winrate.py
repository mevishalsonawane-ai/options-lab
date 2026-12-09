"""R227 win-rate view (Boss, 9 Dec 2026: "amount is not important, the accuracy of trade is important"). After the results,
not pre-registered: each of the 54 filters judged by the share of kept trades that win at 2x, against 2,000 random skips of the
same count (seed 227), BH over the 54, and per period. Run from the repo root after r227study.py base:

    python3 -I research/hunt/r227_direction_filter/r227winrate.py   # -> results/winrate.json
"""
import sys, json
sys.path.insert(0,'research/hunt/r227_direction_filter'); sys.path.insert(0,'research/hunt/r226_pynecore'); sys.path.insert(0,'.')
import numpy as np
import r227study as ST, r227pos as P
from research.validation import robust as RB
B=json.load(open(ST.CACHE/'base.json'))
mins={u:P.Minutes.from_lake(ST.LAKE,u,first='2024-01-01') for u in sorted({r['und'] for rows in B['arms'].values() for r in rows})}
ivs={(f,sk):ST.intervals_for(stem,sk,tf,mins) for f,(stem,_,tf) in ST.FILTERS.items() for sk in ST.SETTINGS}
PER={'P1':('2024-11-20','2025-06-30'),'P2':('2025-07-01','2026-02-28'),'P3':('2026-03-01','2026-11-13')}
out=[]
rng=np.random.default_rng(227)
for arm,rows in B['arms'].items():
    w=np.array([r['net2']>0 for r in rows]); ok=np.array([np.isfinite(r['net2']) for r in rows])
    days=np.array([r['day'] for r in rows])
    base=w[ok].mean()
    for f,(stem,sk0,tf) in ST.FILTERS.items():
        for sk in ST.SETTINGS:
            for rule in ST.RULES:
                kp=ST.filter_keep(rows,ivs[(f,sk)],rule)&ok
                n=int(kp.sum()); win=w[kp].mean()
                idx=np.where(ok)[0]
                tw=np.array([w[rng.choice(idx,n,replace=False)].mean() for _ in range(2000)])
                p=(1+(tw>=win).sum())/2001
                per={k:(round(w[kp&(days>=a)&(days<=b)].mean(),4), round(w[ok&(days>=a)&(days<=b)].mean(),4)) for k,(a,b) in PER.items()}
                out.append(dict(arm=arm,f=f,sk=sk,rule=rule,primary=sk==sk0,kept=n,of=int(ok.sum()),win=round(win,4),base=round(base,4),p=p,per=per))
q=RB.bh([o['p'] for o in out])
for o,qq in zip(out,q): o['q']=round(float(qq),4)
json.dump(out,open('research/hunt/r227_direction_filter/results/winrate.json','w'),indent=1)
for o in sorted(out,key=lambda o:o['q'])[:14]:
    print(o['arm'],o['f'],o['sk'],o['rule'],'P' if o['primary'] else ' ',o['kept'],'/',o['of'],o['win'],'vs',o['base'],'p',round(o['p'],4),'q',o['q'],{k:v for k,v in o['per'].items()})
