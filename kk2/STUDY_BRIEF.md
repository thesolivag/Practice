# Study brief (shared by all study agents)

Goal: understand Kevin King's SLK method (Structural Liquidity and Key levels) **from the course itself**, well
enough to rebuild it as code, and to replay his own trades against price data. This is an INDEPENDENT study:
a previous implementation exists and the user does not trust it.

## Independence rules (hard)
You MAY read:
- Your assigned new transcripts: `/home/user/Practice/knowledge-base/videos/<slug>/transcript.txt` (Whisper `small`, auto-ASR, noisy).
- Your assigned frames: `/tmp/claude-0/s/439278906345/scratchpad/kk_frames/<slug>/f_<sec>.jpg` (native resolution,
  open with the Read tool) and `index.json` there. Frame second = seconds from video start = transcript timestamps.
- OLD RAW transcripts only, for extra context on the same method:
  `/tmp/claude-0/s/439278906345/scratchpad/kk/knowledge-base/videos/kevin-*/transcript.txt`.
- Candle data (raw prices): `/tmp/claude-0/s/439278906345/scratchpad/kk/data/examples/<PAIR>_H1.csv.gz`
  (8 pairs, 2022-01 to 2026-10).

You MUST NOT read anything else under `/tmp/claude-0/s/439278906345/scratchpad/kk/`: no `slk/`, `bishop/`,
`STRATEGY.md`, `HANDOVER.md`, `REVIEW.md`, `CONTRACT.md`, `knowledge-base/study/`, `knowledge-base/frames/*/index.md`
(those pair frames with an earlier AI's reading), `reports/`, `research/`, `tests/`. Do not rely on any prior
analysis of this course. If you notice you have seen such a summary, say so and set it aside.

## How to work
1. Read each assigned transcript completely, in order. ASR errors are common ("eye"/"II" = high, "low" = low,
   "ILO" = higher low, "slip"/"week" = sweep/wick, "BMS/BOS", "KL" = key level). Recover meaning from context
   and from the frames; mark uncertain readings.
2. Look at frames to see what he DRAWS: where lines sit (wick or body or close), which candle is marked, labels,
   timeframe in the TradingView toolbar, pair name, dates on the axis. Pick frames where the transcript says
   "here/this/this guy" and where the chart changes. View at least 25 frames per video; more for worked examples.
3. Separate what he SAYS from what you INFER. Quote short phrases with `[mm:ss]` or `[sec]` timestamps.
4. Capture every concrete worked example: pair, timeframe, date range, what he marked, his decision (bias,
   no-trade, entry, stop, target, result if shown). These become replay ground truth.
5. Note contradictions with other lessons and unresolved questions. Do not smooth them over.

## Output: `kk2/study/<slug>.md` (one per video), sections
- **Topic & one-line summary**
- **Rules taught** (numbered; each with quote + timestamp + confidence H/M/L)
- **Definitions** (exact geometry: what price a line sits at, which candles, wick vs body vs close)
- **Procedure** (ordered steps he follows, per timeframe)
- **No-trade / invalidation rules**
- **Numbers** (pips, R, candle counts, times of day, session rules) or "none given"
- **Worked examples** (table: id, pair, TF, date/time window, what he drew, decision, outcome) - be precise about
  dates read off axes or said aloud; say how sure you are
- **Frame observations** (frame second -> what is drawn and what it shows)
- **Contradictions / open questions**
Keep it dense and factual; no filler. Final reply to the orchestrator: <=350 words with the 8-10 most important
findings and the path of your file(s).
