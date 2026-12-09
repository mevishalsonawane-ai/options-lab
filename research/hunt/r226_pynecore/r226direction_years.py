"""R226 direction check, part 2 (9 Dec 2026): each strategy's best direction cell (q < 0.10, at least 300 entries; top 30 by
edge) re-scored year by year and per index, the same scoring as r226direction.py (drift-neutral, decision minute from
r226study.map_trades). Run from the repo root after r226direction.py:

    python3 -I research/hunt/r226_pynecore/r226direction_years.py   # -> results/direction_years.json
"""
import sys, json
sys.path.insert(0,'research/hunt/r226_pynecore'); sys.path.insert(0,'.')
import numpy as np, pandas as pd
import r226direction as DR, r226study as S
d=pd.read_csv('research/hunt/r226_pynecore/results/direction_cells.csv.gz')
t=d[d.p.notna()&(d.q<0.10)&(d.n>=300)].copy()
# one row per strategy: its best cell by edge
best=t.sort_values('edge',ascending=False).groupby('stem').head(1).head(30)
mk={u:S.market(u) for u in S.UNDS}
rates={}
for u,m in mk.items():
    yrs=np.array([pd.Timestamp.fromordinal(int(x)).year for x in m.days])
    for h in DR.HS: rates[(u,h)]=DR.base_rates(m.idx[:,3],yrs,h)
out=[]
for _,r in best.iterrows():
    rec=[]
    for u in S.UNDS:
        run=S.load_run(r.stem,u,int(r.tf),r.sk)
        if not run or run.get('status')!='ok': continue
        m=mk[u]; C=m.idx[:,3]
        for i,tt,sd,_,why in S.map_trades(run['trades'],m,int(r.tf),poc=r.stem in S.poc_stems(),tol=S.fill_tol(r.stem)):
            if why!='ok' or tt<0: continue
            y=pd.Timestamp.fromordinal(int(m.days[i])).year
            s=DR.score(C,i,tt,sd,int(r.h),rates[(u,int(r.h))][y])
            if s: rec.append((u,y,s[0]-s[1],s[0]))
    x=pd.DataFrame(rec,columns=['u','y','ex','hit'])
    yr=x.groupby('y').agg(n=('ex','size'),edge=('ex','mean'))
    ux=x.groupby('u').ex.mean()
    out.append(dict(stem=r.stem,title=r.title if isinstance(r.title,str) else r.stem[9:-9],sk=r.sk,tf=int(r.tf),h=int(r.h),n=int(r.n),hit=round(r.hit,4),edge=round(r.edge,4),q=round(r.q,4),
        years_pos=int((yr.edge>0).sum()),years=int(len(yr)),
        by_year={int(k):[int(v.n),round(v.edge,3)] for k,v in yr.iterrows()},
        by_und={k:round(v,3) for k,v in ux.items()}))
json.dump(out,open('research/hunt/r226_pynecore/results/direction_years.json','w'),indent=1)
for o in out: print(o['title'][:34].ljust(34),o['sk'],o['tf'],o['h'],o['n'],o['hit'],o['edge'],o['q'],f"{o['years_pos']}/{o['years']}",o['by_und'],{k:v[1] for k,v in o['by_year'].items()})
