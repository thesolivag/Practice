## Replay summary `default` params override: `{}`

| metric | TRAIN | HOLD-OUT |
|---|---|---|
| trade: same-dir signal in window +-1d | 0/24 (0%) | 1/13 (8%) |
| trade: + entry within 0.1% (entry-given records) | 0/18 (0%) | 0/9 (0%) |
| no_trade: no signal at all in window | 4/4 (100%) | 3/4 (75%) |
| no_trade: no same-dir signal | 4/4 (100%) | 3/4 (75%) |
| bias: engine storyline dir == stated | 4/10 (40%) | 1/6 (17%) |
| bias: signal-TF MRB dir == stated | 9/10 (90%) | 4/5 (80%) |
| bias: engine had NO storyline bias | 6/10 (60%) | 5/6 (83%) |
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

- TRAIN conf H: trade dir 0/3 (0%), trade full 0/3 (0%), bias 1/1 (100%), no_trade pass 0/0
- TRAIN conf M: trade dir 0/13 (0%), trade full 0/10 (0%), bias 3/7 (43%), no_trade pass 2/2 (100%)
- TRAIN conf L: trade dir 0/8 (0%), trade full 0/5 (0%), bias 0/2 (0%), no_trade pass 2/2 (100%)
- HOLD-OUT conf H: trade dir 0/3 (0%), trade full 0/3 (0%), bias 0/1 (0%), no_trade pass 0/0
- HOLD-OUT conf M: trade dir 1/7 (14%), trade full 0/5 (0%), bias 1/4 (25%), no_trade pass 2/3 (67%)
- HOLD-OUT conf L: trade dir 0/3 (0%), trade full 0/1 (0%), bias 0/1 (0%), no_trade pass 1/1 (100%)

False positives (engine orders in sampled trade/no_trade/level windows <=14d, matching no Kevin trade record):

- TRAIN: 15.67 pair-weeks, 0 orders, 0 unmatched (0.0/pair-week), 0 unmatched and filled (0.0/pair-week)
- HOLD-OUT: 9.67 pair-weeks, 2 orders, 1 unmatched (0.1/pair-week), 1 unmatched and filled (0.1/pair-week)
