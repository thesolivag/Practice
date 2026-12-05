## Replay summary `final` params override: `{}`

| metric | TRAIN | HOLD-OUT |
|---|---|---|
| trade: same-dir signal in window +-1d | 5/24 (21%) | 3/13 (23%) |
| trade: + entry within 0.1% (entry-given records) | 3/18 (17%) | 2/9 (22%) |
| no_trade: no signal at all in window | 4/4 (100%) | 2/4 (50%) |
| no_trade: no same-dir signal | 4/4 (100%) | 2/4 (50%) |
| bias: engine storyline dir == stated | 6/10 (60%) | 2/6 (33%) |
| bias: signal-TF MRB dir == stated | 9/10 (90%) | 4/5 (80%) |
| bias: engine had NO storyline bias | 4/10 (40%) | 4/6 (67%) |
| level: price has engine level (0.01%, any TF) | 11/11 (100%) | 0/0 |
| level: ... named TF only | 0/1 (0%) | 0/0 |
| level: ... M/W/D levels only | 7/11 (64%) | 0/0 |
| level: ... loose 0.05% | 11/11 (100%) | 0/0 |
| all other records' level prices (0.01%, any TF) | 73/80 (91%) | 55/63 (87%) |
| chance rate level (random price in window range) | 0.87 | - |
| chance rate level, M/W/D only | 0.36 | - |
| chance rate supp levels | 0.91 | 0.92 |
| unscorable records (no price file / unknown dir) | 3 | 4 |

By confidence:

- TRAIN conf H: trade dir 1/3 (33%), trade full 1/3 (33%), bias 1/1 (100%), no_trade pass 0/0
- TRAIN conf M: trade dir 3/13 (23%), trade full 2/10 (20%), bias 5/7 (71%), no_trade pass 2/2 (100%)
- TRAIN conf L: trade dir 1/8 (12%), trade full 0/5 (0%), bias 0/2 (0%), no_trade pass 2/2 (100%)
- HOLD-OUT conf H: trade dir 2/3 (67%), trade full 2/3 (67%), bias 0/1 (0%), no_trade pass 0/0
- HOLD-OUT conf M: trade dir 1/7 (14%), trade full 0/5 (0%), bias 2/4 (50%), no_trade pass 2/3 (67%)
- HOLD-OUT conf L: trade dir 0/3 (0%), trade full 0/1 (0%), bias 0/1 (0%), no_trade pass 0/1 (0%)

False positives (engine orders in sampled trade/no_trade/level windows <=14d, matching no Kevin trade record):

- TRAIN: 15.67 pair-weeks, 8 orders, 5 unmatched (0.32/pair-week), 2 unmatched and filled (0.13/pair-week)
- HOLD-OUT: 9.67 pair-weeks, 11 orders, 9 unmatched (0.93/pair-week), 1 unmatched and filled (0.1/pair-week)
