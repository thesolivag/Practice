# Spec coverage (kk2/engine)

Status: I = implemented, P = partial, D = deferred, S = skipped. Spec ids cited in code comments.
Bars: 17:00 America/New_York roll verified on data (week opens Sun 21:00/22:00 UTC, last Fri bar 20:00/21:00 UTC); M/W/D/4H/1H (+3D optional).

## 01 structure
- SW1 pivots on closes, confirmed after k closes, ties earliest: I (structure.py)
- SW2 alternation collapse: I; the "HL only if it made a HH" skip rule: D (labels only)
- SW3 swing price = close (wick kept for liquidity): I. Trend state: I. RG1/RG2 range + close-based loss: I (helpers, not a gate)
- RG3 counter-aligned trading range: P (counter_trend flag, grade -1, no TP cap)
- Sec 3 BOS/BMS strict close breaks, BREAK_EPS=0: I. CHoCH/EXB-vs-internal distinction: P (CHoCH only via same-candle rule)
- Sec 4 HTF-tap breakout reference, same-candle CHoCH -> R2, lookback 60, next-day grade, nesting: I (structure.breakout_reference, story.py). "Remove tapping candle"/15m fallback: S (no sub-1H data)
- Sec 5 sweeps (wick, close back): I. Inducement flag: I (grade only). Engineered liquidity: S (optional)
- Sec 6 AMS A/B/C state machine: D (not needed by entry rules; fractal ABC)
- Sec 7 MR1 most-recent-break direction, alignment stack, 3D optional: I. Most-recent-zone rule: I for entry zones. Re-entry "wait for another break": P
## 02 levels
- Detection A/V/OC, anchor c1.close, doji skipped, OC shared-price tolerance: I. 2.5/6.5 LTF mirror search (P8): D
- Role table, close-based break, lifecycle FRESH/USED/FLIPPED_*, MAX_FLIPS retire, age P4: I
- 5.1 reaction credit (fresh before tap, deepest, newest): I. 5.2-5.4 selection: P (highest-B in bias). 5.5 aggressive entry at last level: D
- 6 overlap/groups: I (flag, collapse W/M->L(B), TP at overlap). 6.2 D/4H overlap "skipped_tf": D
- 7 IRL/ERL naming: S (operational only); 7.2-7.3 untapped target: I; 7.5 ladder: P (t2_advance param unused); 7.7 single-candle liquidity: S (optional, off)
- 7.8/4.3 hard block vs fresh opposing level: D (fresh is a grade bonus only)
## 03 storyline
- Machine T1-T8 (rejection on B close, R anchored at first tap, CHOCH_ONLY, grades LOW/HIGH/MEDIUM, flags, invalidation incl. monthly weekly-close rule, supersede, target-tagged abandon): I
- Early (same-period) break buffering: I (retro scan at B close). pre_close_attempt flag: S
- 2.3 overlap collapse: I; OVERLAP_NO_BO: S (False). 5.2 MRB per TF (k=2): I. 5.3 gate W+D+4H(+M non-contradicting): I; N5 HTF opposition, N7, N8, N10: D/S
- 5.4 counter-monthly: P (flag + grade penalty only). Sec 7 targets T1 R, T2 un-swept, T3 next B-TF level, DONE on final: I
## 04 entry/risk
- 2.1 CM limit at origin body near edge, used-zone skip, newest zone wins, HTF-zone gate, trigger only if target not tagged first: I. "Clean/accumulation" check: S
- ENGINE_ALIGNMENT (kk2/telegram/ENGINE_ALIGNMENT.md): T1 = storyline final target when it pays min_rr, else the first liquidity that does (`target_mode="story"`, DEFAULT since this session; `PRE_ALIGN` = nearest). Opt-in: alignment grade (`gate_mode="grade"`), H1 confirmation of D stories, partial/BE exits, fresh-opposing-HTF-level block (02 4.3, was D).
- 2.2 third candle: subsumed in 2.1. 2.3 lower-TF breakout entry: D. 2.4 fully engulfing: I (off by default). 2.6 refinement: P (4H and 1H both tried, 1H alt when 4H stop too wide; 2H/30m/15m not derivable from H1)
- S1-S3 stop beyond far edge + buffer, pair-class cap: I. Targets T1 un-swept/overlap, MIN_RR 4: I. Grades A+/A/B: I (thresholds are mine). Day/setup limits, daily win/loss stop: I. Risk sizing, consistency cap: S (R-multiples only). S5 manual exit, BE/trail: S
## Known gaps
Spec ambiguities resolved by me (documented in params.py): R2 geometry, zone gate, grade score weights, same-bar stop priority, entry fill model (limit at near edge, gap fills at open). No calibration against replay/ground_truth.json was done.

## 05 counter-trend / 2H / engulf-bias / retest-of-BOS (all default OFF; ladders.py)
- A CT ladder: I (`gate_mode="counter_trend"`; storylines B in D/W that FAIL the WD4 gate, fresh, <= ct_max_age_hours; stop cap 15 pips, grade -2 and <= A, flag `counter_trend`, `ladder="CT"`, daily limits kept per ladder). A2 target advance only on a 4H close: D (engine uses nearest un-swept target). A4 fresh-opposing-level block: D. M origin: S.
- B 2H: I (`use_2h`; 2H bars on the 4H clock, CM/engulf entry models on 2H, HTF zone check against the 4H book).
- C engulf bias: I (`engulf_bias`, ladder `EB`, entries on 2H/1H only). Thresholds (fresh D level or 4H level within 0.1% of a D level, 12 4H bars life) are mine.
- D retest of BOS: I (`retest_bos`, ladder `RB`, with-trend; arms on the first H1 retest inside the forming D candle).

## ENGINE_M15 (kk2/telegram/ENGINE_M15.md)
- Base data M15: `Engine(pair, m15_frame, p)` detects the bar size; off-session pre-open Sunday M15 bars are dropped; H1 = UTC-hour buckets of M15, every higher TF from that H1 with the unchanged 17:00 NY resampler. On the 26 FX pairs this H1 equals the old H1 files exactly (all hours, all prices). `exec_tf="1H"` reproduces the H1-file engine bit for bit (tests/test_m15.py).
- Execution on M15 (`exec_tf="auto"`): pending fills, stop-vs-target order, partial/BE are managed per M15 bar; a stop and target inside one M15 bar = stop-first, flagged `ambiguous`.
- Presets: `TAUGHT` (4H + 2H entries: the taught entry TFs), `TAUGHT_1H` (+1H, tighter-risk variant), `TAUGHT_LTF` (= TAUGHT + `ltf_refine`).
- 04 s2.6 15m/30m refinement: I as `ltf_refine` (default off, engine/refine.py): 30m V-shape origin inside the armed 4H/2H zone, else 15m with inducement required. 04 s2.3 lower-TF breakout entry stays D.
- XAUUSD: pip $0.10, buffer $1, floor $3 (mine), cap $32 for 4H/2H and $10 for 1H and below (spec/04 s4/s7).
