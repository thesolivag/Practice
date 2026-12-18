## Results by call_type x confidence (default params; strict criterion per type)

| split | call_type | conf | scored | matched |
|---|---|---|---|---|
| TRAIN | trade | H | 3 | 0 |
| TRAIN | trade | M | 13 | 0 |
| TRAIN | trade | L | 8 | 0 |
| TRAIN | trade | all | 24 | 0 |
| TRAIN | bias | H | 1 | 1 |
| TRAIN | bias | M | 7 | 3 |
| TRAIN | bias | L | 2 | 0 |
| TRAIN | bias | all | 10 | 4 |
| TRAIN | no_trade | M | 2 | 2 |
| TRAIN | no_trade | L | 2 | 2 |
| TRAIN | no_trade | all | 4 | 4 |
| TRAIN | level | M | 2 | 2 |
| TRAIN | level | L | 2 | 2 |
| TRAIN | level | all | 4 | 4 |
| HOLD-OUT | trade | H | 3 | 0 |
| HOLD-OUT | trade | M | 7 | 1 |
| HOLD-OUT | trade | L | 3 | 0 |
| HOLD-OUT | trade | all | 13 | 1 |
| HOLD-OUT | bias | H | 1 | 0 |
| HOLD-OUT | bias | M | 4 | 1 |
| HOLD-OUT | bias | L | 1 | 0 |
| HOLD-OUT | bias | all | 6 | 1 |
| HOLD-OUT | no_trade | M | 3 | 2 |
| HOLD-OUT | no_trade | L | 1 | 1 |
| HOLD-OUT | no_trade | all | 4 | 3 |
| ALL | trade | H | 6 | 0 |
| ALL | trade | M | 20 | 1 |
| ALL | trade | L | 11 | 0 |
| ALL | trade | all | 37 | 1 |
| ALL | bias | H | 2 | 1 |
| ALL | bias | M | 11 | 4 |
| ALL | bias | L | 3 | 0 |
| ALL | bias | all | 16 | 5 |
| ALL | no_trade | M | 5 | 4 |
| ALL | no_trade | L | 3 | 3 |
| ALL | no_trade | all | 8 | 7 |
| ALL | level | M | 2 | 2 |
| ALL | level | L | 2 | 2 |
| ALL | level | all | 4 | 4 |

Strict criteria: trade = same-direction order within +-1 day of window AND entry within 0.1% (direction-only if Kevin gave no entry); no_trade = no order in window; bias = engine storyline (highest-TF aligned CONFIRMED machine) direction at window end equals stated; level = every stated price has an engine level within 0.01%.

## Every non-match (default params)

Cause categories are rule-based heuristics (see make_tables.py); they describe where the engine pipeline stopped, not a proof of root cause.

| split | id | pair | type | conf | stated | engine observation | primary cause | additional |
|---|---|---|---|---|---|---|---|---|
| TRAIN | BB-E1 | XAUUSD | bias | M | buy D/H4 | no price file (data limit) | not scored | no price file (data limit) |
| TRAIN | BB-E2 | USDJPY | bias | M | buy D/H4 | story=None dirs={'4H': 1, 'D': 1, 'W': 1, 'M': 1} | engine has no aligned storyline bias at window end (spec ambiguity: gate/storyline); signal-TF MRB dir matches |  |
| TRAIN | ST-E2 | GBPJPY | bias | M | buy W/D | story=None dirs={'4H': 1, 'D': 1, 'W': -1, 'M': -1} | engine has no aligned storyline bias at window end (spec ambiguity: gate/storyline); signal-TF MRB dir also differs |  |
| TRAIN | TN-E4 | EURJPY | bias | L | sell D/D | story=None dirs={'4H': 1, 'D': -1, 'W': 1, 'M': 1} | engine has no aligned storyline bias at window end (spec ambiguity: gate/storyline); signal-TF MRB dir matches |  |
| TRAIN | VD-V6 | NZDCAD | bias | L | sell M/4H | story=None dirs={'4H': -1, 'D': -1, 'W': 1, 'M': -1} | engine has no aligned storyline bias at window end (spec ambiguity: gate/storyline); signal-TF MRB dir matches |  |
| TRAIN | WR2-E2 | EURCHF | bias | M | sell W/W | story=None dirs={'4H': -1, 'D': -1, 'W': -1, 'M': -1} | engine has no aligned storyline bias at window end (spec ambiguity: gate/storyline); signal-TF MRB dir matches |  |
| TRAIN | WR2-G1 | CHFJPY | bias | M | buy M/M | story=None dirs={'4H': 1, 'D': 1, 'W': 1, 'M': 1} | engine has no aligned storyline bias at window end (spec ambiguity: gate/storyline); signal-TF MRB dir matches |  data limit: window starts before H1 data (2022-12) |
| TRAIN | KL-E5 | XAUUSD | level | L | unknown 1h/15m | no price file (data limit) | not scored | no price file (data limit) |
| TRAIN | AM-2b | GBPUSD | trade | L | buy 4H/30m @1.2277 | same-dir orders 0, opposite 0, bias frac(dir)=0.0 | bias ok but no qualifying 4H/1H break+zone (spec ambiguity: entry trigger vs Kevin lower-TF/discretionary entry) | data limit: Kevin's entry TF 30m not derivable from H1 |
| TRAIN | AM-2c | GBPUSD | trade | L | buy 4H/30m @1.2344 | same-dir orders 0, opposite 0, bias frac(dir)=0.35 | bias ok but entry rejected (outside_htf_zone x2): spec ambiguity (zone geometry/target/RR rule) | data limit: Kevin's entry TF 30m not derivable from H1 |
| TRAIN | D3-3 | CADCHF | trade | H | sell 4H/4H @0.57507 | same-dir orders 0, opposite 0, bias frac(dir)=1.0 | bias ok but entry rejected (min_rr x4): spec ambiguity (zone geometry/target/RR rule) |  |
| TRAIN | D4-1 | USDCAD | trade | M | buy D/4H @1.37263 | same-dir orders 0, opposite 0, bias frac(dir)=0.06 | bias ok but entry rejected (zone_used x1): spec ambiguity (zone geometry/target/RR rule) |  |
| TRAIN | D5-3 | GBPCAD | trade | H | sell D/2H @1.8497 | same-dir orders 0, opposite 0, bias frac(dir)=0.0 | no aligned storyline bias in engine during window (spec ambiguity: storyline/alignment gate; Kevin may use a weaker/lower-TF story) | data limit: Kevin's entry TF 2H not derivable from H1 |
| TRAIN | D5-6 | EURGBP | trade | L | buy 1H/2H @0.86427 | same-dir orders 0, opposite 0, bias frac(dir)=0.0 | no aligned storyline bias in engine during window (spec ambiguity: storyline/alignment gate; Kevin may use a weaker/lower-TF story) | data limit: Kevin's entry TF 2H not derivable from H1; data limit: signal TF 1H |
| TRAIN | D5-7 | USDCAD | trade | M | buy D/4H | same-dir orders 0, opposite 0, bias frac(dir)=0.04 | bias ok but entry rejected (zone_used x1): spec ambiguity (zone geometry/target/RR rule) |  |
| TRAIN | D6-1 | EURUSD | trade | M | sell W/4H @1.1558 | same-dir orders 0, opposite 0, bias frac(dir)=0.0 | no aligned storyline bias in engine during window (spec ambiguity: storyline/alignment gate; Kevin may use a weaker/lower-TF story) | ground-truth error/ambiguity (date or price flagged `mismatch` in verification) |
| TRAIN | HF-B2 | GBPAUD | trade | M | sell D/4H | same-dir orders 0, opposite 0, bias frac(dir)=0.62 | bias ok but entry rejected (outside_htf_zone x19): spec ambiguity (zone geometry/target/RR rule) |  |
| TRAIN | KL-E3 | GBPUSD | trade | M | sell H4/H4 @1.23723 | same-dir orders 0, opposite 0, bias frac(dir)=0.03 | bias ok but entry rejected (stop_cap x1): spec ambiguity (zone geometry/target/RR rule) | data limit: Kevin's entry TF H4 not derivable from H1 |
| TRAIN | TD-E2 | AUDJPY | trade | M | buy D/30m | same-dir orders 0, opposite 0, bias frac(dir)=0.0 | no aligned storyline bias in engine during window (spec ambiguity: storyline/alignment gate; Kevin may use a weaker/lower-TF story) | data limit: Kevin's entry TF 30m not derivable from H1 |
| TRAIN | TR-A2b | AUDJPY | trade | L | buy 4H/30m @92.271 | same-dir orders 0, opposite 0, bias frac(dir)=0.0 | no aligned storyline bias in engine during window (spec ambiguity: storyline/alignment gate; Kevin may use a weaker/lower-TF story) | data limit: Kevin's entry TF 30m not derivable from H1 |
| TRAIN | TR-A2d | AUDJPY | trade | M | buy 4H/30m @92.75 | same-dir orders 0, opposite 0, bias frac(dir)=0.0 | no aligned storyline bias in engine during window (spec ambiguity: storyline/alignment gate; Kevin may use a weaker/lower-TF story) | data limit: Kevin's entry TF 30m not derivable from H1 |
| TRAIN | TRS1-G | GBPUSD | trade | M | buy 1H/15m @1.2909 | same-dir orders 0, opposite 0, bias frac(dir)=0.0 | no aligned storyline bias in engine during window (spec ambiguity: storyline/alignment gate; Kevin may use a weaker/lower-TF story) | data limit: Kevin's entry TF 15m not derivable from H1; data limit: signal TF 1H |
| TRAIN | TRS1-K | CADJPY | trade | H | sell W/15m @105.22 | same-dir orders 0, opposite 0, bias frac(dir)=0.0 | no aligned storyline bias in engine during window (spec ambiguity: storyline/alignment gate; Kevin may use a weaker/lower-TF story) | data limit: Kevin's entry TF 15m not derivable from H1 |
| TRAIN | TRS1-S | CADJPY | trade | L | sell 4H/1H | same-dir orders 0, opposite 0, bias frac(dir)=0.0 | no aligned storyline bias in engine during window (spec ambiguity: storyline/alignment gate; Kevin may use a weaker/lower-TF story) |  |
| TRAIN | TRS2-AU | AUDUSD | trade | M | sell 4H/15m @0.63167 | same-dir orders 0, opposite 0, bias frac(dir)=0.0 | no aligned storyline bias in engine during window (spec ambiguity: storyline/alignment gate; Kevin may use a weaker/lower-TF story) | data limit: Kevin's entry TF 15m not derivable from H1 |
| TRAIN | TRS2-EJ | EURJPY | trade | M | buy 1H/1H @161.92 | same-dir orders 0, opposite 0, bias frac(dir)=0.0 | no aligned storyline bias in engine during window (spec ambiguity: storyline/alignment gate; Kevin may use a weaker/lower-TF story) | data limit: signal TF 1H |
| TRAIN | TRS2-NZ | NZDUSD | trade | L | sell D/30m | same-dir orders 0, opposite 0, bias frac(dir)=0.0 | no aligned storyline bias in engine during window (spec ambiguity: storyline/alignment gate; Kevin may use a weaker/lower-TF story) | data limit: Kevin's entry TF 30m not derivable from H1 |
| TRAIN | VD-V7 | GBPAUD | trade | L | buy M/4H @1.9555 | same-dir orders 0, opposite 0, bias frac(dir)=0.0 | no aligned storyline bias in engine during window (spec ambiguity: storyline/alignment gate; Kevin may use a weaker/lower-TF story) |  |
| TRAIN | WR-A5 | EURAUD | trade | L | sell 4H/4H | same-dir orders 0, opposite 0, bias frac(dir)=0.76 | bias ok but entry rejected (stop_cap x12): spec ambiguity (zone geometry/target/RR rule) |  |
| TRAIN | WR2-E4 | EURCHF | trade | M | sell 1D/4H @0.915 | same-dir orders 0, opposite 0, bias frac(dir)=0.0 | no aligned storyline bias in engine during window (spec ambiguity: storyline/alignment gate; Kevin may use a weaker/lower-TF story) |  |
| TRAIN | WR2-G4 | CHFJPY | trade | M | buy 1D/4H @199.434 | same-dir orders 0, opposite 0, bias frac(dir)=0.0 | no aligned storyline bias in engine during window (spec ambiguity: storyline/alignment gate; Kevin may use a weaker/lower-TF story) |  |
| TRAIN | WR2-G5 | CHFJPY | trade | M | buy 4H/4H @201.472 | same-dir orders 0, opposite 0, bias frac(dir)=0.06 | bias ok but entry rejected (min_rr x1): spec ambiguity (zone geometry/target/RR rule) | ground-truth error/ambiguity (date or price flagged `mismatch` in verification) |
| TRAIN | WR2-H2 | NZDCAD | trade | L | unknown 4H/4H | direction unknown | not scored | direction unknown |
| HOLD-OUT | AI-A1 | EURGBP | bias | H | buy W/W | story=None dirs={'4H': 1, 'D': -1, 'W': -1, 'M': 1} | engine has no aligned storyline bias at window end (spec ambiguity: gate/storyline); signal-TF MRB dir also differs |  |
| HOLD-OUT | AI-A2 | EURGBP | bias | M | buy D/D | story=None dirs={'4H': 1, 'D': 1, 'W': -1, 'M': 1} | engine has no aligned storyline bias at window end (spec ambiguity: gate/storyline); signal-TF MRB dir matches |  |
| HOLD-OUT | PI-P2 | USDCAD | bias | L | unknown W/D | direction unknown/none | not scored | direction unknown/none |
| HOLD-OUT | VD-V2 | NZDUSD | bias | L | sell M/D | story=None dirs={'4H': -1, 'D': -1, 'W': 1, 'M': -1} | engine has no aligned storyline bias at window end (spec ambiguity: gate/storyline); signal-TF MRB dir matches |  |
| HOLD-OUT | WR2-E1 | EURCHF | bias | M | sell M/M | story=None dirs={'4H': -1, 'D': -1, 'W': -1, 'M': -1} | engine has no aligned storyline bias at window end (spec ambiguity: gate/storyline); signal-TF MRB dir matches |  data limit: window starts before H1 data (2022-12) |
| HOLD-OUT | WR2-G2 | CHFJPY | bias | M | buy W/W | story=None dirs={'4H': 1, 'D': 1, 'W': 1, 'M': 1} | engine has no aligned storyline bias at window end (spec ambiguity: gate/storyline); signal-TF MRB dir matches |  |
| HOLD-OUT | D4-3 | USDJPY | no_trade | M | buy 4H/2H |  | engine signalled where Kevin had no trade (Kevin discretion / spec ambiguity) | [{'dir': 1, 'entry': 160.248, 'created': '2026-03-29 23:00:00+00:00', 'status': 'FILLED'}] |
| HOLD-OUT | AI-A3 | EURGBP | trade | M | buy 4H/4H @0.866 | same-dir orders 0, opposite 0, bias frac(dir)=0.0 | engine bias opposite to Kevin's during window (spec ambiguity: alignment gate / storyline pick, or Kevin discretion) |  |
| HOLD-OUT | AM-2a | GBPUSD | trade | L | buy 4H/30m | same-dir orders 0, opposite 0, bias frac(dir)=0.0 | engine bias opposite to Kevin's during window (spec ambiguity: alignment gate / storyline pick, or Kevin discretion) | data limit: Kevin's entry TF 30m not derivable from H1 |
| HOLD-OUT | D3-4 | CADCHF | trade | H | sell 4H/1H @0.57541 | same-dir orders 0, opposite 0, bias frac(dir)=1.0 | bias ok but entry rejected (min_rr x4): spec ambiguity (zone geometry/target/RR rule) |  |
| HOLD-OUT | D5-5 | GBPCAD | trade | M | sell D/15m @1.8487 | same-dir orders 0, opposite 0, bias frac(dir)=0.0 | no aligned storyline bias in engine during window (spec ambiguity: storyline/alignment gate; Kevin may use a weaker/lower-TF story) | data limit: Kevin's entry TF 15m not derivable from H1 |
| HOLD-OUT | PI-P1 | USDCAD | trade | M | sell W/1H | same-dir orders 0, opposite 0, bias frac(dir)=0.0 | no aligned storyline bias in engine during window (spec ambiguity: storyline/alignment gate; Kevin may use a weaker/lower-TF story) |  |
| HOLD-OUT | TD-E1 | XAUUSD | trade | M | sell D/1H @3364.58 | no price file (data limit) | not scored | no price file (data limit) |
| HOLD-OUT | TN-E1 | EURGBP | trade | L | sell 4H/1H | same-dir orders 0, opposite 0, bias frac(dir)=0.0 | no aligned storyline bias in engine during window (spec ambiguity: storyline/alignment gate; Kevin may use a weaker/lower-TF story) |  |
| HOLD-OUT | TN-E3 | EURJPY | trade | M | sell M/1H @177.519 | same-dir orders 0, opposite 0, bias frac(dir)=0.0 | no aligned storyline bias in engine during window (spec ambiguity: storyline/alignment gate; Kevin may use a weaker/lower-TF story) |  |
| HOLD-OUT | TN2-X1 | XAUUSD | trade | M | sell D/30m @3998.6 | no price file (data limit) | not scored | no price file (data limit) |
| HOLD-OUT | TR-A1 | XAUUSD | trade | H | sell 4H/1H @3364.6 | no price file (data limit) | not scored | no price file (data limit) |
| HOLD-OUT | TR-A2a | AUDJPY | trade | M | buy 4H/1H @92.342 | same-dir orders 0, opposite 0, bias frac(dir)=0.0 | no aligned storyline bias in engine during window (spec ambiguity: storyline/alignment gate; Kevin may use a weaker/lower-TF story) |  |
| HOLD-OUT | TR-A2c | AUDJPY | trade | L | buy 4H/30m @92.505 | same-dir orders 0, opposite 0, bias frac(dir)=0.0 | no aligned storyline bias in engine during window (spec ambiguity: storyline/alignment gate; Kevin may use a weaker/lower-TF story) | data limit: Kevin's entry TF 30m not derivable from H1; ground-truth error/ambiguity (date or price flagged `mismatch` in verification) |
| HOLD-OUT | WR-A4 | EURAUD | trade | H | sell 4H/4H @1.67481 | same-dir orders 0, opposite 0, bias frac(dir)=0.77 | bias ok but entry rejected (stop_cap x12): spec ambiguity (zone geometry/target/RR rule) |  |
| HOLD-OUT | WR-B2 | GBPAUD | trade | H | sell 4H/2H @1.91249 | same-dir orders 0, opposite 0, bias frac(dir)=0.32 | bias ok but entry rejected (stop_cap x1): spec ambiguity (zone geometry/target/RR rule) | data limit: Kevin's entry TF 2H not derivable from H1 |
| HOLD-OUT | WR2-H1 | AUDCHF | trade | M | buy 4H/4H @0.54641 | same-dir orders 0, opposite 0, bias frac(dir)=0.81 | bias ok but entry rejected (zone_used x1): spec ambiguity (zone geometry/target/RR rule) | ground-truth error/ambiguity (date or price flagged `mismatch` in verification) |

## Matches

- TRAIN D3-1 (bias, conf M)
- TRAIN WR-A1 (bias, conf H)
- TRAIN WR-A2 (bias, conf M)
- TRAIN WR-B1 (bias, conf M)
- TRAIN D3-2 (level, conf M)
- TRAIN KL-E4 (level, conf L)
- TRAIN WR-A3 (level, conf M)
- TRAIN WR12-2 (level, conf L)
- TRAIN D4-2 (no_trade, conf M)
- TRAIN HF-B3 (no_trade, conf L)
- TRAIN TRS1-A (no_trade, conf L)
- TRAIN TRS2-EA (no_trade, conf M)
- HOLD-OUT WR2-G3 (bias, conf M)
- HOLD-OUT TN-E2 (no_trade, conf M)
- HOLD-OUT TN2-X2 (no_trade, conf L)
- HOLD-OUT TN2-X3 (no_trade, conf M)
- HOLD-OUT BB-E3 (trade, conf M)
