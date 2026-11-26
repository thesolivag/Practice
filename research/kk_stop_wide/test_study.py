import unittest
from types import SimpleNamespace as B
from datetime import timedelta
from study import evaluate,utc
class ExecutionTests(unittest.TestCase):
 def setUp(self):
  self.t=utc('2026-01-05T00:00:00Z')
 def run_case(self,values):
  bars=[B(start=self.t+timedelta(hours=i),low_ticks=l,high_ticks=h,gap=g) for i,(l,h,g) in enumerate(values)]
  return evaluate(bars,'BUY',100,90,120,self.t,self.t+timedelta(hours=3),self.t+timedelta(hours=4))
 def test_fill_cannot_use_previous_candle(self):
  b=B(start=self.t-timedelta(hours=1),low_ticks=80,high_ticks=130,gap=False)
  self.assertEqual(evaluate([b],'BUY',100,90,120,self.t,self.t,self.t+timedelta(hours=1))['status'],'UNFILLED_END')
 def test_fill_bar_ambiguous(self): self.assertEqual(self.run_case([(89,105,False)])['status'],'UNKNOWN')
 def test_both_exits_unknown(self): self.assertEqual(self.run_case([(99,105,False),(89,121,False)])['reason'],'BOTH_EXITS_H1')
 def test_tp(self): self.assertEqual(self.run_case([(99,105,False),(101,121,False)])['r'],2)
 def test_sl(self): self.assertEqual(self.run_case([(99,105,False),(89,110,False)])['r'],-1)
 def test_gap(self): self.assertEqual(self.run_case([(99,105,False),(101,110,True)])['reason'],'MISSING_H1')
 def test_expiry(self): self.assertEqual(self.run_case([(101,110,False)]*4)['status'],'UNFILLED')
 def test_horizon(self): self.assertEqual(self.run_case([(99,105,False)]*5)['status'],'TIMEOUT_OPEN')
if __name__=='__main__': unittest.main()
