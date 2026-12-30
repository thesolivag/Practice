# Bishop standalone episode remodel

This revision replaces independent execution of pattern alternatives with a
causal H4 episode. It preserves the existing bias routes and mandatory external
breakout environment. It does not establish complete mentor-example matching
or profitability.

The executable sequence is: confirmed bias; known H4 break; observed inducement
take; H4 key-level reaction; positively evidenced confirmation; later retest.
An episode is identified by instrument, direction, H4 sponsor, reaction level
and H4 inducement pool identities. Model names, story variants and entry
timeframes do not create separate episode budgets.

The first objective is qualified using information known at the reaction.
H1/H3 observations of one episode use the earliest already-known H1 witness.
The selected H4 key-level exit or qualified ERL is not moved farther to improve
R. Closed candles delivering that objective after the reaction and before a
confirmation retire the episode. Reaction-bar OHLC does not establish whether
its target touch preceded its liquidity take; no intrabar order is invented.

First unambiguous confirmation per episode is the explicit selection convention.
Conflicting simultaneous plans wait. An episode cannot submit another model
after one order has been selected. New source-required H4/pool evidence creates
a new episode. Nonadjacent OC crossings with unresolved current confirmation
protection are held, not relabelled as verified engulfings. Their richer
multicandle source route remains a separate unresolved implementation task.

Engulfing and standing-extreme stops use the actual current candle pair;
breakout protection uses the declared breakout pattern. Unrelated prior H4
reaction extremes and nearby-object heuristics do not widen these stops. The
existing numerical stop buffer remains an engineering convention.

The broker validates the new frozen source proof, claims an episode once per
account, and holds new trades in a symbol with unresolved legacy exposure.
Existing filled broker positions retain their protection. Tracked pending
standalone limits from the replaced model are cancelled with an explicit
migration reason; manual orders and the other strategy accounts are excluded.
Legacy paper geometry remains immutable. New-model publication starts at its
activation timestamp, so deployment does not backfill yesterday's signals.

An unfilled remodeled limit is cancelled once closed evidence proves its
first objective arrived before any fill. Filled or OHLC-ambiguous positions
are not retrospectively erased. Broker admission independently checks fresh
M1 observations through placement time, including touch-and-return. Because
the broker omits its open minute from historical candles, a complete BID tick
reply covers that minute. Signed timestamp/price deltas are decoded using
the documented protocol. Missing or truncated coverage holds admission.
The database claims each standalone episode transactionally, so repeated
scans cannot republish it under another model ID.

Broker admission requires recent closed same-account, same-symbol commission
evidence. The conservative observed fee rate is included in the risk budget,
and estimated reward must exceed that commission. Missing or stale evidence
holds admission. This is a separate execution safeguard, not Bishop's setup
definition. Spread is recorded; future spread/slippage/financing are not
predicted by this estimate. Paper outcomes remain explicitly zero-cost.

## Evidence and validation

Primary sources: course video16 1098.8–1155.3 and saved sheet019 establish an
H4 first-exit route; Bishop bias-entries88.2–95.7 and322.7–337.6 distinguish
first and overall external objectives. Source files remain on branch
claude-bishop-aggressive in knowledge-base/.

Read-only broker audit run52576236779 contains13 recent submitted plans.
Ten NZDCAD alternatives share one H4 sponsor/pool. Order1064019877 risked
10.1pips for0.1pip reward and lost35.79 after recorded commissions despite a
positive gross close. Cached primary candles from run52578870828 show
NZDCAD13UTC high0.77251 and15UTC high0.77337 crossing the0.77230 exit before
the late16UTC confirmation. These are regression evidence, not prices to
hardcode into the strategy.

Focused tests cover real detection/emit, current pair protection, causal
publication, target delivery, economic aliases, conflicting plans, fresh
inducement, broker proof and fee-qualified sizing. Actions performs the full
repository suite and bounded current-market comparison without publishing
signals, modifying the database, or sending broker orders.

Current production input still provides complete H1 candles, so this runner
can verify H1/H2/H3/H4 confirmations. M30/M45 require authentic lower-timeframe
input; no H1 upsampling is introduced. Full breakdown replay across those
source-used timeframes remains required before claiming full fidelity.
