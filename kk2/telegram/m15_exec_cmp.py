"""ENGINE_M15 side table: same orders, H1 vs M15 execution (DEFAULT / PRE_ALIGN), and coverage by his chart TF.  python3 -m kk2.telegram.m15_exec_cmp (after m15_eval)."""
import json, re
from dataclasses import replace
import pandas as pd
from kk2.engine.params import DEFAULT, PRE_ALIGN
from kk2.telegram import m15_eval as M
from kk2.replay import profit_eval as PE
out={}
for nm,p in [("story_h1exec",replace(DEFAULT,exec_tf="1H")),("story_m15exec",DEFAULT),("nearest_h1exec",replace(PRE_ALIGN,exec_tf="1H")),("nearest_m15exec",PRE_ALIGN)]:
    run,thr=M.run_config(p); d=M.tdf(run); dt=M.tdf(thr)
    out[nm]=dict(n=len(d),amb=int(d.ambiguous.sum()),gross=round(d.r.mean(),3),net=round(d.net.mean(),3),net_ci=[round(x,3) for x in PE.boot_ci(d.net.to_numpy(),clusters=d.ym.to_numpy())],
        thr_net=round(dt.net.mean(),3), train_net=round(d[d.entry_time<M.CUT].net.mean(),3), test_net=round(d[d.entry_time>=M.CUT].net.mean(),3))
    print(nm,out[nm],flush=True)
# coverage by his chart TF (primary/h1var/ltf/ref)
J=json.load(open("kk2/telegram/m15_eval.json"))
def cls(s):
    s=(s or "").lower().strip(); m=re.match(r"(\d+)\s*(m|h|d|w)",s) or re.match(r"(m|h|d|w)(\d+)",s)
    if s.startswith("1d") or s.startswith("d") or s.startswith("1w"): return "D/W"
    if not m: return "?"
    a,b=m.groups()
    if a.isalpha(): a,b=b,a
    mins=int(a)*{"m":1,"h":60,"d":1440,"w":10080}[b]
    return "<1H" if mins<60 else "1H" if mins==60 else ">=2H"
for nm in ["ref_h1_story","primary","h1var","ltf"]:
    c=pd.DataFrame(J["cov_rows"][nm]); c["k"]=c.his_tf.map(cls)
    g=c.groupby("k").agg(n=("had","size"),had=("had","sum"),ctrl=("ctrl","sum"))
    print(nm, g.to_dict("index"))
json.dump(out,open("kk2/telegram/m15_exec_cmp.json","w"))
