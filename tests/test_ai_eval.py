import pytest
from slk import ai_eval as e

@pytest.mark.parametrize('seed',range(1,401))
def test_answer_key_matches_the_intended_case(seed):
 c=e.make_case(seed);exp=e.solve(c)
 assert exp['verdict']==e.VERDICT[c['kind']]
 for k in c['candles']:assert k['high']>=max(k['open'],k['close']) and k['low']<=min(k['open'],k['close'])

def test_grading_checks_verdict_level_and_candles():
 c=e.make_case(7,'WITH_ENTRY','SELL');exp=e.solve(c)
 good={'verdict':exp['verdict'],'tap_candle':exp['tap'],'shape_level':exp['shape'],'breakout_candle':exp['brk']}
 assert all(e.grade(c,good)[1].values())
 bad=dict(good,shape_level=exp['shape']+5*c['atr'],verdict='NO_BREAKOUT')
 ok=e.grade(c,bad)[1];assert not ok['verdict'] and not ok['level'] and ok['tap']
