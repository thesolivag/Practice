"""Run real candidate/stop/setup functions; fake only upstream discovered patterns/feed."""
import ast, os, unittest
from pathlib import Path
from types import SimpleNamespace
import numpy as np
import pandas as pd
ROOT=Path(__file__).parent

def load(name):
 tree=ast.parse((ROOT/name).read_text())
 names={'_qmr_candidates','_setup','_stop','qm_known','_t','_s'}
 selected=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in names]
 ns={'np':np,'pd':pd,'TF_HOURS':{'H1':1},'QMR_TRIGGER_TF':{'H1':'H1'}}
 exec(compile(ast.Module(body=selected,type_ignores=[]),name,'exec'),ns)
 return ns['_qmr_candidates']

class Enumeration(unittest.TestCase):
 sell=True
 def setUp(self):
  self.fn=load(os.environ.get('QM_MODULE','candidate_entry.py'))
  self.t=np.datetime64('2026-01-05T00:00','ns')
 def run_patterns(self,pats,deadline=25):
  starts=self.t+np.arange(30)*np.timedelta64(1,'h')
  B={'start':starts,'end':starts+np.timedelta64(1,'h'),'close':np.full(30,100.)}
  cfg=dict(entry_tfs={'D':['H1']},tap_tol_pips=1,stop_buffer_pips=1,pivot=1,qmr_max_bars=25,
           qmr_entry='trigger',max_stop_pips=10,min_stop_pips=0,min_rr_tp2=1,tp1_min_rr=1.5,tp1_max_rr=3,retest_bars=12)
  q=dict(brk=2,head_i=1,shoulder_i=0,neck=90,head=120,head_x=120,shoulder=110)
  if not self.sell:
   B['close']=-B['close']
   q={k:(-v if k in ('neck','head','head_x','shoulder') else v) for k,v in q.items()}
   pats=[{k:(-v if k in ('line','c3x','zx') else v) for k,v in p.items()} for p in pats]
  px=SimpleNamespace(cfg=cfg,P=1,bars=lambda tf:B,pats=lambda tf,s:pats,qms=lambda tf,s:[q],piv=lambda tf:[])
  story=dict(story='D',tap_time=str(self.t),target=50 if self.sell else -50)
  return self.fn(px,'H1',story,self.sell,self.t,self.t+np.timedelta64(deadline,'h'))
 def p(self,c1,bo,line=115,extreme=119):
  return dict(c1=c1,bo=bo,line=line,c3x=extreme,zx=extreme)
 def test_late_old_pattern_does_not_hide_earlier_valid_trigger(self):
  rows,why=self.run_patterns([self.p(3,15),self.p(4,7)],deadline=10)
  self.assertEqual(len(rows),1)
  self.assertEqual(rows[0]['active'],self.t+np.timedelta64(8,'h'))
 def test_rejected_first_trigger_does_not_hide_valid_later_trigger(self):
  rows,why=self.run_patterns([self.p(3,6,line=100,extreme=130),self.p(4,7)])
  self.assertEqual(why['wide_stop'],1)
  self.assertEqual(len(rows),1)
  self.assertEqual(rows[0]['entry'],115 if self.sell else -115)
 def test_select_earliest_completion_even_when_both_before_deadline(self):
  rows,why=self.run_patterns([self.p(3,15),self.p(4,7)])
  self.assertEqual(rows[0]['active'],self.t+np.timedelta64(8,'h'))
 def test_no_trigger_after_story_deadline(self):
  rows,why=self.run_patterns([self.p(3,15)],deadline=10)
  self.assertEqual(rows,[])
 def test_single_valid_trigger_preserves_stop(self):
  rows,why=self.run_patterns([self.p(3,6)])
  self.assertEqual(rows[0]['stop'],121 if self.sell else -121)
  self.assertEqual(rows[0]['stop_at'],'head') # Existing hypothesis deliberately unchanged.
class BuyEnumeration(Enumeration):
 sell=False
if __name__=='__main__':unittest.main()
