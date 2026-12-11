## Replay summary `htf` params override: `{"gate_mode": "HTF"}`

| metric | TRAIN |
|---|---|
| trade: same-dir signal in window +-1d | 7/24 (29%) |
| trade: + entry within 0.1% (entry-given records) | 4/18 (22%) |
| no_trade: no signal at all in window | 4/4 (100%) |
| no_trade: no same-dir signal | 4/4 (100%) |
| bias: engine storyline dir == stated | 4/10 (40%) |
| bias: signal-TF MRB dir == stated | 9/10 (90%) |
| bias: engine had NO storyline bias | 4/10 (40%) |
| level: price has engine level (0.01%, any TF) | 11/11 (100%) |
| level: ... named TF only | 0/1 (0%) |
| level: ... M/W/D levels only | 7/11 (64%) |
| level: ... loose 0.05% | 11/11 (100%) |
| all other records' level prices (0.01%, any TF) | 73/80 (91%) |
| chance rate level (random price in window range) | 0.87 |
| chance rate level, M/W/D only | 0.37 |
| chance rate supp levels | 0.91 |
| unscorable records (no price file / unknown dir) | 3 |

By confidence:

- TRAIN conf H: trade dir 3/3 (100%), trade full 3/3 (100%), bias 0/1 (0%), no_trade pass 0/0
- TRAIN conf M: trade dir 3/13 (23%), trade full 1/10 (10%), bias 4/7 (57%), no_trade pass 2/2 (100%)
- TRAIN conf L: trade dir 1/8 (12%), trade full 0/5 (0%), bias 0/2 (0%), no_trade pass 2/2 (100%)

False positives (engine orders in sampled trade/no_trade/level windows <=14d, matching no Kevin trade record):

- TRAIN: 15.67 pair-weeks, 15 orders, 11 unmatched (0.7/pair-week), 2 unmatched and filled (0.13/pair-week)
