# 02 - KEY LEVELS (A-shape, V-shape, open-close; lifecycle; overlap; liquidity/targets)

Scope: how a level is DEFINED, ANCHORED, CLASSIFIED, AGED (fresh/used/flipped), COMPARED ACROSS TIMEFRAMES, and how
liquidity targets are chosen. Rejection/breakout/entry logic belongs to other sections; only the interfaces are fixed here.

Source tags: [KL]=asm-key-levels, [SL]=asm-storyline, [BAB]=asm-building-a-bias, [HFS]=asm-how-to-find-good-setup,
[A1]=asm-all-in-1, [TR1]/[TR2]=asm-trade-review-session-part-1/2, [TR]=asm-trade-review, [TD]=asm-top-down,
[D3]..[D6]=asm-day-3..6, [TN]/[TN2]=asm-things-to-note(-2), [WR2]=asm-weekly-recap-2, [PI]=asm-price-intention,
[AMS]=asm-advanced-ms, [MTF]=asm-video1162557611. Confidence H/M/L = source confidence; "(data)" = checked on H1 prices.

Settled user corrections applied: structure/level BREAKS are judged on CLOSES (line-chart logic); wicks are used only for
"tap/sweep" detection; next-day breakout is a probability grade (not in this section); single-candle liquidity is optional.

---------------------------------------------------------------------------------------------------------------------
## 1. Level object

    Level {
      tf        : "M"|"W"|"3D"|"D"|"4H"|"2H"|"1H"|"30m"|"15m"
      kind      : "A" | "V" | "OC_BEAR" | "OC_BULL"
      price     : float          # ONE exact horizontal line (never a zone/box)            [KL r1, H]
      t_form    : timestamp      # close time of the 2nd candle of the pair
      role      : "SELL" | "BUY" # current use; initial role from kind (table 3.1)
      state     : FRESH | USED | FLIPPED_FRESH | FLIPPED_USED          (section 4)
      n_flips, n_taps : int
    }

Rule 1.1  A key level is a single price line, not a POI zone. Kevin explicitly rejects boxes. [KL r1, H]
Rule 1.2  Exactly three kinds exist and exist on every TF: A-shaped, V-shaped, open-close. [KL r2, H]
Rule 1.3  Line extent: a ray from t_form to the right (no expiry stated; he draws 10-40 candles but extends as needed).
          Default: ray lives until n_flips exceeds MAX_FLIPS (UNDETERMINED P7) or the level is older than the data window. [KL, L]

---------------------------------------------------------------------------------------------------------------------
## 2. Detection and exact price anchor (two-candle pairs, on one TF)

Everything is a PAIR of consecutive candles (c1, c2) of one timeframe. [KL r6/r7, H]
body_dir(c) = sign(close-open) (0 = doji, skip).

    detect_levels(candles, tf):
      for i in 1..n-1:
        c1, c2 = candles[i-1], candles[i]
        if c1.dir == 0 or c2.dir == 0: continue
        if c1.dir == +1 and c2.dir == -1: kind = "A"        # bull then bear: peak, letter A on the line chart
        if c1.dir == -1 and c2.dir == +1: kind = "V"        # bear then bull: trough, letter V
        if c1.dir == c2.dir == -1:         kind = "OC_BEAR"  # bear+bear  (2nd opens where 1st closed)
        if c1.dir == c2.dir == +1:         kind = "OC_BULL"  # bull+bull
        price = anchor(c1, c2)
        if kind in (OC_*) and abs(c2.open - c1.close) > TOL_SHARED: skip   # not "same price"  (P1)
        emit Level(tf, kind, price, t_form = c2.close_time)

    anchor(c1, c2) = c1.close            # = shared BODY price (c1.close ~ c2.open); wicks IGNORED
      (if |c1.close - c2.open| <= TOL_SHARED both are the same; otherwise default c1.close, see P2)

Rule 2.1  Anchor = the price where the two bodies meet: close of candle 1 = open of candle 2. NOT the wick tip.
          Evidence: "wick does not matter... the two bodies started from the same place... same price" [KL r6 + old-raw
          quote, H]; frame 1116 shows lines well inside long wicks [KL, H]; weekly/daily lines sit at body tops while wicks
          overshoot by 15-25 pips [D3, M-H]; (data) USDCAD weekly line 1.39171 vs body junction closes 1.39156/1.39154 /
          open 1.39092 - line is on the body junction, wick high was 1.39287 [PI, (data), H].
Rule 2.2  A and V need TWO OPPOSITE-direction candles; open-close needs TWO SAME-direction candles whose junction is the
          same price. A/V are visible as letters on the line chart; open-close is NOT (it is a candle-chart-only object:
          bear+bear continuing, line at the shared price). [KL r6, r7, H]
Rule 2.3  Every qualifying pair is a level (he draws "dozens" of lines); importance is decided later by freshness, TF and
          overlap, not at detection. [KL frames 688-1412, H]. Swing-significance ("last A/V before the tap", used for
          breakouts in 03_*) is a SEPARATE filter over this set: swing A = A whose anchor is a local maximum of CLOSES in a
          window (line-chart pivot), swing V symmetric. [BAB r7, M-H]
Rule 2.4  A/V on the line chart = pivot of closes: A at i if close[i-1] < close[i] > close[i+1] roughly equals "bull then
          bear". Implement by candle colours (taught form) and keep the close-pivot variant for swing logic. [KL r6, M]
Rule 2.5  Same price on many TF is expected: a junction price is ALWAYS a level on the LTF too - an LTF A/V if the two LTF
          candles at the junction have opposite colour, else an LTF open-close. [derived; (data) EURUSD/USDCAD/GBPJPY H4->H1:
          ~44% of H4 same-direction junctions appear as an H1 A/V, ~56% as H1 open-close.] Kevin: "open-close levels on a
          higher TF show up as A or V on a lower TF" [KL r9, H] - true only for ~44% of cases at one step down; so treat his
          sentence as "can show up", never as a requirement (P9).

### 2.6 Role table (initial role while FRESH or respected)  [KL r3,r4,r7, H; r3 flip wording M because ASR]
    kind      initial role   meaning
    A         SELL           price rises into it, rejects, sells
    V         BUY            price falls into it, rejects, buys
    OC_BEAR   SELL           "bearish open-close is supposed to be used for sell"
    OC_BULL   BUY
After a flip (section 4) the role inverts (A -> BUY, V -> SELL, OC_BEAR -> BUY, OC_BULL -> SELL).

Interaction with HTF structure: A level above price = resistance / sell zone, V below = support / buy zone; a level the
price is on the "wrong" side of is not a candidate until flipped (P-none; follows from 4.x).

---------------------------------------------------------------------------------------------------------------------
## 3. Break / disrespect test (close-based, settled)

    broke_through(level, candle):    # evaluated ONLY on candle CLOSE of the level's own TF (or the chosen eval TF)
        if level.role == SELL: return candle.close > level.price + BRK_BUF     # price closed above a sell level
        if level.role == BUY : return candle.close < level.price - BRK_BUF
    tapped(level, candle):           # wick or body reaches the line
        return candle.high >= level.price if level.origin_side == BELOW else candle.low <= level.price

Rule 3.1  Disrespect = a CLOSE through the level (body closes beyond it; "even if it is a small close"). A wick through
          with the close back on the origin side is a SWEEP, not disrespect, and is a valid rejection. [KL r8, SL r8-9, BAB r7,
          price-intention r9 (weekly CLOSE below low needed; wick = sweep), H]
Rule 3.2  "Full-body close" in the sources means the candle CLOSES beyond (body outside), not that the whole range is beyond;
          buffer BRK_BUF default 0 (P3). [BAB r7 "even if it is a small close", M-H]
Rule 3.3  Open-close validation wording "as long as it closed as a body above the open-close level it has been validated"
          [KL r8, M-H] is read as: a body close through a bearish OC => it is disrespected => usable for BUY after retest
          (mirror for bullish OC). Same test as 3.1.

---------------------------------------------------------------------------------------------------------------------
## 4. Lifecycle: fresh / used / flipped

States
    FRESH           created, price has not yet traded into it since t_form.
    USED            tapped (wick or body) since formation, not (yet) closed through.
    FLIPPED_FRESH   closed through (role inverted) and not yet re-touched since the flip bar.
    FLIPPED_USED    flipped and then re-touched.

    on each new candle c of the level's TF (strictly after t_form):
      if state in (FRESH, FLIPPED_FRESH) and tapped(level, c):   state -> USED / FLIPPED_USED ; n_taps++
      if broke_through(level, c):                                  # close-based
            role = invert(role); n_flips++; state = FLIPPED_FRESH  # becomes fresh again [SL r4 "fresh again only after a full-body close"]
      elif tapped(level, c) and close back on origin side:         # respected / rejection
            remain role; (state already USED)
      # a flipped level that is retested and respected keeps the flipped role; if it is broken back, role reverts [KL r4, r5]

Rules
4.1  FRESH = "no wick/body has traded into it since it formed"; a wick that merely trades through makes it NOT fresh;
     it becomes fresh again only after a full-body close through it. [SL r4 ; TR1 def "a candle that taps it makes it
     non-fresh"; KL "fresh level = created but not used; unfresh can become fresh again" (old-raw quote)]  M (SL contradicts itself at
     [356-361]: "a candle that traded through it still makes it fresh"; resolved to the majority reading).
4.2  A level can be disrespected and respected repeatedly; each close-through flips the use; "it can even be disrespected
     more than twice and still be valid". [KL r5, old-raw, H]
4.3  Fresh is a PREFERENCE not a gate: "preferable... no law or rule against" starting from a non-fresh level. [SL r3, M-H]
     But: he waits at FRESH levels ("we are expecting from a 4H fresh key level"), and "a fresh sell level that price is
     reacting from -> do not buy into it". [TR2 r5, TR1 r10, H] -> implement as `fresh_bonus` (grade), plus hard rule:
     never take a counter-direction trade into a still-fresh opposing level of equal/higher TF (P10).
4.4  Fresh carries more weight; "unfresh can become fresh again" (after flip). [KL, SL, H]
4.5  A level already used before the breakout is skipped when choosing an entry-model level ("price has already used this
     one before the breakouts"). Applies to continuation-model levels, same lifecycle. [D4 r6, H]
4.6  Tap-and-reject test is evaluated on the build TF CLOSE ("tap and close, not just tap"); a Monday tap that closes
     rejected only counts once the weekly bar closes. (Interface to 03_*.) [SL r8-9, H]
4.7  Daily AND weekly fresh? "daily not fresh but 4H fresh -> bias can come from the 4H level" (grade down). [TR2 r11, M]

Evaluation timeframe (UNDETERMINED P5): freshness / flip are evaluated on the level's OWN TF closes by default (a daily level
flips on a daily close). Evidence for own-TF: weekly bias flips only on weekly close below the body [A1 r10, PI r9, M-H];
"H4 close through the daily level" is used as a breakout of the level in TD (H4 full-body close below a daily key level) [TD r4, M]
-> so for taps use LTF wicks, for flips use own-TF OR a stated LTF (default own TF; variant: own TF or 4H close).

---------------------------------------------------------------------------------------------------------------------
## 5. "Most recent" / eligible level selection

Rule 5.1  Reaction level credit: when price rejects out of a wicked zone, credit the FRESH level inside the wick that price
          traded into LAST (deepest), not older/farther ones; if none fresh, the only/last level touched. [SL r10, M]
Rule 5.2  On each TF, work with "the latest fresh level price is reacting from"; build bias from the HIGHEST TF that has a
          fresh level reacting. [TR1 r2, r5; A1 r14 "storylines start from the fresh key level... most recent level created or
          most recent breakers"; D5 r9, H/M]
Rule 5.3  "Use the closest/most recent level price reacted from; not an older one price failed to reach." [D5 r9, M]
Rule 5.4  Newest zone wins when several same-type zones are unvisited: "price always deals with the most recent" (1H and above).
          [TN r12, M-H]
Rule 5.5  Aggressive limit entry is allowed only at the LAST level of a series of levels (price beyond it means no more
          buyers/sellers). [PI r8, M-H] -> level.is_last = no further same-side level between it and the invalidation.
Rule 5.6  Breakout level for a lower TF = last V (buy->A) swing created BEFORE the tap candle; the tap candle itself is
          removed first (if it formed the V -> "same candle" case, not valid). [TR1 r6, HFS r10-11, BAB r7, H/M] (spec in 03)

    def reaction_level(tap_candle, tf, side):   # side=SELL means price came up from below
        cand = [lv for lv in levels(tf) if lv.role == side
                    and lv.t_form < tap_candle.t
                    and was_fresh_before(lv, tap_candle)           # FRESH or FLIPPED_FRESH at tap time
                    and tap_candle.low <= lv.price <= tap_candle.high]   # inside the tap wick-range
        if not cand: cand = [lv for lv in levels(tf) if lv.role == side and lv in range(tap_candle)]  # fallback (used levels)
        return deepest_reached(cand, side)   # highest price for SELL, lowest for BUY; tie -> newest t_form

UNDETERMINED: P4 (how far back levels are eligible), P6 (tie-break between equally deep levels; newest vs highest TF).

---------------------------------------------------------------------------------------------------------------------
## 6. Multi-timeframe overlap

Definition  Two levels on different TFs overlap if they sit at "exactly the same key level without shifting anything".
            "Two different timeframes using the same key level." [WR2 r10, A1 r13, D5 r6, H]
    overlap(a, b) = a.tf != b.tf and |a.price - b.price| <= TOL_OVERLAP     # P1
    overlap_group(price) = {levels on all TFs within TOL_OVERLAP}; depth = number of distinct TFs.

Facts / rules
6.1  Typical stacks: W/D ("daily rejects daily" instead of weekly->daily), 3D/1D, D/4H, 4H/2H/1H/30m/15m. "I like my entries to
     overlap different time frames" (1H, 2H, 3H, 4H same price). [A1 r13, D3 r11, D5 r6, WR2 r10-11, H]
6.2  Overlap changes the sequence: weekly-and-daily on the same level => "daily rejects daily", no separate lower-TF
     breakout is needed for the HTF reversal story ("you don't even need to look for breakouts") [BAB r18, M; A1 r13 H on
     sequence]; in code treat as: HTF tap counts for both TFs, and next TF down to look for breakout = one below the LOWER overlapping TF.
6.3  Overlap + inducement = A+ entry; inducement is a quality grade not a gate [WR2 r10-12, H].
6.4  TP consequence with overlap: take profit at the overlapping key level, NOT at the original swing/older target. [A1 r13, H]
     With unconfirmed HTF (e.g. 1H breakout inside unconfirmed 4H/D): TP at the 4H breakout level. [HFS r12, M]
6.5  Lower-TF mirror of an HTF level: HTF open-close appears on LTF as A/V (if LTF junction candles have opposite colour) or
     as LTF open-close. Algorithm:

        def mirror_levels(htf_level, ltf_candles):
            for pair (x1,x2) in LTF pairs with x2 inside [htf.t_form - 1 HTF bar, htf.t_form + 1 HTF bar]
                    or any later LTF pair (search window P8):
                if |anchor(x1,x2) - htf_level.price| <= TOL_OVERLAP: yield LTF level (kind per colours)
     [KL r9, H concept; window not given]
6.6  Entry on LTF uses the same price: 15m/30m/1H level that taps fresh must coincide with the HTF reaction level ("same
     level appears on 30m (break), 1H (key level) and 15m"). [TR2 r3, M]

---------------------------------------------------------------------------------------------------------------------
## 7. Liquidity (IRL/ERL) and targets

Evidence for IRL/ERL as NAMED terms is thin: only a whiteboard header "liquidity types: ERL and IRL" [SL frame 104], an
unreadable ASR line [KL 00:36 "standard range liquidity... internal"], and "internal range liquidity" in [BAB 1797-1811],
[D6 1541]. Definitions below are operational and rest on [AMS r3-12], [TN r3], [TR r9], [TD r11], [HFS r7], [D5 r4], [D6 r5].

    ERL (external range liquidity)  = unswept swing high/low that bounds the current dealing range
                                      (structural/protected extreme, prior M/W/D H/L, equal highs/lows on the line chart).
    IRL (internal range liquidity)  = unswept pullback points INSIDE the leg/range (C-points, inducement, minor swing
                                      points, fresh key levels inside the range).
    Rule 7.1  Taking IRL => expansion continues; taking ERL => retracement/reversal tends to follow. [AMS r3, "always a
              retracement" vs "expansion", M]
    Rule 7.2  A liquidity point tapped by a key level/price already no longer counts as target: "price already tap, so we
              cannot consider this as the liquidity, so we use this guy". [TR r9, M]
    Rule 7.3  Target = the closest level to the (untapped) liquidity, i.e. the next key level on the target side; "the best
              setups have a very visible, un-swept target". [TR r9, TD r11, HFS r7, M-H]
    Rule 7.4  Draw on liquidity after a CLOSE beyond a wick/high in a trending market: that high/wick becomes the next target.
              [TN r3, H on rule]
    Rule 7.5  Target laddering: first target = nearest opposing swing/level (HTF); advance to the next ONLY if a CLOSE
              beyond the first is printed; otherwise take the first ("I'm not a swinger"). [D5 r4, M]
    Rule 7.6  After a weekly/daily BREAKOUT the next reaction point is a weekly level; first target = prior low then any weekly
              key level. [WR r13/rule7, M]
    Rule 7.7  Single-candle liquidity (previous M/W/D high/low, or a lone candle's internal range) is OPTIONAL: "internal
              single-candle liquidity taken -> price then targets the external". Do NOT use it as the default replacement for
              target logic; add as a flagged candidate only. [D6 r5; user correction, M/settled]
    Rule 7.8  Do not buy into a fresh HTF sell level (or sell into a fresh HTF buy level); first expect it to be swept/tapped.
              [TR1 r10, H]

    def next_target(entry, side):
        cands  = [lv for lv in levels(HTF_set) if lv is beyond entry in `side` direction and lv.state in (FRESH, FLIPPED_FRESH)]   # untapped
        cands += swing_extremes(side, unswept=True)          # ERL / IRL (line-chart swings)
        cands  = [x for x in cands if not already_tapped(x)]
        t1 = nearest(cands, entry)
        # optional: if overlap group exists between entry and t1, t1 = overlap level   (6.4)
        # ladder: if HTF close beyond t1 prints, t2 = next(cands after t1)           (7.5)
        return t1

---------------------------------------------------------------------------------------------------------------------
## 8. UNDETERMINED parameters (defaults + calibration)

| id  | parameter | default | calibration |
|-----|-----------|---------|-------------|
| P1  | TOL_OVERLAP (same price across TFs/brokers) | 0.010% of price (~1.0 pip majors, ~1.5 pip JPY at 150) | (data) H4 junction gaps: median 0.1 pip, p95 0.7 (EURUSD) / 1.5 (GBPJPY), p99 >10 only at weekend gaps; weekly line 1.39171 vs junction 1.39156 = 1.5 pip. Sweep tolerance 0.5-3 pips; pick smallest where Kevin's frame prices (D5 1.8499, WR2 0.9160/0.9150, D3 0.5769) re-match. Broker dependence noted [KL r10]. |
| P2  | anchor when c1.close != c2.open (gaps, A/V) | c1.close for both A and V | Compare against frames; gaps matter only at weekend opens. |
| P3  | BRK_BUF (close-through buffer) | 0 | only raise if backtest shows noise flips < 0.5 pip. |
| P4  | max age / lookback of eligible levels | 200 bars of own TF; none for M/W | check vs examples (his levels from Sep/Feb months back still used, [SL E2], [D5]) |
| P5  | TF for freshness/flip evaluation | own TF closes | variant: own TF OR 4H close for D+ levels (TD r4). |
| P6  | tie-break among equally eligible levels | deepest reached, then newest | measure which hit-rate best explains frames. |
| P7  | MAX_FLIPS before level retired | 3 ("more than twice" still valid) | no hard retirement in sources; use as grade decay. |
| P8  | LTF mirror search window | +-1 HTF bar around formation, then any later pair at same price | n/a (descriptive). |
| P9  | require LTF A/V vs accept LTF open-close | accept both | (data) 44/56 split. |
| P10 | fresh_bonus weight, counter-fresh block | grade +1; hard-block only vs same-or-higher TF fresh opposing level | A/B on frames. |
| P11 | min body size for pair candles | > 0 (doji skipped) | unspecified; test 5% of ATR. |
| P12 | swing window for "swing A/V" (line-chart pivot) | 2 closes each side | belongs to 03 (market structure). |

---------------------------------------------------------------------------------------------------------------------
## 9. Open questions / ambiguities (ranked)

1. Fresh definition conflict: "wick tap makes it not fresh" [SL r4/TR1] vs "a candle that traded through still fresh" [SL 356-361]; and whether the tap candle itself that CREATED the rejection counts as consuming freshness (it must be allowed to be the credit candle). Default: freshness is judged BEFORE the tap candle.
2. Flip wording in [KL r3] is ASR-garbled ("not a fresh A... is used for a buy"); role table 2.6/section 4 relies on the whole-lesson reading + diagrams (frames 904-1036) and old-raw. Also whether a flipped level reverts after ONE respected touch (rule 4 "buy again") or needs a fresh close.
3. Anchor for A/V when candles do not share a price, and for A/V at "wick-only" peaks (frame 644 ambiguous; [D6] frames show ray from top of two candles' bodies/wicks near 1.1610-1.1613). Body anchor adopted; if too many example levels miss by wick distance, add a wick-variant.
4. Open-close direction semantics vs observed use: bullish OC (weekly USDCAD 1.39171 formed by two up weeks, (data)) is used by Kevin as resistance/target, contradicting "bullish OC -> buy". Likely a "kind -> role" is overridden by which side price is on (a level above price acts as sell/target). Need role = f(kind, side of price, state), not kind alone.
5. IRL/ERL: no clean statement in the transcripts; spec is operational. Which swings are "external" is inconsistent in ASR [AMS]. Equal highs/lows not mentioned at all.
6. Overlap measure: sources never give a pip tolerance ("exactly the same... without shifting anything") but broker feed differences are acknowledged [KL r10]; P1 is a guess.
7. Own-TF vs LTF closes for flips (P5); also "full body" meaning (close beyond vs entire candle beyond).
8. Which level wins when multiple fresh levels sit in one wick zone (5.1 says last traded into; D5 drags among 1.8489/1.8513 to answer "most recent").
9. Aggressive-entry-at-last-level (5.5) vs the standard breakout+third-candle entry; "last" definition unclear.
10. Level lifetime; M/W levels from years back are used, intraday levels' expiry never stated.
