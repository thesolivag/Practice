"""Every UNDETERMINED parameter, with spec default and source reference.

Source tags: spec/01 = 01_structure.md, spec/02 = 02_levels.md, spec/03 = 03_storyline.md,
spec/04 = 04_entry_risk.md.  `PARAM_SOURCES[name] = (default, source, note)`.
"""
from dataclasses import dataclass, field, fields, replace
from typing import Optional, Tuple, Dict


@dataclass(frozen=True)
class Params:
    # ---- calendar / bars (spec/01 s9 "Which bar-close time anchors D/W"; spec/03 s0.2 candle roll)
    roll_tz: str = "America/New_York"
    roll_hour_local: int = 17          # FX day rolls 17:00 NY (verified on H1 data: 21:00 UTC summer, 22:00 UTC winter)
    use_3d: bool = False               # spec/01 s7 "3D optional"
    use_2h: bool = False               # spec/05 B: build 2H bars and allow 2H entries (default off)
    # ---- structure (spec/01 s9)
    k_pivot: int = 1                   # K_PIVOT
    mrb_swing_n: int = 2               # spec/03 s8 MRB_SWING_N (direction/alignment swings)
    dir_protected: bool = False        # CHANGES.md C7 (component validation): TF direction flips only when the PROTECTED swing (low that launched the last BOS, mirrored) is closed through; a minor opposite break is a CHOCH, not a flip
    swing_n: int = 1                   # spec/03 s8 SWING_N (breakout reference R)
    break_eps: float = 0.0             # BREAK_EPS (strict inequality, settled S1)
    n_sweep_bars: int = 1              # N_SWEEP_BARS
    max_lookback_bars: int = 60        # spec/01 s9 "Max lookback for last swing before tap"
    idm_lookback_bars: int = 20        # IDM pick: nearest minor pivot (spec/01 s9; window is mine, see COVERAGE)
    stack: Tuple[str, ...] = ("M", "W", "D", "4H")   # spec/01 s7 alignment stack (3D inserted if use_3d)
    # ---- levels (spec/02 s8)
    tol_overlap_frac: float = 1e-4     # P1 TOL_OVERLAP = 0.010% of price (also used as "same price" for OC pairs)
    oc_gap_atr: float = 0.0            # CHANGES.md C6 (component validation): open-close "same price" = |c2.open - c1.close| <= oc_gap_atr * ATR14(TF) (0 = off: only tol_overlap_frac).  His 3 drawn OC lines with a visible gap sit at 0.09-0.12 ATR
    anchor: str = "c1.close"           # P2
    brk_buf: float = 0.0               # P3 BRK_BUF
    level_max_age_bars: int = 200      # P4 (none for M/W)
    flip_tf: str = "own"               # P5 own-TF closes
    max_flips: int = 3                 # P7
    fresh_bonus: int = 1               # P10 grade bonus for fresh K
    min_body: float = 0.0              # P11 (doji skipped when body <= min_body)
    # ---- storyline (spec/03 s8)
    build_tfs: Tuple[str, ...] = ("M", "W", "D")
    allow_h4_origin: bool = False
    grade_high_max_periods: int = 2    # GRADE_NEXT_PERIOD_BARS 1-2 HIGH, >=3 MEDIUM, 0 LOW
    pending_max_b_bars: Optional[int] = None   # PENDING_MAX_B_BARS (none)
    gate_mode: str = "WD4"             # WD4 | WD | 2of3 | none | HTF | HTFM | grade | counter_trend  (grade: see min_align_score)  (spec/03 s5.3; counter_trend = WD4 with-trend ladder PLUS the separate CT ladder, spec/05 A)
    t8_done: bool = True               # T8: CONFIRMED -> DONE when the final storyline target is tagged (False: stays CONFIRMED until invalidated/superseded)
    gate_h4_required: bool = True      # GATE_H4_REQUIRED
    overlap_no_bo: bool = False        # OVERLAP_NO_BO (not implemented: always False, see COVERAGE)
    overlap_collapse: bool = True      # spec/03 s2.3: W/M level coinciding with L(B) level -> B' = L(B)
    n6_exclude_rej_range: bool = True   # T6 'target tagged before breakout': ignore targets inside the rejection candle's own range
    use_single_candle_liq: bool = False  # settled S3 / C3 optional
    monthly_inval_price: str = "wick"  # spec/03 s6
    # ---- entry / risk (spec/04 s7)
    zone_cluster: int = 1              # origin candle cluster size (body range of pivot candle)
    zone_gate_htf_levels: bool = True   # also accept a zone sitting on a key level of the next-higher TF (04 s2.6), not only inside the rejection candle
    zone_htf_level_tol_frac: float = 5e-4  # 0.05% of price margin around the zone for that test
    zone_htf_gate: bool = True         # zone must lie inside HTF rejection candle range (04 s2.1 step 4)
    stop_buffer_min_pips: float = 1.0
    stop_buffer_zone_frac: float = 0.0
    stop_min_total_pips: float = 5.0   # minimum stop LENGTH in pips (S2: '5 pips stop', asm-day-3 421-433s); 0 = off
    stop_cap_fx_pips: float = 20.0
    stop_cap_jpy_pips: float = 30.0
    entry_target_books: str = "B"        # key-level books searched for the entry target T1: B (storyline TF only; spec/03 s7 T3) | BL (also the dense breakout-TF levels)
    cancel_target_first: bool = True   # 04 s2.1.5 / BB 2822-2862s: cancel a pending order once T1 was tagged before the entry touch
    target_first_on_close: bool = False  # pending order is cancelled when T1 is tagged before the entry: by a wick (False) or by a close (True)
    min_rr: float = 3.5                # spec/04 s7 (spec/03 says advisory 3; entry section owns: 4.0)
    t2_advance: bool = False           # default single target T1
    max_setups_per_day: int = 1
    max_entries_per_setup: int = 2
    daily_loss_cap_r: float = 1.0
    stop_after_daily_win: bool = True
    # ---- counter-trend ladder (spec/05 A; only active when gate_mode == "counter_trend")
    ct_build_tfs: Tuple[str, ...] = ("D", "W")
    ct_require_fresh: bool = True      # spec/05 A4 (day-5 588-594): only a fresh level
    ct_max_age_hours: float = 96.0     # UNDETERMINED (how-to-find 890-911: breakout next day or next two days); hours since the lower-TF breakout
    ct_require_next_period: bool = False   # A4: next-day breakout only (course: best, not mandatory)
    ct_require_zone_kl: bool = False   # A4: entry zone must sit on a KL of the next-higher TF
    ct_stop_cap_fx_pips: float = 15.0  # A3 (day-5 1126-1140)
    ct_stop_cap_jpy_pips: float = 23.0
    ct_min_rr: float = 3.5
    ct_grade_penalty: int = 2          # A4: counter trade is lower grade
    ct_max_grade: str = "A"            # never A+
    # ---- engulf-bias path (spec/05 C) and retest-of-BOS lifecycle (spec/05 D): separate modules, default off
    engulf_bias: bool = False
    eb_max_age_4h: int = 12
    eb_require_fresh: bool = True      # the key level must be fresh before the engulf candle
    eb_require_d_level: bool = True    # the level is a daily level, or a 4H level within eb_d_prox_frac of one (trade-review: 4H 92.400 / daily 92.434)
    eb_d_prox_frac: float = 1e-3
    retest_bos: bool = False
    rb_max_age_d: int = 5
    rb_life_hours: float = 24.0
    entry_tfs: Tuple[Tuple[str, Tuple[str, ...]], ...] = (("M", ("4H",)), ("W", ("4H", "1H")), ("D", ("4H", "1H")))
    enable_engulf_model: bool = False  # 04 s2.4 (confidence), off by default
    engulf_strict_sweep: bool = True   # c2.low < c1.low strictly
    pending_max_bars: Optional[int] = None  # none stated (04 s2.1 step 5)
    cancel_gap_beyond_stop: bool = True   # VERIFICATION V1: a limit whose bar OPENS at/beyond the stop is cancelled (no valid fill). False = legacy defect: filled at the open, then 'stopped' at the stop price = phantom +1R.
    fill_through_pips: float = 0.0     # limit fill rule: 0 = fills when the bar's low/high TOUCHES the limit (<=); x>0 = needs to trade x pips beyond it (profit_eval.py test)
    same_bar_priority: str = "stop"    # conservative: if stop and target both inside one bar, stop first
    # ---- ENGINE_ALIGNMENT (kk2/telegram/ENGINE_ALIGNMENT.md): findings from Kevin's real Telegram trades, all default OFF / neutral
    min_align_score: int = 0           # (a) gate_mode="grade": the alignment gate becomes a grade; a storyline passes when >= this many of the stack TFs (M/W/D/4H) agree. 0 = no filter. Every order stores flags['align_score'] in any gate mode
    d_confirm_h1: bool = False         # (b) a D storyline may also be confirmed by an H1 close beyond the H1 breakout reference (anchored at the first H1 tap of K), not only by the 4H breakout; flagged h1_confirm, lower grade
    h1_confirm_grade_steps: int = 1    # (b) story grade is lowered this many steps (HIGH->MEDIUM->LOW) when the H1 break confirmed it
    target_mode: str = "story"         # (c) DEFAULT CHANGED nearest -> story (ENGINE_ALIGNMENT.md: pre-registered TRAIN and TEST rule passed; PRE_ALIGN keeps "nearest").  nearest = nearest un-swept target (spec 7.3, unchanged) | first_ok = nearest candidate (B-TF fresh level or un-swept B/L swing) that pays >= min_rr, further out instead of relaxing min_rr | story = the storyline's final target (03 s7) whenever it lies beyond the entry and pays >= min_rr, else first_ok
    target_max_rr: float = 0.0         # (c) first_ok/story: candidates beyond this RR are skipped (0 = no cap)
    partial_r: float = 0.0             # (e) bank partial_frac of the position when price reaches +partial_r R (0 = off). Not on the fill bar (its far extreme may precede the fill); stop-first when stop and partial share a bar
    partial_frac: float = 0.5
    be_r: float = 0.0                  # (e) move the stop to the entry (break-even) once price reached +be_r R; effective from the NEXT bar (0 = off)
    opp_block_r: float = 0.0           # (f) skip an order if a FRESH opposing D/W/M key level lies between entry and target within opp_block_r R of the entry (spec/02 4.3 hard block; 0 = off)
    # ---- ENGINE_M15 (kk2/telegram/ENGINE_M15.md): M15 base data, intra-hour execution, XAUUSD, LTF refinement
    exec_tf: str = "auto"              # bar on which fills / exits / partial / BE are managed: auto = the finest base TF (15m when the engine is fed M15, 1H when fed H1); "1H" = the old H1 execution (regression mode: identical to the H1-file results)
    ltf_refine: bool = False           # course refinement (asm reviews / live trades, NOT the taught base model): a 4H/2H CM zone is not traded directly; once price taps it, a 30m CM (break whose V-shape origin lies inside the zone) gives the entry; no 30m V-shape in the zone -> 15m CM with inducement required.  Needs M15 base data
    ltf_require_idm_15m: bool = True   # 15m refinement only with a 15m inducement (course: 'inducement required on 15m')
    xau_stop_buffer_pips: float = 10.0  # XAUUSD pip = 0.10 USD (REPORT rec 7).  spec/04 s7: XAU buffer 1.0-1.5 pts on 30m -> $1.0
    xau_stop_min_pips: float = 30.0    # $3 stop-length floor (mine: his XAU stops p25 $4.8, min ~$3; the FX 5-pip floor scaled)
    xau_stop_cap_pips: float = 320.0   # spec/04 s4: XAU cap 32 pts for 4H (2H uses it too)
    xau_stop_cap_ltf_pips: float = 100.0   # spec/04 s4: XAU 10 pts for 1H/30m entries (15m too)
    # ---- FORENSICS (kk2/telegram/FORENSICS.md): concept fixes from Kevin's own setups, all default OFF / neutral
    entry_model: str = "cm"            # F3: cm = continuation-model origin zone (spec/04 2.1) | bo_retest = limit at the broken entry-TF swing close (his 'break out retest', post 5777)
    bo_stop_pips: float = 10.0         # F3: stop distance beyond the retest level, FX pips (his drawn stops: median 8-11 pips by pair class, VERIFY_M1 s4; 'usually 5/10/14 pips', post 1528)
    bo_stop_pips_xau: float = 65.0     # F3: XAUUSD ($6.5; his median $6.4)
    bo_htf_gate: bool = True           # F3: the retest level must pass the same HTF-zone test as a CM zone (inside the rejection candle or on a next-higher-TF KL)
    grade_a_plus_min: int = 8
    grade_a_min: int = 5

    def entry_tfs_for(self, b: str):
        t = tuple(dict(self.entry_tfs).get(b, ("1H",) if b == "4H" else ()))      # 4H-origin stories (allow_h4_origin) enter on 1H
        if self.use_2h and "4H" in t and "2H" not in t:                          # spec/05 B: refinement chain 4H -> 2H -> 1H
            t = t[:t.index("4H") + 1] + ("2H",) + t[t.index("4H") + 1:]
        return t

    def stack_tfs(self):
        if self.use_3d:
            s = list(self.stack)
            s.insert(s.index("D"), "3D")
            return tuple(s)
        return self.stack


DEFAULT = Params()
PRE_ALIGN = replace(DEFAULT, target_mode="nearest")   # the default before ENGINE_ALIGNMENT (kk2/telegram/ENGINE_ALIGNMENT.md); every report written before it reproduces with this preset
CT_FIX = replace(DEFAULT, target_mode="nearest", oc_gap_atr=0.12)     # component-validation proposals (CHANGES.md C6: oc_gap_atr; C7 dir_protected rejected, not in preset); opt-in, replay results of DEFAULT unchanged
# ENGINE_M15 presets (feed the engine M15 bars; kk2/telegram/ENGINE_M15.md).  Course: the TAUGHT entry TFs are 4H and 2H (1H for tighter risk);
# 15m/30m appear only as refinements in reviews / live trades.
TAUGHT = replace(DEFAULT, use_2h=True, entry_tfs=(("M", ("4H",)), ("W", ("4H",)), ("D", ("4H",))))     # primary: 4H + 2H entries (use_2h inserts 2H after 4H)
TAUGHT_1H = replace(DEFAULT, use_2h=True)                                                            # 4H + 2H + 1H (tighter-risk variant)
TAUGHT_LTF = replace(TAUGHT, ltf_refine=True)                                                         # 4H/2H zone refined on 30m -> 15m (+IDM), scored separately
LEGACY = replace(DEFAULT, target_mode="nearest", n6_exclude_rej_range=False, entry_target_books="BL", stop_buffer_min_pips=5.0, stop_buffer_zone_frac=0.5, stop_min_total_pips=0.0,
                 min_rr=4.0, zone_gate_htf_levels=False)     # the pre-diagnosis defaults (kk2/replay/CHANGES.md); kept for before/after runs

PARAM_SOURCES: Dict[str, tuple] = {
    "roll_tz/roll_hour_local": ("America/New_York 17:00", "spec/03 s0.2, spec/01 s9", "verified from H1 data: week opens Sun 21:00 UTC (DST) / 22:00 UTC, last Fri bar 20:00/21:00 UTC"),
    "use_3d": (False, "spec/01 s7, spec/03 s5.3", "3D optional extra confirming TF"),
    "k_pivot": (1, "spec/01 s9 K_PIVOT", "closes each side"),
    "mrb_swing_n": (2, "spec/03 s8", "alignment/direction swings"),
    "swing_n": (1, "spec/03 s8", "breakout reference R vertex size"),
    "break_eps": (0.0, "spec/01 s3,s9", "strict inequality"),
    "n_sweep_bars": (1, "spec/01 s9", "close-back window"),
    "max_lookback_bars": (60, "spec/01 s9", "lower-TF bars"),
    "idm_lookback_bars": (20, "spec/01 s9 (IDM pick)", "window value is an implementation choice"),
    "tol_overlap_frac": (1e-4, "spec/02 P1", "0.010% of price; 03 s8 alternative 0.05*ATR14 not implemented"),
    "anchor": ("c1.close", "spec/02 P2", ""),
    "oc_gap_atr": (0.0, "component validation C6 (CT005/CT071/CT072)", "opt-in; 0.12*ATR14 reproduces his 3 gap-OC lines (0.09-0.12 ATR)"),
    "dir_protected": (False, "component validation C7 (CT004/CT048; all-in-1 s7, price-intention s9)", "opt-in; flip only on the protected swing"),
    "brk_buf": (0.0, "spec/02 P3", ""),
    "level_max_age_bars": (200, "spec/02 P4", "none for M/W"),
    "flip_tf": ("own", "spec/02 P5", "variant own-or-4H not implemented"),
    "max_flips": (3, "spec/02 P7", "retire level"),
    "fresh_bonus": (1, "spec/02 P10", "grade +1"),
    "min_body": (0.0, "spec/02 P11", ""),
    "grade_high_max_periods": (2, "spec/03 s3.5, s8", "0 LOW, 1-2 HIGH, >=3 MEDIUM"),
    "pending_max_b_bars": (None, "spec/03 s8", ""),
    "gate_h4_required": (True, "spec/03 s8", ""),
    "overlap_no_bo": (False, "spec/03 s8", "kept False"),
    "overlap_collapse": (True, "spec/03 s2.3 (A1, H)", ""),
    "zone_cluster": (1, "spec/04 s7 zone geometry", "body of origin candle"),
    "zone_htf_gate": (True, "spec/04 s2.1.4", ""),
    "stop_buffer_min_pips": (1.0, "spec/04 s4 S1 + frames (CHANGES.md C2)", "was 5.0; Kevin's 4H stops sit at the origin wick +-1.5 pip"),
    "stop_buffer_zone_frac": (0.0, "CHANGES.md C2", "was 0.5"),
    "stop_min_total_pips": (5.0, "spec/04 s4 S2, asm-day-3 421-433s", "5 pips is the stop LENGTH floor, not a buffer"),
    "n6_exclude_rej_range": (True, "spec/03 T6/N6; asm-trade-review 1766-1779s (CHANGES.md C1)", "target must lie beyond the rejection candle's own range"),
    "zone_gate_htf_levels": (True, "spec/04 s2.6; asm-how-to-find-good-setup 972-1031s (CHANGES.md C4)", "zone on a next-higher-TF KL also passes"),
    "entry_target_books": ("B", "spec/03 s7 T3, spec/04 s5.1; asm-day-4 weekly KL 1.39172 (CHANGES.md C5)", "was BL: breakout-TF levels are dense and made T1 sit 0-3 pips from the entry"),
    "cancel_target_first": (True, "spec/04 s2.1.5", "False tested and rejected (CHANGES.md)"),
    "target_first_on_close": (False, "diagnostic", "tested, no effect"),
    "gate_mode": ("WD4", "spec/03 s5.3", "WD | 2of3 | none are diagnostic variants, rejected (CHANGES.md)"),
    "stop_cap_fx_pips": (20.0, "spec/04 s4 S3/s7", ""),
    "stop_cap_jpy_pips": (30.0, "spec/04 s4/s7", ""),
    "min_rr": (3.5, "spec/04 s5.2 (3.81 shown, D3-3 3.91) (CHANGES.md C3)", "was 4.0; 03 s8 says 3 advisory"),
    "max_setups_per_day": (1, "spec/04 s7", ""),
    "max_entries_per_setup": (2, "spec/04 s7", ""),
    "daily_loss_cap_r": (1.0, "spec/04 s7", ""),
    "stop_after_daily_win": (True, "spec/04 s7", ""),
    "enable_engulf_model": (False, "spec/04 s2.4", ""),
    "same_bar_priority": ("stop", "engine choice", "conservative; not in spec"),
    "use_2h": (False, "spec/05 B", "2H bars + 2H entries (4H -> 2H -> 1H refinement); default off"),
    "gate_mode=counter_trend": ("off", "spec/05 A", "with-trend WD4 ladder unchanged + separate CT ladder (ladder='CT', f_counter_trend=True)"),
    "ct_max_age_hours": (96.0, "spec/05 A4 (how-to-find 890-911), UNDETERMINED", "L confidence"),
    "ct_stop_cap_fx_pips/jpy": (15.0, "spec/05 A3 (day-5 1126-1140)", "JPY 23 = same 1.5x ratio as 04 S3"),
    "ct_grade_penalty/max_grade": (2, "spec/05 A4", "counter trade is lower grade; never A+"),
    "ct_require_fresh/next_period/zone_kl": (True, "spec/05 A4", "fresh is on; next-period and zone-on-KL are optional filters, default off"),
    "engulf_bias/eb_*": (False, "spec/05 C (asm-trade-review 960-1180, 1830-1945)", "separate module, default off"),
    "min_align_score + gate_mode=grade": (0, "ENGINE_ALIGNMENT (a)", "alignment as a grade: his full W+D+4H alignment in only 27% of trades; align_score flag always stored"),
    "d_confirm_h1/h1_confirm_grade_steps": (False, "ENGINE_ALIGNMENT (b), REPORT rec 4", "H1 breakout confirms a D storyline at a lower grade"),
    "target_mode/target_max_rr": ("story", "ENGINE_ALIGNMENT (c), REPORT rec 2, spec/03 s7", "storyline final target (else the first liquidity paying min_rr) instead of relaxing min_rr; was nearest (PRE_ALIGN)"),
    "partial_r/partial_frac/be_r": (0.0, "ENGINE_ALIGNMENT (e), REPORT rec 6", "partial + break-even exit management; default single target"),
    "opp_block_r": (0.0, "ENGINE_ALIGNMENT (f), spec/02 4.3, REPORT rec 5", "hard block into a fresh opposing D/W/M level"),
    "exec_tf": ("auto", "ENGINE_M15", "fills/exits on the finest base bar (M15); '1H' reproduces the H1-file engine exactly"),
    "ltf_refine/ltf_require_idm_15m": (False, "ENGINE_M15; spec/04 s2.6 refinement, course reviews/live trades", "30m V-shape inside the 4H/2H zone, else 15m with inducement; default off"),
    "xau_*": ("pip 0.10, buffer $1, floor $3, cap $32 (4H/2H) / $10 (1H and below)", "spec/04 s4/s7, REPORT rec 7", "floor is mine"),
    "entry_model/bo_*": ("cm", "FORENSICS F3 (post 5777 'my entries are simply break out retest')", "bo_retest = limit at the broken swing; fixed stop 10 pips FX / $6.5 XAU (his medians); default cm"),
    "t8_done=False": (True, "FORENSICS F1 (storyline lifecycle)", "a CONFIRMED storyline stays alive after its final target is tagged, until invalidated or superseded"),
    "retest_bos/rb_*": (False, "spec/05 D (asm-weekly-recap 736-770)", "separate module, default off"),
}
