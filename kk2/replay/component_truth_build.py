"""Builds kk2/replay/component_truth.json: what Kevin DREW / SAID, one component at a time, independent of any trade replay.

Each item = 'Kevin drew/said X on pair P, TF T, as of D'.  Prices come from the study notes (kk2/study) and from frames I viewed
(price-axis read-out); every item is then checked against the H1 candle data (`verify`): does a candle structure of the claimed
kind exist at that price/time?  Run:  python3 -m kk2.replay.component_truth_build   (writes component_truth.json)

Fields: id, pair, tf, comp (swing|bos|level|fresh|tap|bref|bias), claim, as_of (UTC; engine may only see bars ended <= as_of),
side (H|L), dir (+1/-1), price, tol_pips (his drawing error; 1 pip = 0.01 JPY / 0.0001 other), anchor (close|wick: where the line sits),
t_lo/t_hi (bar START window for swing/tap; bar END window for level creation / break), lk (A|V|OC_BULL|OC_BEAR),
state (fresh|used|flipped), src, conf (H/M/L), verify.
"""
import json, os, sys
import numpy as np
import pandas as pd
from kk2.engine.bars import load_h1, build_mtf

PRICES = os.environ.get("KK2_PRICES", "/tmp/claude-0/s/439278906345/scratchpad/prices")
OUT = os.path.join(os.path.dirname(__file__), "component_truth.json")
_cache = {}


def pip(pair):
    return 0.01 if pair.endswith("JPY") else 0.0001


def bars(pair):
    if pair not in _cache:
        _cache[pair] = build_mtf(load_h1(f"{PRICES}/{pair}_H1.csv.gz").reset_index(drop=True), ["1H", "4H", "D", "W", "M"])
    return _cache[pair]


I = []


def add(id, pair, tf, comp, claim, as_of, src, conf, **kw):
    d = dict(id=id, pair=pair, tf=tf, comp=comp, claim=claim, as_of=as_of, src=src, conf=conf)
    d.update(kw)
    I.append(d)


Z = lambda s: s if s.endswith("Z") else s + "Z"

# ------------------------------------------------------------------------------------------------ EURGBP  (asm-all-in-1, live 20 Jan 2026)
A1 = "2026-01-20T04:00:00Z"
S1 = dict(video="asm-all-in-1", frame="f_01092")
add("CT001", "EURGBP", "W", "swing", "Weekly HH line at the wick top of the Nov-2025 week (0.886)", A1, dict(S1, quote="HH label line"), "H",
    side="H", price=0.8863, tol_pips=6, anchor="wick", t_lo="2025-11-09T22:00:00Z", t_hi="2025-11-09T22:00:00Z")
add("CT002", "EURGBP", "W", "swing", "Weekly HL line at the wick low of the Aug-2025 week (~0.8595)", A1, dict(S1, quote="HL label line"), "M",
    side="L", price=0.8595, tol_pips=6, anchor="wick", t_lo="2025-08-10T21:00:00Z", t_hi="2025-08-10T21:00:00Z")
add("CT003", "EURGBP", "W", "bos", "Weekly BOS line 0.8755 (wick high of week 28 Jul), broken upward by the weekly closes of late Oct 2025", A1,
    dict(S1, quote="BOS line anchored Mon 28 Jul / Mon 3 Nov 2025, price label 0.87552"), "M",
    dir=1, price=0.8755, tol_pips=16, anchor="wick", t_lo="2025-10-31T00:00:00Z", t_hi="2025-11-08T00:00:00Z", kind="BOS",
    note="tol 16 pips: his line is the wick high 0.87524; the close-vertex swing would be 0.87366 (same break week)")
add("CT004", "EURGBP", "W", "bias", "Weekly bullish ('weekly rejects weekly', buy bias)", A1, dict(S1, quote="weekly bullish; V-shape KL tapped and rejected"), "H", dir=1)
add("CT005", "EURGBP", "D", "level", "Daily bullish open-close KL created Wed 7 Jan 2026 at ~0.8655 (two bull candles, 2.9 pips apart)", A1,
    dict(S1, quote="daily KL created Wednesday 7th January ... open close key level [1753-1763]"), "M",
    lk="OC_BULL", price=0.8655, tol_pips=4, t_lo="2026-01-07T18:00:00Z", t_hi="2026-01-08T02:00:00Z",
    note="c1.close/c2.open differ by 2.9 pips = 0.033% (engine tol 0.010%)")
add("CT006", "EURGBP", "D", "tap", "Price taps the 7-Jan daily KL on 13 Jan and rejects (close above)", A1,
    dict(S1, quote="on the 13th price taps into it [1753-1763]"), "M", side="BUY", price=0.8655, tol_pips=4,
    t_lo="2026-01-12T22:00:00Z", t_hi="2026-01-12T22:00:00Z")
add("CT007", "EURGBP", "D", "level", "Second fresh daily KL line 0.8662 from the 14 Jan candle (V shape, 0.86595/0.86573 junction)", A1,
    dict(S1, frame="f_01728", quote="Wed Jan 14 2026 anchor, price 0.86620"), "M",
    lk="V", price=0.8662, tol_pips=4, t_lo="2026-01-14T22:00:00Z", t_hi="2026-01-16T00:00:00Z")
add("CT008", "EURGBP", "D", "tap", "Second KL tapped 16 Jan (wick low 0.86606 is 1 pip ABOVE the V junction 0.86595: he counts it a tap), closes above", A1,
    dict(S1, quote="touched 16 Jan [1902-1909]"), "M", side="BUY", price=0.8662, tol_pips=3,
    t_lo="2026-01-15T22:00:00Z", t_hi="2026-01-15T22:00:00Z")
add("CT009", "EURGBP", "W", "level", "Weekly V-shape KL ~0.8650 (Sep 2025 V) that price taps in Jan 2026", A1,
    dict(S1, quote="weekly V-shape KL tapped & rejected (low ~0.8645)"), "M",
    lk="V", price=0.8650, tol_pips=5, t_lo="2025-09-18T00:00:00Z", t_hi="2025-09-21T00:00:00Z")
add("CT010", "EURGBP", "W", "tap", "Weekly tap of the V KL (low 0.86444) and close above (0.86784): 'weekly rejects weekly'", A1,
    dict(S1, quote="weekly rejects weekly"), "M", side="BUY", price=0.8650, tol_pips=5, t_lo="2026-01-04T22:00:00Z", t_hi="2026-01-04T22:00:00Z")
add("CT011", "EURGBP", "4H", "bref", "4H breakout reference (EXB) at 0.8675 = last 4H high before the 16 Jan tap; broken by the 4H bar of 18 Jan", A1,
    dict(S1, frame="f_02084", quote="EXB label ~0.8675; 4H breakout on the 18th [1902-1916]"), "H",
    dir=1, price=0.8675, tol_pips=2, k_tap="CT008", t_lo="2026-01-18T22:00:00Z", t_hi="2026-01-19T06:00:00Z")
add("CT012", "EURGBP", "4H", "bias", "4H bullish after the 18 Jan breakout (storyline confirmed, enters on return)", "2026-01-19T06:00:00Z",
    dict(S1, quote="4H breakout 18 Jan -> entry on return"), "M", dir=1)
add("CT013", "EURGBP", "W", "fresh", "Weekly V KL 0.8650 is USED (tapped) once the 5 Jan week has closed", "2026-01-10T00:00:00Z",
    dict(S1, quote="tap + rejection"), "M", lk="V", price=0.8650, tol_pips=5, state="used", t_lo="2025-09-18T00:00:00Z", t_hi="2025-09-21T00:00:00Z")

# ------------------------------------------------------------------------------------------------ EURAUD / GBPAUD  (asm-weekly-recap, Fri 20 Feb 2026)
A2 = "2026-02-20T22:00:00Z"
S2 = dict(video="asm-weekly-recap")
add("CT014", "EURAUD", "W", "bias", "Weekly bearish (last weekly BOS down)", A2, dict(S2, quote="weekly BOS, bearish only"), "H", dir=-1)
add("CT015", "EURAUD", "D", "bias", "Daily bearish, aligned with weekly", A2, dict(S2, quote="daily BOS down aligned with weekly"), "H", dir=-1)
for k, (px, bar, cl) in enumerate([(1.7138, "2026-01-22T22:00:00Z", 1.7144), (1.6972, "2026-01-27T22:00:00Z", 1.69756),
                                   (1.6823, "2026-02-02T22:00:00Z", 1.68281), (1.6794, "2026-02-08T22:00:00Z", 1.67947)]):
    add(f"CT{16 + k:03d}", "EURAUD", "D", "swing", f"Daily line-chart swing low drawn at the vertex {px} (close {cl})", A2,
        dict(S2, frame="f_00484/f_01100", quote="horizontal line at each successive swing low of the downtrend [434-484]"), "M" if k < 3 else "H",
        side="L", price=px, tol_pips=8, anchor="close", t_lo=bar, t_hi=bar)
add("CT020", "EURAUD", "D", "bos", "Daily BOS down: swing low 1.7144 broken by the close of 27 Jan", A2, dict(S2, quote="series of this very structure on daily"), "M",
    dir=-1, price=1.7140, tol_pips=8, anchor="close", t_lo="2026-01-27T00:00:00Z", t_hi="2026-01-28T22:00:00Z", kind="BOS", note="break time derived from close-through, price from frame")
add("CT021", "EURAUD", "D", "bos", "Daily BOS down: swing low 1.6828 broken by the close of 6 Feb (1.67947)", A2, dict(S2, quote="series of this very structure on daily"), "M",
    dir=-1, price=1.6823, tol_pips=8, anchor="close", t_lo="2026-02-08T00:00:00Z", t_hi="2026-02-09T22:00:00Z", kind="BOS")
add("CT022", "EURAUD", "D", "bos", "Most recent daily swing low 1.6794 broken about 9-10 Feb", A2, dict(S2, frame="f_01100", quote="swing low broken around 9-10 Feb"), "H",
    dir=-1, price=1.6794, tol_pips=8, anchor="close", t_lo="2026-02-10T00:00:00Z", t_hi="2026-02-11T22:00:00Z", kind="BOS")
add("CT023", "EURAUD", "W", "swing", "Weekly 'last V-shaped key level' line 1.71717 at the Mar-2025 base (body/wick ambiguity)", A2,
    dict(S2, frame="f_00372", quote="last V-shaped key level [358-364]"), "L", side="L", price=1.7172, tol_pips=25, anchor="close",
    t_lo="2025-03-09T00:00:00Z", t_hi="2025-03-31T00:00:00Z")
add("CT024", "GBPAUD", "W", "bias", "Weekly bearish (same bearish alignment as EURAUD)", A2, dict(S2, quote="same bearish alignment"), "H", dir=-1)
add("CT025", "GBPAUD", "D", "bias", "Daily bearish", A2, dict(S2, quote="daily line chart confirms bearish"), "H", dir=-1)
add("CT026", "GBPAUD", "4H", "level", "4H V KL 1.9145 (line 1.91456) used for the 20 Feb 2H sell", "2026-02-20T09:00:00Z",
    dict(S2, frame="f_01056", quote="4H level 1.9145-1.9146"), "M", lk="V", price=1.91456, tol_pips=3, t_lo="2026-02-18T00:00:00Z", t_hi="2026-02-18T06:00:00Z")

# ------------------------------------------------------------------------------------------------ EURCHF / CHFJPY / NZDUSD / GBPAUD bias (recap-2, video1162557611)
A3 = "2026-02-27T22:00:00Z"
S3 = dict(video="asm-weekly-recap-2")
add("CT027", "EURCHF", "M", "swing", "Monthly line-chart vertex 0.92893 (Oct 2025 close 0.92786) = last monthly swing low", A3, dict(S3, frame="f_00184", quote="line at ~0.9289 on the Oct 2025 vertex"), "M",
    side="L", price=0.9289, tol_pips=12, anchor="close", t_lo="2025-09-30T00:00:00Z", t_hi="2025-10-02T00:00:00Z")
add("CT028", "EURCHF", "M", "bos", "Monthly BOS down: the 0.9289 vertex is broken by the Jan-2026 monthly close", A3, dict(S3, quote="broken by Nov-Feb monthly candles"), "M",
    dir=-1, price=0.9289, tol_pips=12, anchor="close", t_lo="2026-01-25T00:00:00Z", t_hi="2026-02-10T00:00:00Z", kind="BOS")
add("CT029", "EURCHF", "M", "bias", "Monthly bearish ('monthly last break down')", A3, dict(S3, quote="E1 bearish bias"), "H", dir=-1)
add("CT030", "EURCHF", "W", "bias", "Weekly bearish ('weekly last break down')", A3, dict(S3, quote="E2 bearish"), "H", dir=-1)
add("CT031", "CHFJPY", "M", "bias", "Monthly very bullish, no sells", A3, dict(S3, quote="G1 bullish"), "H", dir=1)
add("CT032", "CHFJPY", "W", "bias", "Weekly bullish", A3, dict(S3, quote="G2 bullish"), "H", dir=1)
# NZDUSD/GBPAUD 'M/W/D bias' items of asm-video1162557611 were DROPPED: the recording date is inferred only from a toolbar price and the
# GBPAUD data on that date (28 Jan 2026) is in a clear downtrend, so pair+date are not identifiable.

# ------------------------------------------------------------------------------------------------ USDCAD  (asm-day-4 / price-intention / how-to-find)
A4 = "2026-03-26T22:00:00Z"
S4 = dict(video="asm-day-4")
add("CT037", "USDCAD", "W", "level", "Weekly key level 1.39171 (A: bull week 12 Jan close 1.39154, then bear week) = weekly target", A4, dict(S4, frame="f_00500", quote="W target 1.39172"), "M",
    lk="A", price=1.3917, tol_pips=4, t_lo="2026-01-22T00:00:00Z", t_hi="2026-01-25T00:00:00Z")
add("CT038", "USDCAD", "W", "fresh", "Weekly 1.3917 level is still FRESH (never traded since creation) on 26 Mar, so it is the target", A4, dict(S4, quote="weekly target 1.39172"), "M",
    lk="A", price=1.3917, tol_pips=4, state="fresh", t_lo="2026-01-22T00:00:00Z", t_hi="2026-01-25T00:00:00Z")
add("CT039", "USDCAD", "D", "level", "Daily V KL ~1.3685 (D lines 1.3675/1.3693) created 17 Mar", A4, dict(S4, quote="D lines 1.3675/1.3693"), "M",
    lk="V", price=1.3685, tol_pips=8, t_lo="2026-03-17T12:00:00Z", t_hi="2026-03-18T06:00:00Z")
add("CT040", "USDCAD", "D", "tap", "'D reject D 23 Mar 2026': daily wick through 1.3685 (low 1.36702) and close back above", A4, dict(S4, quote="D reject D 23 Mar 2026"), "H",
    side="BUY", price=1.3685, tol_pips=8, t_lo="2026-03-22T21:00:00Z", t_hi="2026-03-22T21:00:00Z")
add("CT041", "USDCAD", "4H", "level", "4H bullish open-close level 1.3725 (3 bull 4H candles, o/c 1.3724-1.3726) = the 4H CM entry zone", A4, dict(S4, frame="f_00668/f_00828", quote="4H lines 1.3725-1.3730 CM zone"), "M",
    lk="OC_BULL", price=1.37250, tol_pips=3, t_lo="2026-03-23T12:00:00Z", t_hi="2026-03-24T02:00:00Z")
add("CT042", "USDCAD", "4H", "bref", "4H breakout on 24 Mar (after the 23 Mar daily rejection); reference = last 4H high before the tap", A4, dict(S4, quote="4H breakout 24 Mar"), "M",
    dir=1, price=None, tol_pips=None, k_tap="CT040", t_lo="2026-03-23T22:00:00Z", t_hi="2026-03-24T22:00:00Z", note="date-only item: the price of his breakout line is not on screen")
add("CT043", "USDCAD", "D", "bias", "Daily bullish after the 23 Mar rejection + breakout", A4, dict(S4, quote="D reject D, breakout"), "M", dir=1)
add("CT044", "USDCAD", "W", "bias", "Weekly bullish ('weekly breakout and retest, weekly rejection -> weekly bullish')", A4, dict(S4, quote="Procedure step 1"), "M", dir=1)
add("CT045", "USDCAD", "4H", "bias", "4H bullish (long entries on 4H CM levels 24-26 Mar)", A4, dict(S4, quote="two 4H long entries"), "H", dir=1)
add("CT046", "USDCAD", "W", "fresh", "Weekly 1.3917 level is USED after the weekly target hit (Mar 30-Apr 2 highs 1.3967/1.3949)", "2026-04-04T00:00:00Z", dict(S4, quote="target hit ~2 Apr"), "M",
    lk="A", price=1.3917, tol_pips=4, state="used", t_lo="2026-01-22T00:00:00Z", t_hi="2026-01-25T00:00:00Z")
A5 = "2026-04-30T21:00:00Z"
S5 = dict(video="asm-price-intention")
add("CT047", "USDCAD", "M", "swing", "Monthly low 1.34846 (Jan 2026) drawn as the monthly swing low (wick)", A5, dict(S5, frame="f_01484", quote="monthly low 1.34846"), "H",
    side="L", price=1.3484, tol_pips=5, anchor="wick", t_lo="2025-12-28T00:00:00Z", t_hi="2026-01-05T00:00:00Z")
add("CT048", "USDCAD", "M", "bias", "Monthly still bullish (bias dies only on a weekly close below the low), not acted on", A5, dict(S5, quote="monthly bullish bias not dead on a sweep"), "M", dir=1)
add("CT049", "USDCAD", "D", "bias", "Daily bearish after the weekly rejection (daily break down -> sell side)", "2026-04-29T21:00:00Z", dict(S5, quote="DAILY BREAK down -> sell"), "H", dir=-1)
add("CT050", "USDCAD", "D", "level", "Daily bearish open-close KL 1.3702 (line 1.37016 from 23 Apr)", A5, dict(S5, frame="f_00764", quote="line 1.37016 horizontal from 23 Apr"), "M",
    lk="OC_BEAR", price=1.3702, tol_pips=3, t_lo="2026-04-17T12:00:00Z", t_hi="2026-04-18T06:00:00Z")
S6 = dict(video="asm-how-to-find-good-setup")
add("CT051", "USDCAD", "4H", "level", "4H V-shape low 1.36653 created Mon 11 May (17:00Z bar)", "2026-05-13T12:00:00Z", dict(S6, frame="f_01788", quote="line 1.36653 from Mon 11 May 18:00"), "H",
    lk="V", price=1.36653, tol_pips=3, t_lo="2026-05-11T18:00:00Z", t_hi="2026-05-11T23:00:00Z")

# ------------------------------------------------------------------------------------------------ CADCHF  (asm-day-3, 25 Mar 2026)
A6 = "2026-03-25T20:00:00Z"
S7 = dict(video="asm-day-3")
add("CT052", "CADCHF", "W", "level", "Weekly A-shape KL 0.57695 (body top: week 11 Jan close 0.57679, then bear week)", A6, dict(S7, quote="horizontal at 0.57695 (body top)"), "M",
    lk="A", price=0.57695, tol_pips=4, t_lo="2026-01-22T00:00:00Z", t_hi="2026-01-25T00:00:00Z")
add("CT053", "CADCHF", "W", "tap", "Weekly wick through 0.5769 (high 0.5794) closing back below = swept week, weekly rejection", A6, dict(S7, quote="long upper wick to ~0.5795 on the swept week"), "H",
    side="SELL", price=0.57695, tol_pips=4, t_lo="2026-03-15T21:00:00Z", t_hi="2026-03-15T21:00:00Z")
add("CT054", "CADCHF", "D", "tap", "'Daily reject daily': daily wick above ~0.5770 and close back below", A6, dict(S7, quote="daily reject daily"), "M",
    side="SELL", price=0.5770, tol_pips=8, t_lo="2026-03-18T21:00:00Z", t_hi="2026-03-18T21:00:00Z")
add("CT055", "CADCHF", "4H", "swing", "4H low 0.57198 = target (wick; closes 0.5726-0.5728)", A6, dict(S7, quote="TP 0.57198, 4H low"), "M",
    side="L", price=0.57198, tol_pips=3, anchor="wick", t_lo="2026-03-23T17:00:00Z", t_hi="2026-03-24T05:00:00Z")
add("CT056", "CADCHF", "W", "bias", "Weekly bearish storyline", A6, dict(S7, quote="bearish storyline"), "H", dir=-1)
add("CT057", "CADCHF", "D", "bias", "Daily bearish ('reject daily')", A6, dict(S7, quote="daily reject daily, sell"), "H", dir=-1)
add("CT058", "CADCHF", "4H", "bias", "4H bearish after the 4H breakout (sell at 0.57507)", "2026-03-24T13:00:00Z", dict(S7, quote="4H break-out -> QMR1 sell"), "H", dir=-1)
add("CT059", "CADCHF", "W", "fresh", "Weekly A KL 0.57695 is USED after the 16 Mar swept week", A6, dict(S7, quote="swept week"), "M",
    lk="A", price=0.57695, tol_pips=4, state="used", t_lo="2026-01-22T00:00:00Z", t_hi="2026-01-25T00:00:00Z")

# ------------------------------------------------------------------------------------------------ GBPUSD / CADCHF Jan 2025 (asm-key-levels, frame stamp 20/2/2025)
A7 = "2025-02-20T12:00:00Z"
S8 = dict(video="asm-key-levels")
add("CT060", "GBPUSD", "4H", "level", "4H V at 1.2372 (body junction, wicks ignored) created 2 Jan 2025 22:00Z; later the line of the short box (flipped to sell)", A7, dict(S8, frame="f_01184/f_01300", quote="short entry 1.23723"), "M",
    lk="V", price=1.2372, tol_pips=3, t_lo="2025-01-02T18:00:00Z", t_hi="2025-01-02T23:00:00Z")
add("CT061", "GBPUSD", "D", "swing", "Low 1.2156 (wick) = box target; D low of 14 Jan 2025", A7, dict(S8, frame="f_01184", quote="target 1.21556"), "M",
    side="L", price=1.21556, tol_pips=4, anchor="wick", t_lo="2025-01-13T00:00:00Z", t_hi="2025-01-15T00:00:00Z")
add("CT062", "CADCHF", "4H", "level", "Bearish open-close line ~0.6299 (frame 1740: 2 Jan 2025)", A7, dict(S8, frame="f_01740", quote="line at close of the dark candle = open of the next"), "M",
    lk="OC_BEAR", price=0.6299, tol_pips=3, t_lo="2025-01-02T06:00:00Z", t_hi="2025-01-02T14:00:00Z")

# ------------------------------------------------------------------------------------------------ GBPJPY (asm-storyline)
S9 = dict(video="asm-storyline")
add("CT063", "GBPJPY", "W", "level", "Weekly V level ~185.0 from Sep 2024 (red line, replay Apr 2025): week close 184.84 / next open 184.66", "2025-04-14T16:00:00Z", dict(S9, frame="f_01904", quote="weekly level ~185.0 starting at the Sep 2024 weekly body"), "M",
    lk="V", price=185.0, tol_pips=25, t_lo="2024-09-18T00:00:00Z", t_hi="2024-09-21T23:00:00Z")
add("CT064", "GBPJPY", "W", "tap", "Week of 7 Apr 2025 wicks to 184.375 and closes 187.68 = weekly rejection of the 185 level", "2025-04-14T16:00:00Z", dict(S9, quote="weekly rejection; then D: no breakout yet"), "H",
    side="BUY", price=185.0, tol_pips=25, t_lo="2025-04-06T21:00:00Z", t_hi="2025-04-06T21:00:00Z")
add("CT065", "GBPJPY", "W", "level", "Fresh weekly level 197.175 (red line, 21 Jul 2025): V from week close 197.156", "2025-07-21T12:00:00Z", dict(S9, quote="fresh weekly level at 197.175"), "M",
    lk="V", price=197.175, tol_pips=8, t_lo="2025-07-10T00:00:00Z", t_hi="2025-07-12T23:00:00Z")
add("CT066", "GBPJPY", "W", "fresh", "197.175 is FRESH on 21 Jul 2025 (not tapped by the Jul 13/20 weeks)", "2025-07-21T12:00:00Z", dict(S9, quote="fresh weekly level"), "M",
    lk="V", price=197.175, tol_pips=8, state="fresh", t_lo="2025-07-10T00:00:00Z", t_hi="2025-07-12T23:00:00Z")
add("CT067", "GBPJPY", "W", "fresh", "197.175 is no longer fresh after the 28 Jul week closed below it (disrespected, flips)", "2025-08-02T00:00:00Z", dict(S9, quote="took stop out / tapped the key level [1124-1140]"), "M",
    lk="V", price=197.175, tol_pips=8, state="flipped", t_lo="2025-07-10T00:00:00Z", t_hi="2025-07-12T23:00:00Z")

# ------------------------------------------------------------------------------------------------ USDJPY / CADJPY Oct 2025 (asm-building-a-bias)
S10 = dict(video="asm-building-a-bias")
add("CT068", "USDJPY", "D", "level", "Daily key level ~149.8 (grey line 149.6-149.85): A from the Sep 25/26 candles at 149.79", "2025-10-20T00:00:00Z", dict(S10, frame="f_01916", quote="daily level tapped 17 Oct"), "M",
    lk="A", price=149.79, tol_pips=15, t_lo="2025-09-26T00:00:00Z", t_hi="2025-09-27T23:00:00Z")
add("CT069", "USDJPY", "D", "tap", "17 Oct 2025 daily tap (low 149.381) of the 149.8 level and close above (150.616): bullish daily storyline", "2025-10-18T00:00:00Z", dict(S10, quote="tap 17 Oct; close 150.616"), "H",
    side="BUY", price=149.79, tol_pips=15, t_lo="2025-10-16T21:00:00Z", t_hi="2025-10-16T21:00:00Z")
add("CT070", "USDJPY", "4H", "bref", "Breakout above the 4H 'A' ~150.4-150.55 (last 4H high before the tap) by a full-body close on 19-20 Oct", "2025-10-21T00:00:00Z", dict(S10, frame="f_02036/f_02064", quote="A ~150.4-150.55; breakout above A (full body close, 19-20 Oct)"), "M",
    dir=1, price=150.45, tol_pips=10, k_tap="CT069", t_lo="2025-10-17T05:00:00Z", t_hi="2025-10-21T00:00:00Z")
add("CT071", "CADJPY", "D", "tap", "17 Oct 2025 daily tap of ~106.2 (low 106.237) and bounce = bullish continuation", "2025-10-18T00:00:00Z", dict(S10, frame="f_03640", quote="daily level ~106.2, tap 17 Oct"), "M",
    side="BUY", price=106.2, tol_pips=10, t_lo="2025-10-16T21:00:00Z", t_hi="2025-10-16T21:00:00Z")
# ------------------------------------------------------------------------------------------------ AUDJPY / CADJPY / EURUSD / GBPCAD
S11 = dict(video="asm-top-down")
add("CT072", "AUDJPY", "D", "level", "Daily open-close level 92.434 from the 3 Apr 2025 big bearish daily candle (c2 opens 14.7 pips lower)", "2025-05-09T00:00:00Z", dict(S11, frame="f_01276", quote="daily level 92.434"), "M",
    lk="OC_BEAR", price=92.434, tol_pips=4, t_lo="2025-04-04T00:00:00Z", t_hi="2025-04-05T23:00:00Z", note="gap between the two bearish candles 0.16%: engine OC tol is 0.01%")
add("CT073", "AUDJPY", "4H", "tap", "4H sweep of the 92.40 line (low 92.114) and bullish engulf close above on 6 May 2025", "2025-05-07T00:00:00Z", dict(S11, frame="f_01728", quote="H4 fully bullish engulf, line 92.400"), "M",
    side="BUY", price=92.40, tol_pips=8, t_lo="2025-05-06T13:00:00Z", t_hi="2025-05-06T13:00:00Z")
S12 = dict(video="asm-trade-review-session-part-1")
add("CT074", "CADJPY", "4H", "level", "4H bearish open-close level 105.41 = open of the red 4H candle on the morning of 28 Mar 2025", "2025-03-28T15:00:00Z", dict(S12, frame="f_00868", quote="4H level ~105.41 (Kevin's line)"), "H",
    lk="OC_BEAR", price=105.41, tol_pips=2, t_lo="2025-03-28T08:00:00Z", t_hi="2025-03-28T11:00:00Z")
add("CT075", "CADJPY", "4H", "fresh", "The 105.41 4H level is still FRESH when Kevin sells at ~105.22 (15:15Z, spike high 105.276)", "2025-03-28T15:00:00Z", dict(S12, quote="sell from the 15m level under the 4H level"), "M",
    lk="OC_BEAR", price=105.41, tol_pips=2, state="fresh", t_lo="2025-03-28T08:00:00Z", t_hi="2025-03-28T11:00:00Z")
S13 = dict(video="asm-day-6")
add("CT076", "EURUSD", "D", "swing", "Daily swing high 1.1613 (D line, close 1.16103 of 23 Mar bar)", "2026-03-30T21:00:00Z", dict(S13, quote="lines ~1.1613 (D swing high)"), "M",
    side="H", price=1.1613, tol_pips=5, anchor="close", t_lo="2026-03-22T21:00:00Z", t_hi="2026-03-22T21:00:00Z")
add("CT077", "EURUSD", "D", "swing", "Daily low 1.1403 (12 Mar); close vertex 1.14152, wick 1.14107", "2026-03-30T21:00:00Z", dict(S13, quote="low 1.1403 (12 Mar)"), "M",
    side="L", price=1.1405, tol_pips=8, anchor="wick", t_lo="2026-03-12T21:00:00Z", t_hi="2026-03-12T21:00:00Z")
add("CT078", "EURUSD", "D", "bias", "Daily bearish (A+ sell, W/3D/D/4H aligned)", "2026-03-30T21:00:00Z", dict(S13, quote="bearish A+ sell"), "H", dir=-1)
add("CT079", "EURUSD", "W", "bias", "Weekly bearish", "2026-03-30T21:00:00Z", dict(S13, quote="W,3D,D,4H aligned bearish"), "H", dir=-1)
S14 = dict(video="asm-day-5")
add("CT080", "GBPCAD", "4H", "swing", "4H low 1.84162 = first target (close vertex 1.84154)", "2026-03-27T20:00:00Z", dict(S14, quote="first target 1.84162"), "M",
    side="L", price=1.84162, tol_pips=3, anchor="close", t_lo="2026-03-23T21:00:00Z", t_hi="2026-03-23T21:00:00Z")
add("CT081", "GBPCAD", "4H", "swing", "4H top line 1.8500 (wick high 1.84985 of 25 Mar)", "2026-03-27T20:00:00Z", dict(S14, quote="levels 1.8500 (top)"), "M",
    side="H", price=1.8500, tol_pips=4, anchor="wick", t_lo="2026-03-25T05:00:00Z", t_hi="2026-03-25T05:00:00Z")
add("CT082", "GBPCAD", "4H", "bias", "4H bearish after the 26 Mar bearish breakout (counter-trend sell)", "2026-03-27T20:00:00Z", dict(S14, quote="4H breakout bearish Thu 26 Mar"), "M", dir=-1)

# ------------------------------------------------------------------------------------------------ added after the first scoring pass (more BOS / swing / bref / bias coverage)
add("CT083", "CHFJPY", "W", "swing", "Weekly line 198.26 drawn at the close vertex of the 21 Dec week (candle chart; close 198.246, wick 198.481)", "2026-02-27T22:00:00Z",
    dict(video="asm-weekly-recap-2", frame="f_00540", quote="W lines 198.4/197 (y-pixel read-out 198.26 / 196.83)"), "M", side="H", price=198.26, tol_pips=8, anchor="close",
    t_lo="2025-12-21T22:00:00Z", t_hi="2025-12-21T22:00:00Z")
add("CT084", "CHFJPY", "W", "swing", "Weekly line 196.83 drawn at the close vertex of the 12 Jan week (close 196.837, wick low 196.766)", "2026-02-27T22:00:00Z",
    dict(video="asm-weekly-recap-2", frame="f_00540", quote="W lines 198.4/197"), "M", side="L", price=196.83, tol_pips=8, anchor="close",
    t_lo="2026-01-11T22:00:00Z", t_hi="2026-01-11T22:00:00Z")
add("CT085", "CHFJPY", "W", "bos", "Weekly BOS up through the 198.26 line by the weekly close of ~19-23 Jan (199.538)", "2026-02-27T22:00:00Z",
    dict(video="asm-weekly-recap-2", quote="weekly bullish"), "M", dir=1, price=198.26, tol_pips=8, anchor="close", t_lo="2026-01-20T00:00:00Z", t_hi="2026-01-24T00:00:00Z", kind="BOS",
    note="break time derived from close-through; price from frame 540")
A8 = "2025-11-04T19:30:00Z"
add("CT086", "EURGBP", "W", "bias", "Weekly uptrend (full-body weekly close above the wick); his counter-trend sell lost", A8, dict(video="asm-things-to-note", quote="D/W trend up"), "M", dir=1)
add("CT087", "EURGBP", "D", "bias", "Daily uptrend (loss post-mortem: price kept rising through 0.87937)", A8, dict(video="asm-things-to-note", quote="D/W trend up"), "M", dir=1)
add("CT088", "USDCAD", "4H", "bref", "4H V low 1.36653 = breakout reference for the sell from the daily KL ~1.3719 (not yet broken on 13 May)", "2026-05-13T12:00:00Z",
    dict(S6, frame="f_01788", quote="line at 1.36653 from Mon 11 May 18:00; upper level ~1.3719"), "M",
    dir=-1, price=1.36653, tol_pips=3, k_tap="CT089", t_lo=None, t_hi=None, note="no break yet: only the reference price is scored")
add("CT089", "USDCAD", "D", "tap", "Daily wick into the upper daily KL ~1.3719 (high 1.37245 on the 12 May bar) and close back below (1.36962)", "2026-05-13T12:00:00Z",
    dict(S6, quote="upper level ~1.3719 (daily KL)"), "M", side="SELL", price=1.3719, tol_pips=5, t_lo="2026-05-11T21:00:00Z", t_hi="2026-05-11T21:00:00Z")


def pips(pair, x):
    return x / pip(pair)


def _df(pair, tf):
    return bars(pair)[tf].df.reset_index(drop=True)


def verify(it):
    """Does a candle structure of the claimed kind exist at that price/time in the H1-derived data?  (no engine involved)"""
    p, tf, c = it["pair"], it["tf"], it["comp"]
    pz = pip(p)
    if c == "bias":
        return {"ok": None, "detail": "statement only (direction as stated); no price to check"}
    df = _df(p, tf)
    t = lambda s: pd.Timestamp(s)
    if c in ("swing", "tap") and it.get("price") is not None:
        lo, hi = t(it["t_lo"]), t(it["t_hi"])
        m = df[(df.start >= lo) & (df.start <= hi)]
        tol = it["tol_pips"] * pz
        res = []
        for i, r in m.iterrows():
            if c == "swing":
                H = it["side"] == "H"
                cl_ok = abs(r.close - it["price"]) <= tol
                wk = r.high if H else r.low
                wk_ok = abs(wk - it["price"]) <= tol
                res.append((r.start.isoformat(), "close" if cl_ok else None, "wick" if wk_ok else None, round((r.close - it["price"]) / pz, 1), round((wk - it["price"]) / pz, 1)))
            else:
                S = it["side"] == "SELL"
                wick = r.high if S else r.low
                through = (wick >= it["price"] - tol) if S else (wick <= it["price"] + tol)
                back = (r.close < it["price"]) if S else (r.close > it["price"])
                res.append((r.start.isoformat(), through, back, round((wick - it["price"]) / pz, 1), round((r.close - it["price"]) / pz, 1)))
        if c == "swing":
            ok = any(x[1] or x[2] for x in res)
            return {"ok": ok, "detail": [x for x in res if x[1] or x[2]] or res[:3]}
        ok = any(x[1] and x[2] for x in res)
        return {"ok": ok, "detail": res}
    if c in ("level", "fresh"):
        lo, hi = t(it["t_lo"]), t(it["t_hi"])
        tol = it["tol_pips"] * pz
        found = []
        for i in range(1, len(df)):
            c1, c2 = df.iloc[i - 1], df.iloc[i]
            if not (lo <= c2.end <= hi):
                continue
            d1 = int(c1.close > c1.open) - int(c1.close < c1.open)
            d2 = int(c2.close > c2.open) - int(c2.close < c2.open)
            kind = {(1, -1): "A", (-1, 1): "V", (-1, -1): "OC_BEAR", (1, 1): "OC_BULL"}.get((d1, d2))
            if kind == it["lk"] and abs(c1.close - it["price"]) <= tol:
                found.append((c2.end.isoformat(), kind, round((c1.close - it["price"]) / pz, 1), "gap_pips=%.1f" % ((c2.open - c1.close) / pz)))
        return {"ok": bool(found), "detail": found}
    if c == "bos":
        lo, hi = t(it["t_lo"]), t(it["t_hi"])
        tol = it["tol_pips"] * pz
        m = df[(df.end >= lo) & (df.end <= hi)]
        px = it["price"]
        found = []
        for i, r in m.iterrows():
            prev = df.close.iloc[i - 1]
            if it["dir"] < 0 and r.close < px + tol and prev >= px - tol:
                found.append((r.end.isoformat(), r.close, prev))
            if it["dir"] > 0 and r.close > px - tol and prev <= px + tol:
                found.append((r.end.isoformat(), r.close, prev))
        return {"ok": bool(found), "detail": found}
    if c == "bref":
        if it.get("price") is None:
            return {"ok": None, "detail": "date-only"}
        if it.get("t_lo") is None:
            return {"ok": None, "detail": "price-only (reference line, no break yet)"}
        lo, hi = t(it["t_lo"]), t(it["t_hi"])
        m = df[(df.start >= lo) & (df.start <= hi)]
        tol = it["tol_pips"] * pz
        found = [(r.start.isoformat(), r.close) for _, r in m.iterrows() if (it["dir"] > 0 and r.close > it["price"] - tol and r.close <= it["price"] + 40 * tol)
                 or (it["dir"] < 0 and r.close < it["price"] + tol)]
        return {"ok": bool(found), "detail": found[:3]}
    return {"ok": None, "detail": "n/a"}


def split():
    """50/50 split by CLUSTER (video, pair) so that two drawings of the same chart never sit on both sides; greedy balance on item count,
    then on bias/non-bias so each half has a similar component mix.  A = tuning half, B = held-out half."""
    cl = {}
    for it in I:
        cl.setdefault((it["src"]["video"], it["pair"]), []).append(it["id"])
    # keep linked bref/tap items together (same cluster by construction: same pair & video)
    A, B = [], []
    for k, ids in sorted(cl.items(), key=lambda kv: (-len(kv[1]), kv[0])):
        (A if len(A) <= len(B) else B).extend(ids)
    return {"A": sorted(A), "B": sorted(B), "note": "cluster = (video, pair); greedy balance; A = tuning, B = held-out (score once)"}


def main():
    for it in I:
        it["verify"] = verify(it)
        it["tol_frac"] = None
    n_ok = sum(1 for it in I if it["verify"]["ok"])
    n_bad = [it["id"] for it in I if it["verify"]["ok"] is False]
    json.dump({"n": len(I), "note": __doc__, "items": I}, open(OUT, "w"), indent=1, default=str)
    sp = split()
    json.dump(sp, open(os.path.join(os.path.dirname(__file__), "component_split.json"), "w"), indent=1)
    from collections import Counter
    for h in "AB":
        print("split", h, len(sp[h]), dict(Counter(it["comp"] for it in I if it["id"] in set(sp[h]))))
    print(len(I), "items; verified in data:", n_ok, "; statement-only/date-only:", sum(1 for it in I if it["verify"]["ok"] is None), "; FAILED:", n_bad)
    for it in I:
        if it["verify"]["ok"] is False:
            print(it["id"], it["claim"][:70], it["verify"]["detail"])


if __name__ == "__main__":
    main()
