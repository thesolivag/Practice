## Replay summary `sweep_ceiling` params override: `{"min_rr":2.0,"entry_tfs":[["M",["4H","1H"]],["W",["4H","1H"]],["D",["4H","1H"]]],"zone_htf_gate":false,"gate_h4_required":false,"stop_cap_fx_pips":40,"stop_cap_jpy_pips":60}`

| metric | TRAIN |
|---|---|
| trade: same-dir signal in window +-1d | 3/24 (12%) |
| trade: + entry within 0.1% (entry-given records) | 1/18 (6%) |
| no_trade: no signal at all in window | 3/4 (75%) |
| no_trade: no same-dir signal | 3/4 (75%) |
| bias: engine storyline dir == stated | 4/10 (40%) |
| bias: signal-TF MRB dir == stated | 9/10 (90%) |
| bias: engine had NO storyline bias | 6/10 (60%) |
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

- TRAIN conf H: trade dir 1/3 (33%), trade full 1/3 (33%), bias 1/1 (100%), no_trade pass 0/0
- TRAIN conf M: trade dir 1/13 (8%), trade full 0/10 (0%), bias 3/7 (43%), no_trade pass 2/2 (100%)
- TRAIN conf L: trade dir 1/8 (12%), trade full 0/5 (0%), bias 0/2 (0%), no_trade pass 1/2 (50%)

False positives (engine orders in sampled trade/no_trade/level windows <=14d, matching no Kevin trade record):

- TRAIN: 15.67 pair-weeks, 7 orders, 5 unmatched (0.32/pair-week), 1 unmatched and filled (0.06/pair-week)
