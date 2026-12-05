"""Every UNDETERMINED parameter, with spec default and source reference.

Source tags: spec/01 = 01_structure.md, spec/02 = 02_levels.md, spec/03 = 03_storyline.md,
spec/04 = 04_entry_risk.md.  `PARAM_SOURCES[name] = (default, source, note)`.
"""
from dataclasses import dataclass, field, fields
from typing import Optional, Tuple, Dict


@dataclass(frozen=True)
class Params:
    # ---- calendar / bars (spec/01 s9 "Which bar-close time anchors D/W"; spec/03 s0.2 candle roll)
    roll_tz: str = "America/New_York"
    roll_hour_local: int = 17          # FX day rolls 17:00 NY (verified on H1 data: 21:00 UTC summer, 22:00 UTC winter)
    use_3d: bool = False               # spec/01 s7 "3D optional"
    # ---- structure (spec/01 s9)
    k_pivot: int = 1                   # K_PIVOT
    mrb_swing_n: int = 2               # spec/03 s8 MRB_SWING_N (direction/alignment swings)
    swing_n: int = 1                   # spec/03 s8 SWING_N (breakout reference R)
    break_eps: float = 0.0             # BREAK_EPS (strict inequality, settled S1)
    n_sweep_bars: int = 1              # N_SWEEP_BARS
    max_lookback_bars: int = 60        # spec/01 s9 "Max lookback for last swing before tap"
    idm_lookback_bars: int = 20        # IDM pick: nearest minor pivot (spec/01 s9; window is mine, see COVERAGE)
    stack: Tuple[str, ...] = ("M", "W", "D", "4H")   # spec/01 s7 alignment stack (3D inserted if use_3d)
    # ---- levels (spec/02 s8)
    tol_overlap_frac: float = 1e-4     # P1 TOL_OVERLAP = 0.010% of price (also used as "same price" for OC pairs)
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
    gate_mode: str = "WD4"             # WD4 | WD | 2of3 | none  (spec/03 s5.3; diagnostic variants)
    gate_h4_required: bool = True      # GATE_H4_REQUIRED
    overlap_no_bo: bool = False        # OVERLAP_NO_BO (not implemented: always False, see COVERAGE)
    overlap_collapse: bool = True      # spec/03 s2.3: W/M level coinciding with L(B) level -> B' = L(B)
    n6_exclude_rej_range: bool = False  # T6 'target tagged before breakout': ignore targets inside the rejection candle's own range
    use_single_candle_liq: bool = False  # settled S3 / C3 optional
    monthly_inval_price: str = "wick"  # spec/03 s6
    # ---- entry / risk (spec/04 s7)
    zone_cluster: int = 1              # origin candle cluster size (body range of pivot candle)
    zone_gate_htf_levels: bool = False  # also accept a zone sitting on a key level of the next-higher TF (04 s2.6), not only inside the rejection candle
    zone_htf_level_tol_frac: float = 5e-4  # 0.05% of price margin around the zone for that test
    zone_htf_gate: bool = True         # zone must lie inside HTF rejection candle range (04 s2.1 step 4)
    stop_buffer_min_pips: float = 5.0
    stop_buffer_zone_frac: float = 0.5
    stop_min_total_pips: float = 0.0   # >0: minimum stop LENGTH in pips (S2 variant); 0 = off
    stop_cap_fx_pips: float = 20.0
    stop_cap_jpy_pips: float = 30.0
    min_rr: float = 4.0                # spec/04 s7 (spec/03 says advisory 3; entry section owns: 4.0)
    t2_advance: bool = False           # default single target T1
    max_setups_per_day: int = 1
    max_entries_per_setup: int = 2
    daily_loss_cap_r: float = 1.0
    stop_after_daily_win: bool = True
    entry_tfs: Tuple[Tuple[str, Tuple[str, ...]], ...] = (("M", ("4H",)), ("W", ("4H", "1H")), ("D", ("4H", "1H")))
    enable_engulf_model: bool = False  # 04 s2.4 (confidence), off by default
    engulf_strict_sweep: bool = True   # c2.low < c1.low strictly
    pending_max_bars: Optional[int] = None  # none stated (04 s2.1 step 5)
    same_bar_priority: str = "stop"    # conservative: if stop and target both inside one bar, stop first
    grade_a_plus_min: int = 8
    grade_a_min: int = 5

    def entry_tfs_for(self, b: str):
        return dict(self.entry_tfs).get(b, ("1H",) if b == "4H" else ())      # 4H-origin stories (allow_h4_origin) enter on 1H

    def stack_tfs(self):
        if self.use_3d:
            s = list(self.stack)
            s.insert(s.index("D"), "3D")
            return tuple(s)
        return self.stack


DEFAULT = Params()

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
    "stop_buffer_min_pips": (5.0, "spec/04 s7", ""),
    "stop_buffer_zone_frac": (0.5, "spec/04 s7", ""),
    "stop_cap_fx_pips": (20.0, "spec/04 s4 S3/s7", ""),
    "stop_cap_jpy_pips": (30.0, "spec/04 s4/s7", ""),
    "min_rr": (4.0, "spec/04 s7", "03 s8 says 3 advisory"),
    "max_setups_per_day": (1, "spec/04 s7", ""),
    "max_entries_per_setup": (2, "spec/04 s7", ""),
    "daily_loss_cap_r": (1.0, "spec/04 s7", ""),
    "stop_after_daily_win": (True, "spec/04 s7", ""),
    "enable_engulf_model": (False, "spec/04 s2.4", ""),
    "same_bar_priority": ("stop", "engine choice", "conservative; not in spec"),
}
