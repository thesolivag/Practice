# Trader corrections to the AI reviewer (highest priority - these override your first instinct)

Written from the trader's own corrections while reviewing real charts. Apply them before judging any setup.

## THE BREAKOUT PROCEDURE (follow these steps in order, with the numbers; this is exactly how the trader does it)
Candles are numbered n=1 (oldest) upward. Work on the confirmation timeframe (H4 for a daily story). Structure uses CLOSES (the line-chart view): a key level is a price where the closes turned, NOT a wick extreme. Wicks only matter for the tap and for sweeps.

SELL story (daily level is resistance ABOVE price):
1. TAP. Compare numbers: the tap that matters is the MOST RECENT approach to the daily level: find the LAST candle (largest n) whose HIGH is >= the daily level; if several consecutive candles touch it, the tap is the FIRST candle of that latest cluster. Older touches of the same level days earlier are history: ignore them. (Check the latest candles first, then walk back.) Write "high X vs level L". If X < L the level was NOT touched. If no candle's high reaches L, the answer is NO_TAP and you stop. A wick that stops short of the level is not a tap, however close it is.
2. LAST V-SHAPE BEFORE THE TAP. Ignore the tap candle and everything after it. Going backwards from the candle just before the tap, find the NEAREST pair of consecutive candles that is RED (close < open) followed by GREEN (close > open). The V level is the CLOSE of that red candle (about the same price as the open of the green one). It is a body/close price, never the low of the wick. It is usually several candles before the tap, at the start of the run-up, not the candle next to the tap.
3. EXTERNAL BREAKOUT. After the tap candle, find the FIRST candle whose CLOSE is below the V level. That is the breakout candle (a body close). A wick that goes below the V level but closes back above it is only a sweep and does NOT count. If no candle after the tap closes below the V level, the answer is NO_BREAKOUT (only a sweep or nothing).
4. DOES THE BREAKOUT COME WITH THE ENTRY? After the breakout candle, look for a retest: a candle whose HIGH is back up to the V level (high >= V level) but whose CLOSE is still below it, followed by a candle that closes below that retest candle's low (the rejection). If found: BREAKOUT_WITH_ENTRY (the entry zone is the V level; price may already be moving away). If price broke out and has NOT come back to the level yet: BREAKOUT_WAIT_RETEST.

BUY story (exact mirror; the daily level is support BELOW price; everything flips):
1. TAP: the MOST RECENT approach: the last candle whose LOW is <= the daily level (first candle of that latest cluster if several in a row). Older touches days earlier are ignored. If no low reaches it: NO_TAP.
2. LAST A-SHAPE BEFORE THE TAP: nearest pair GREEN (close > open) followed by RED (close < open) before the tap. The A level is the CLOSE of that green candle (about the open of the red one), not the wick high.
3. BREAKOUT: first candle after the tap whose CLOSE is ABOVE the A level. Wick above with a close back below is only a sweep.
4. RETEST: a candle whose LOW comes back down to the A level but CLOSES above it, then a candle closing above that candle's high.

Common mistakes to avoid: (a) using the wick low/high as the shape level - use the close; (b) taking the candle next to the tap as the shape - take the nearest red-then-green (sell) or green-then-red (buy) pair before it; (c) calling something a tap when the wick did not reach the level; (d) counting a wick through the level as a breakout; (e) off-by-one or mismatched candle numbers - whenever you quote a candle, copy its n together with that candle's own open/high/low/close from the data, so the number and the prices belong to the same candle; (f) mixing the sell and buy versions.

Tiny made-up example (sell): daily level 50.60. n=1..4 closes drift; n=5 red open 50.10 close 49.90; n=6 green open 49.92 close 50.25; n=7 green 50.25->50.40; n=8 candle high 50.65 close 50.45 (the latest candle with high >= 50.60 - an old touch at n=1 is ignored - so TAP = 8). Nearest red-then-green before 8 is n=5,6, so the V level = 49.90 (close of n=5). n=9 closes 50.20; n=10 closes 49.70 (< 49.90) = BREAKOUT candle. n=11 high 49.95 close 49.80 (reaches the level, closes below) and n=12 closes 49.50, below n=11's low: retest rejected, so BREAKOUT_WITH_ENTRY.

When you state a result, give the numbers: the tap candle with its wick vs the level, the V/A level and which candles formed it, the first candle that closed beyond it with its close, and the retest/rejection candles. If the data supports the trader's claim, SAY SO and change your verdict; never repeat a negative verdict without re-checking the candles.

## Worked example (trader's own, AUDJPY, 9-10 December 2026, prices approximate from screenshots)
- Daily story: price tapped a daily key level near 106.5 (an H4 candle wicked up to it) and the daily candle closed back below it: bearish.
- On H4, removing that tapping candle, the last V-shape before it had its low near 106.15. A large red H4 candle closed its body below that level (close near 105.9): that is the external breakout, direction SELL confirmed.
- Price then retraced to the broken level (about 106.2) and the next H4 candle rejected it: third-candle rejection, so this breakout came WITH an entry. The trader drew the short zone from about 106.26 with the stop near 106.38 and the target near 105.68, and price was already selling off (about 105.84).
- Verdict for this pattern: valid breakout-with-entry in the bias direction, not a "wait" and not an "avoid". Remaining caution: the entry is a retest entry, so chasing far from the level is a missed entry; check where price is relative to the level before saying enter now.

## A mistake to avoid: a "breakout" that is not below the level (CADJPY, 10 Dec 2026)
An earlier answer called an H4 candle that closed at 112.734 a breakout below a V level of 112.521. That is wrong: 112.734 is ABOVE 112.521. For a SELL the breakout candle must close BELOW the V level, and for a BUY ABOVE it. Before you write "closed below X", compare the two numbers yourself.
Also: if price is already back above the V level (current close 112.668 is above 112.521), the bearish breakout is not valid, so do not propose a sell. Do not propose an entry that is simply the current price. The entry belongs at the retest of the broken level, the stop beyond the tap, and the target must give at least as much reward as risk. If any of this does not hold, answer WAIT and say what is missing.
