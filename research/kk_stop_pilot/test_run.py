import unittest
from run import outcome
class ReplayTests(unittest.TestCase):
 def bar(self,t,lo,hi):return dict(start=t,low=lo,high=hi)
 def test_fillbar_exit_unknown(self):self.assertEqual(outcome([self.bar('2',8,12)],'BUY',10,9,11,'2')['status'],'UNKNOWN')
 def test_later_tp(self):self.assertEqual(outcome([self.bar('2',9.5,10.5),self.bar('3',10,12)],'BUY',10,9,11,'2')['status'],'WIN')
 def test_future_entry(self):self.assertEqual(outcome([self.bar('1',8,12)],'BUY',10,9,11,'2')['status'],'UNFILLED')
 def test_both_unknown(self):self.assertEqual(outcome([self.bar('2',9.5,10.5),self.bar('3',8,12)],'BUY',10,9,11,'2')['status'],'UNKNOWN')
 def test_sell_loss(self):self.assertEqual(outcome([self.bar('2',9.5,10.5),self.bar('3',10,12)],'SELL',10,11,9,'2')['status'],'LOSS')
 def test_gap(self):self.assertEqual(outcome([dict(start='2',low=9.5,high=10.5,gap_before=True)],'BUY',10,9,11,'2')['status'],'UNKNOWN')
if __name__=='__main__':unittest.main()
