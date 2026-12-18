# Setup-level match definition (written BEFORE re-scoring; frozen)

Rationale: Kevin's decision backbone (HTF level tapped -> rejection -> breakout -> alignment) matters, not the exact entry QML/TF.

Tier 2 ("setup match"), per trade record with entry+stop+target stated:
1. Direction: engine order direction == Kevin direction.
2. Time: engine order created or filled in [window start - 24h, window end + 24h] (same as the strict tier).
3. Price: engine entry lies inside Kevin's stop-to-target range, i.e. for a sell stop_K >= entry_E >= target_K (buy mirrored), with 0.05% of price slack at each end.
4. Risk coverage: the engine stop is no wider than Kevin's stop distance + slack. Sell: stop_E <= stop_K + 0.05% price (buy mirrored). (Engine entry may be a different QML/TF; its stop must still lie inside Kevin's stop.)
5. Same story/level: the engine order's storyline origin K (machine.K) lies within the zone [entry_K, stop_K] widened by 0.15% of price, or within 0.15% of the entry. (K is the HTF level the engine tapped; the GT has no explicit "tapped level" for most records, so Kevin's entry zone is the proxy.)
Records without entry/stop/target: Tier 2 = direction + time only ("story-level, no price check"), reported separately and marked as such.
Tier 1 (strict) = the previous criterion (same direction in window, entry within 0.1%), reported unchanged.
Entry TF below H1 (15m/30m, or 2H) cannot be rebuilt from H1: such records are labelled "entry unobservable" but are still scored at Tier 2 (price-range test on the engine's H1/4H order).
Scoring uses ALL engine orders (any status: filled, cancelled, replaced) - the question is whether the engine "saw" the setup.
TRAIN and HOLD-OUT are reported separately; hold-out is one aggregate only.
