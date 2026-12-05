# SLK (Kevin King) independent specification

Built only from the course videos (24 transcripts + native-resolution frames), via `kk2/study/*.md`. No prior implementation was consulted.

Sections (each rule carries a source note and H/M/L confidence; each lists UNDETERMINED parameters with defaults):
1. `spec/01_structure.md` - swings, BOS/BMS/CHoCH, sweep, inducement, alignment
2. `spec/02_levels.md` - A / V / open-close key levels, lifecycle, overlap, IRL/ERL
3. `spec/03_storyline.md` - tap/reject/close + lower-TF breakout state machine, grades, gate
4. `spec/04_entry_risk.md` - entry models, stops, targets, shown-trade table

Settled by the user (override anything in the notes): breaks are judged on closes (line chart); next-day breakout is a probability grade, never a filter; single-candle liquidity targets are optional.

Undetermined parameters are defaults to be calibrated on a training split of the ground truth, never on the hold-out split (`replay/ground_truth.json`).
