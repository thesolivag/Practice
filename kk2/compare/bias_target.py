"""BIAS_AND_TARGET: which engine is better on bias alignment and on the target, the old live bot (branch claude-kevin-king, slk/) or kk2?

python3 -m kk2.compare.bias_target kk2      # instrumented kk2 runs (primary, graded): daily-close biases, nearest-KL per order, Kevin queries
python3 -m kk2.compare.bias_target bot      # old bot: live bias rows (slk.live.pair_state) at every daily close, closed bars only
python3 -m kk2.compare.bias_target report   # -> kk2/compare/bias_target.json + bias_target_tables.md

Reuses kk2/compare/side_by_side.py for everything shared: data (cTrader bid M15, 27 symbols, 2022-12-01..2026-12-04), the bot import
(clean worktree of origin/claude-kevin-king, env SLK_BOT; nothing in slk/ is changed), the bot's configuration (live.build_cfg + kk_paper),
the cached entries of both engines, the M15 exit walk (stop-first on a shared bar, fill bar included; stop gaps fill at the open), the
trade-through variant (1 pip), costs (spread table + 0.5 pip slippage on stop exits) and the summaries (month-cluster bootstrap CIs).

PART 1 BIAS.  Bias is read at every daily close (kk2 D bar end, 17:00 New York) with closed bars only.
  kk2: M/W/D/4H = the MRB structure direction of that TF (Engine.dirs(), the alignment input); trade = StoryEngine.bias(dirs) direction
       (highest-B CONFIRMED storyline passing the gate): `kk2_primary` gate W+D+4H (TAUGHT), `kk2_graded` gate >=2 of M/W/D/4H.
  bot: M/W/D = slk.standing.standing(rows, tf, trend, close_at_target) on the rows slk.live.pair_state returns at that close (exactly what
       the live run stores and shows; trend = slk.story.tf_trend, as compute_pair); 4H = tf_trend(H4) (structure trend; the bot has no live
       H4 story); trade = side of the most recently confirmed story still CONFIRMED and tradable (not NO_TRADE) among D/W/M.
  (a) agreement with Kevin's stated bias, at the last daily close strictly before his statement:
       course bias records (kk2/replay/ground_truth.json, call_type bias, at date_window end as run_replay.score_bias; split.json train/holdout),
       Telegram bias_markup records (scratchpad tg/detail_*.jsonl) and the direction of each of his trades (kevin_trades.json) at
       first_post_time, TRAIN/TEST cut 2025-12-02 09:20 UTC (compare.py / align_eval.his_trades).  Agreement = engine direction == his among
       records where the engine has a direction (chance 50%); coverage = share with a direction; strict = agree / all records.
       95% CI: bootstrap over calendar weeks (trades) / Wilson (n < 30); p = exact binomial vs 50%.  TEST is reported once; nothing is selected.
  (b) predictive power: forward close-to-close return over the next 1/3/5 D bars in the bias direction, in ATR14(D) units at the bias close;
       hit rate and mean, 95% CI month-cluster bootstrap, per TF and engine.
  (c) agreement between the engines: share of days with the same direction, among days both have one.
PART 2 TARGET.  Identical entries, only the target changes; exits walked on M15 with side_by_side.exit_walk, costs as side_by_side.finish.
  kk2 entries (primary, graded; fills from the cached runs): story (native order target; also its native engine exit), 3R, 2R,
       nearest = next_target() at order creation (the nearest un-swept opposing level/swing the engine computes before it looks further),
       partial = 50% at 2R, stop to break-even, rest to the story target.
  bot entries (cached slk orders, M15 fills): native (3R + 60 entry-TF bars), story (tp2), 2R, partial (50% at 2R + BE, rest to tp2).
  R multiples use the order's limit risk (kk_paper.targets); R results use the fill risk, as side_by_side.
  Selection: the best target per entry set by net mean R on entries before 2024-12-01; the later half is reported once for it.
  Kevin's targets: his 17 pre-trade setups (verify_m1) and every trade with entry, stop and target.  His target in R vs each rule: 3R, 2R,
       the bot's story target (the bot story in his direction confirmed and active at the last daily close before his post) and kk2's story
       target / nearest key level (state just before his post, for his entry and direction).  Match = rule target within 25% of his reward.
No parameter of either engine was changed or tuned.
"""
import glob, json, os, pickle, sys
from collections import OrderedDict
from dataclasses import replace
from multiprocessing import Pool

import numpy as np
import pandas as pd

from kk2.compare import side_by_side as S
from kk2.engine.bars import load_bars, drop_off_session, m15_to_h1, build_mtf_m15
from kk2.engine.engine import Engine
from kk2.engine.levels import next_target, target_candidates
from kk2.engine.story import CONFIRMED, GRADE_SCORE
from kk2.replay import profit_eval as PE
from kk2.telegram import align_eval as AE
from kk2.telegram import m15_eval as ME
from kk2.telegram.build import pip

HERE = S.HERE
SCR = S.SCR
CACHE = os.path.join(SCR, "bt_cache")
PAIRS = S.PAIRS
CUT = S.CUT
HALF = pd.Timestamp("2024-12-01", tz="UTC")
KK2 = S.KK2
TFS = ("M", "W", "D", "4H")
REPO = os.path.dirname(os.path.dirname(HERE))


# ------------------------------------------------------------------ Kevin's records
def kevin_trades():
    return json.load(open(os.path.join(HERE, "..", "telegram", "kevin_trades.json")))["trades"]


def queries_for(pair):
    """(time, id, entry, dir) for every Kevin trade on this pair with an entry (kk2 state is read just before `time`)."""
    out = []
    for t in kevin_trades():
        if t["pair"] == pair and t["entry"] is not None and t["direction"] in ("buy", "sell"):
            out.append((np.datetime64(pd.Timestamp(t["first_post_time"]).tz_convert("UTC").tz_localize(None)), t["trade_id"],
                        float(t["entry"]), 1 if t["direction"] == "buy" else -1, None if t["stop"] is None else float(t["stop"])))
    return sorted(out)


# ------------------------------------------------------------------ kk2 instrumented run
class KEng(Engine):
    """Engine with read-only hooks: biases at every D close, the nearest target at each order's creation, Kevin queries.  Behaviour unchanged."""

    def __init__(self, pair, m, p, queries):
        super().__init__(pair, m, p)
        self.q, self.qi, self.qout = queries, 0, {}
        self.dsnap, self.near = [], {}
        self._nl = None
        orig = self.entry._far_target

        def ft(entry, m_, books, structs, risk, min_rr, nearest):
            self._nl = nearest
            return orig(entry, m_, books, structs, risk, min_rr, nearest)
        self.entry._far_target = ft

    def _place(self, o, n):
        self.near[o.id] = self._nl
        self._nl = None
        super()._place(o, n)

    def _best(self, d):
        best = None
        for m in self.story.live:
            if m.state != CONFIRMED or m.dir != d:
                continue
            rank = (-list(("M", "W", "D", "4H")).index(m.B), GRADE_SCORE[m.grade], m.rej_idx)
            if best is None or rank > best[0]:
                best = (rank, m)
        return None if best is None else best[1]

    def _query(self, q):
        A, qid, entry, d, stop = q
        m = self._best(d)
        if m is not None:
            books = [b for b in (self.books.get(m.B), self.books.get(m.L)) if b is not None]
            structs = [self.structs[t] for t in (m.B, m.L) if t in self.structs]
        else:
            books, structs = [self.books["D"], self.books["4H"]], [self.structs["D"], self.structs["4H"]]
        near = next_target(entry, d, books, structs, self.p.tol_overlap_frac)
        st = m.targets[-1] if (m is not None and m.targets) else None
        if st is not None and not ((st > entry) if d > 0 else (st < entry)):
            st = None
        rule = None                       # kk2's own target rule (EntryEngine._far_target) for his entry and stop
        if stop is not None and abs(entry - stop) > 0 and (entry - stop) * d > 0:
            risk, mr = abs(entry - stop), self.p.min_rr
            if st is not None and abs(st - entry) / risk >= mr:
                rule = st
            elif near is not None and abs(near - entry) / risk >= mr:
                rule = near
            else:
                rule = next((x for x in target_candidates(entry, d, books, structs) if abs(x - entry) / risk >= mr), None)
        self.qout[qid] = dict(story=st, story_B=None if m is None else m.B, nearest=near, rule=rule)

    def _reveal(self, t64, n):
        while self.qi < len(self.q) and self.q[self.qi][0] <= t64:
            self._query(self.q[self.qi])
            self.qi += 1
        d0 = self.ptr["D"]
        super()._reveal(t64, n)
        if self.ptr["D"] > d0:
            dirs = self.dirs()
            b = self.story.bias(dirs)
            self.dsnap.append((self.mtf["D"].end[self.ptr["D"] - 1], *[int(dirs.get(tf, 0)) for tf in TFS],
                               0 if b is None else int(b["dir"]), None if b is None else b["driving_tf"]))


def kk2_pair(args):
    pair, name = args
    os.makedirs(CACHE, exist_ok=True)
    p = KK2[name]
    f = os.path.join(CACHE, f"kk2_{name}_{pair}_{ME._key(p)}.pkl")
    if os.path.exists(f):
        return pickle.load(open(f, "rb"))
    m = load_bars(os.path.join(S.BARS, f"{pair}_M15.csv.gz"))
    e = KEng(pair, m, p, queries_for(pair))
    r = e.run()
    D = e.mtf["D"]
    snap = pd.DataFrame(e.dsnap, columns=["t", *TFS, "trade", "trade_B"])
    out = dict(snap=snap, near=e.near, q=e.qout, sig=r.signals, n_trades=len(r.trades),
               dbars=pd.DataFrame(dict(end=D.end, o=D.o, h=D.h, l=D.l, c=D.c)))
    pickle.dump(out, open(f, "wb"))
    return out


def stage_kk2():
    jobs = [(p, nm) for nm in KK2 for p in PAIRS]
    with Pool(4) as pool:
        out = pool.map(kk2_pair, jobs, chunksize=1)
    res = {nm: {} for nm in KK2}
    for (p, nm), o in zip(jobs, out):
        res[nm][p] = o
    return res


# ------------------------------------------------------------------ bot bias at every daily close
def bot_pair_bias(pair):
    os.makedirs(CACHE, exist_ok=True)
    f = os.path.join(CACHE, f"botbias_{pair}.pkl")
    if os.path.exists(f):
        return pickle.load(open(f, "rb"))
    live, kk_paper, St, E = S._bot_modules()
    from slk import standing
    cfg, ecfg, vals = S.bot_cfg()
    m, M = S.m15(pair)
    h1 = m15_to_h1(m).set_index("time")[["open", "high", "low", "close"]]
    h1.index = pd.DatetimeIndex(h1.index).tz_convert("UTC")
    h1.index.name = "t"
    D = build_mtf_m15(m, ("1H", "D"))["D"]
    hist = pd.Timedelta(days=live.HISTORY_DAYS)
    rows_out, conf_out = [], []
    for t64 in D.end:
        now = pd.Timestamp(t64, tz="UTC")
        h = h1[(h1.index < now) & (h1.index >= now - hist)]
        if len(h) < 24 * 30:
            continue
        rows = live.pair_state(pair, h, now, ["M", "W", "D"], cfg)
        hc = live.drop_forming(h, "H1", now)
        tr = {st: St.tf_trend(live.drop_forming(hc, St.STORIES[st][0], now), st, cfg) for st in ("M", "W", "D")}
        tr4 = St.tf_trend(live.drop_forming(hc, "H4", now), "H4", cfg)
        side = {st: standing.standing(rows, st, tr[st], cfg.get("close_at_target", False))["side"] for st in ("M", "W", "D")}
        act = [r for r in rows if r["status"] == "CONFIRMED" and r.get("confirm_time") is not None]
        trd = [r for r in act if not r.get("no_trade")]
        trd = max(trd, key=lambda r: r["confirm_time"]) if trd else None
        sg = lambda s: 0 if s is None else (1 if s == "BUY" else -1)
        rows_out.append((t64, sg(side["M"]), sg(side["W"]), sg(side["D"]), 1 if tr4 == "up" else -1 if tr4 == "down" else 0,
                         0 if trd is None else sg(trd["side"]), None if trd is None else trd["story"]))
        for r in act:
            conf_out.append((t64, r["story"], sg(r["side"]), r.get("target"), r.get("_initial_target"), bool(r.get("no_trade")),
                             str(r["confirm_time"])))
    out = dict(snap=pd.DataFrame(rows_out, columns=["t", *TFS, "trade", "trade_B"]),
               conf=pd.DataFrame(conf_out, columns=["t", "story", "dir", "target", "initial_target", "no_trade", "confirm_time"]))
    pickle.dump(out, open(f, "wb"))
    return out


def stage_bot():
    with Pool(4) as pool:
        out = pool.map(bot_pair_bias, PAIRS, chunksize=1)
    return dict(zip(PAIRS, out))


# ------------------------------------------------------------------ statistics helpers
def binom_p(k, n, p=0.5):
    """exact two-sided binomial p-value (sum of outcomes no more likely than k)."""
    from math import comb
    if n == 0:
        return None
    pk = [comb(n, i) * p ** i * (1 - p) ** (n - i) for i in range(n + 1)]
    return float(min(1.0, sum(x for x in pk if x <= pk[k] * (1 + 1e-9))))


def wilson(k, n, z=1.96):
    if n == 0:
        return (np.nan, np.nan)
    ph = k / n
    den = 1 + z * z / n
    c = (ph + z * z / (2 * n)) / den
    h = z * np.sqrt(ph * (1 - ph) / n + z * z / (4 * n * n)) / den
    return (float(c - h), float(c + h))


def prop_ci(x, clusters=None):
    """95% CI of a share: cluster bootstrap (n >= 30 and clusters given) else Wilson."""
    x = np.asarray(x, float)
    if len(x) >= 30 and clusters is not None:
        return tuple(float(v) for v in PE.boot_ci(x, clusters=clusters))
    return wilson(int(x.sum()), len(x))


def joint_diff_ci(a, ca, b, cb, nb=3000, seed=3):
    """95% CI of mean(a) - mean(b), resampling calendar clusters jointly (paired when a and b share clusters)."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    ca, cb = pd.Series(ca).astype(str).to_numpy(), pd.Series(cb).astype(str).to_numpy()
    U = np.unique(np.concatenate([ca, cb]))
    ix = {u: i for i, u in enumerate(U)}
    ia, ib = np.array([ix[u] for u in ca]), np.array([ix[u] for u in cb])
    sa, na = np.bincount(ia, a, len(U)), np.bincount(ia, None, len(U))
    sb, nb_ = np.bincount(ib, b, len(U)), np.bincount(ib, None, len(U))
    rng = np.random.default_rng(seed)
    out = []
    for _ in range(nb):
        w = np.bincount(rng.integers(0, len(U), len(U)), minlength=len(U))
        if (w * na).sum() == 0 or (w * nb_).sum() == 0:
            continue
        out.append((w * sa).sum() / (w * na).sum() - (w * sb).sum() / (w * nb_).sum())
    return (float(np.percentile(out, 2.5)), float(np.percentile(out, 97.5)))


# ------------------------------------------------------------------ PART 1: bias
def load_bias(kk, bot):
    """{engine: DataFrame(pair, t, M, W, D, 4H, trade)}; kk2 per-TF columns are the same for both configs (MRB directions)."""
    E = OrderedDict()
    E["bot"] = pd.concat([bot[p]["snap"].assign(pair=p) for p in PAIRS], ignore_index=True)
    for nm in KK2:
        E[nm] = pd.concat([kk[nm][p]["snap"].assign(pair=p) for p in PAIRS], ignore_index=True)
    for d in E.values():
        d["t"] = pd.to_datetime(d["t"]).dt.tz_localize("UTC")
    return E


def at_close(df_pair, t):
    """row of the last daily close strictly before t (or None)."""
    tt = df_pair["t"].dt.tz_convert("UTC").dt.tz_localize(None).to_numpy().astype("datetime64[ns]")
    i = int(np.searchsorted(tt, np.datetime64(t.tz_convert("UTC").tz_localize(None).to_datetime64()), "left")) - 1
    return None if i < 0 else df_pair.iloc[i]


TF_OF = {"M": "M", "1M": "M", "W": "W", "1W": "W", "D": "D", "1D": "D", "3D": "D", "4H": "4H", "H4": "4H", "4h": "4H",
         "2H": "4H", "2h": "4H", "1H": "4H", "1h": "4H", "H1": "4H"}


def his_tf(x):
    import re
    x = re.split(r"[ /+,]+", (x or "").strip())[0]
    if x in TF_OF:
        return TF_OF[x]
    if re.fullmatch(r"\d+m|M\d+", x):
        return "4H"                     # sub-H1 charts: the nearest engine TF is 4H
    return None


def kevin_bias_records():
    rows = []
    split = json.load(open(os.path.join(HERE, "..", "replay", "split.json")))
    for r in json.load(open(os.path.join(HERE, "..", "replay", "ground_truth.json"))):
        if r["call_type"] != "bias" or not r["data_available"] or r["direction"] not in ("buy", "sell") or r["pair"] not in PAIRS:
            continue
        rows.append(dict(src="course", id=r["id"], pair=r["pair"], t=pd.Timestamp(r["date_window"]["end_utc"], tz="UTC"),
                         dir=1 if r["direction"] == "buy" else -1, tf=his_tf(r["signal_tf"]),
                         split="TEST" if r["id"] in split["holdout"] else "TRAIN"))
    for f in sorted(glob.glob(os.path.join(SCR, "tg", "detail_*.jsonl"))):
        for line in open(f):
            r = json.loads(line)
            if r.get("kind") != "bias_markup":
                continue
            pr = (r.get("pair") or "").split(" ")[0]
            dr = (r.get("direction") or "").strip().lower()
            if pr not in PAIRS or not (dr.startswith("buy") or dr.startswith("sell")) or " then " in dr:
                continue
            t = pd.Timestamp(r["post_time"]).tz_convert("UTC")
            rows.append(dict(src="markup", id=str(r["post_id"]), pair=pr, t=t, dir=1 if dr.startswith("buy") else -1,
                             tf=his_tf(r.get("chart_tf")), split="TRAIN" if t < CUT else "TEST"))
    for r in kevin_trades():
        if r["pair"] not in PAIRS or r["direction"] not in ("buy", "sell"):
            continue
        t = pd.Timestamp(r["first_post_time"]).tz_convert("UTC")
        rows.append(dict(src="trades", id=r["trade_id"], pair=r["pair"], t=t, dir=1 if r["direction"] == "buy" else -1,
                         tf=his_tf(r.get("chart_tf_first")), split="TRAIN" if t < CUT else "TEST"))
    return pd.DataFrame(rows)


def score_agreement(E, K):
    """per record and engine: the engine's direction on each TF and the trade bias at the last daily close before his statement."""
    by = {nm: {p: g.sort_values("t").reset_index(drop=True) for p, g in d.groupby("pair")} for nm, d in E.items()}
    out = []
    for r in K.itertuples():
        row = dict(r._asdict())
        row.pop("Index")
        for nm in E:
            s = at_close(by[nm][r.pair], r.t) if r.pair in by[nm] else None
            for c in (*TFS, "trade"):
                row[f"{nm}:{c}"] = 0 if s is None else int(s[c])
            row[f"{nm}:his_tf"] = 0 if (s is None or not isinstance(r.tf, str)) else int(s[r.tf])
        out.append(row)
    return pd.DataFrame(out)


def agree_summary(A, col, sub):
    v = sub[col].to_numpy()
    d = sub["dir"].to_numpy()
    m = v != 0
    n, k = int(m.sum()), int((v[m] == d[m]).sum())
    wk = sub["t"].dt.strftime("%G-%V").to_numpy()
    ci = prop_ci((v[m] == d[m]).astype(float), wk[m]) if n else (np.nan, np.nan)
    return dict(N=len(sub), n=n, agree=k, rate=(k / n) if n else None, ci=ci, p=binom_p(k, n),
                coverage=n / len(sub) if len(sub) else None, strict=k / len(sub) if len(sub) else None)


def part1a(A):
    res = OrderedDict()
    engines = ["bot", *KK2]
    for src in ("course", "markup", "trades"):
        for sp in ("TRAIN", "TEST", "ALL"):
            sub = A[A.src == src] if sp == "ALL" else A[(A.src == src) & (A.split == sp)]
            for nm in engines:
                for c in (*TFS, "trade", "his_tf"):
                    if nm in KK2 and nm != "kk2_primary" and c != "trade":
                        continue                                    # kk2 per-TF directions do not depend on the gate
                    res[f"{src}|{sp}|{nm}|{c}"] = agree_summary(A, f"{nm}:{c}", sub)
    # paired difference of trade-bias agreement on his trades (records where both engines have a direction)
    diffs = {}
    for sp in ("TRAIN", "TEST", "ALL"):
        sub = A[A.src == "trades"] if sp == "ALL" else A[(A.src == "trades") & (A.split == sp)]
        for nm in KK2:
            for c in ("trade", "D", "4H", "W"):
                cb = f"bot:{c}"
                ck = f"{nm}:{c}" if c == "trade" else f"kk2_primary:{c}"
                a = (sub[cb] == sub["dir"]).astype(float) - (sub[cb] == -sub["dir"]).astype(float)        # +1 agree, -1 against, 0 none
                b = (sub[ck] == sub["dir"]).astype(float) - (sub[ck] == -sub["dir"]).astype(float)
                wk = sub["t"].dt.strftime("%G-%V")
                diffs[f"{sp}|{c}|bot-{nm if c == 'trade' else 'kk2'}"] = dict(
                    n=len(sub), bot_net=float(a.mean()), kk2_net=float(b.mean()), diff=float((a - b).mean()),
                    ci=joint_diff_ci(a.to_numpy(), wk, b.to_numpy(), wk))
    return res, diffs


def fwd_table(kk):
    """per pair: D close times, forward 1/3/5-bar close-to-close move in ATR14 units."""
    out = {}
    for p in PAIRS:
        D = kk["kk2_primary"][p]["dbars"]
        c, h, l = D.c.to_numpy(), D.h.to_numpy(), D.l.to_numpy()
        tr = np.maximum(h - l, np.maximum(np.abs(h - np.r_[np.nan, c[:-1]]), np.abs(l - np.r_[np.nan, c[:-1]])))
        tr[0] = h[0] - l[0]
        atr = pd.Series(tr).rolling(14).mean().to_numpy()
        f = pd.DataFrame({"t": pd.to_datetime(D.end).dt.tz_localize("UTC")})
        for k in (1, 3, 5):
            f[f"f{k}"] = (np.r_[c[k:], [np.nan] * k] - c) / atr
        out[p] = f
    return out


def part1b(E, F):
    res = OrderedDict()
    for nm, d in E.items():
        x = pd.concat([d[d.pair == p].merge(F[p], on="t", how="inner").assign(pair=p) for p in PAIRS], ignore_index=True)
        x["ym"] = x.t.dt.strftime("%Y-%m")
        for c in (*TFS, "trade"):
            if nm in KK2 and nm != "kk2_primary" and c != "trade":
                continue
            for sp, g0 in (("ALL", x), ("TEST", x[x.t >= CUT])):
                g = g0[g0[c] != 0]
                for k in (1, 3, 5):
                    v = (g[f"f{k}"] * g[c]).to_numpy()
                    ok = np.isfinite(v)
                    v, ym = v[ok], g.ym.to_numpy()[ok]
                    if len(v) < 30:
                        res[f"{nm}|{c}|{sp}|{k}"] = dict(n=len(v)); continue
                    res[f"{nm}|{c}|{sp}|{k}"] = dict(n=len(v), days=len(g0), hit=float((v > 0).mean()),
                                                      hit_ci=tuple(float(z) for z in PE.boot_ci((v > 0).astype(float), clusters=ym)),
                                                      mean=float(v.mean()), mean_ci=tuple(float(z) for z in PE.boot_ci(v, clusters=ym)))
    return res


def part1b_diff(E, F, k=5):
    """bot - kk2 mean forward ATR move (k days) in the bias direction, per TF; joint month bootstrap."""
    res = {}
    xs = {}
    for nm in ("bot", "kk2_primary", "kk2_graded"):
        d = E[nm]
        x = pd.concat([d[d.pair == p].merge(F[p], on="t", how="inner") for p in PAIRS], ignore_index=True)
        x["ym"] = x.t.dt.strftime("%Y-%m")
        xs[nm] = x
    for c in (*TFS, "trade"):
        for kn in ("kk2_primary", "kk2_graded"):
            if kn == "kk2_graded" and c != "trade":
                continue
            a = xs["bot"][(xs["bot"][c] != 0) & xs["bot"][f"f{k}"].notna()]
            b = xs[kn][(xs[kn][c] != 0) & xs[kn][f"f{k}"].notna()]
            va, vb = (a[f"f{k}"] * a[c]).to_numpy(), (b[f"f{k}"] * b[c]).to_numpy()
            res[f"{c}|bot-{kn}"] = dict(diff=float(va.mean() - vb.mean()), ci=joint_diff_ci(va, a.ym, vb, b.ym))
    return res


def part1c(E):
    res = {}
    a = E["bot"]
    for nm in KK2:
        m = a.merge(E[nm], on=["pair", "t"], suffixes=("_b", "_k"))
        for c in (*TFS, "trade"):
            if nm != "kk2_primary" and c != "trade":
                continue
            both = m[(m[c + "_b"] != 0) & (m[c + "_k"] != 0)]
            res[f"{nm}|{c}"] = dict(days=len(m), both=len(both), same=float((both[c + "_b"] == both[c + "_k"]).mean()) if len(both) else None,
                                    bot_has=float((m[c + "_b"] != 0).mean()), kk2_has=float((m[c + "_k"] != 0).mean()))
    return res


# ------------------------------------------------------------------ PART 2: target
def walk_px(M, k, d, stop, target):
    """first exit on M15 from bar k: (price, reason, index); stop-first on a shared bar; a later-bar stop gap fills at the open."""
    H, L, O = M["h"][k:], M["l"][k:], M["o"][k:]
    hs = (L <= stop) if d > 0 else (H >= stop)
    ht = (H >= target) if d > 0 else (L <= target)
    js = int(hs.argmax()) if hs.any() else 10 ** 9
    jt = int(ht.argmax()) if ht.any() else 10 ** 9
    if js == jt == 10 ** 9:
        return np.nan, "open", len(M["t"]) - 1
    if js <= jt:
        gap = js > 0 and ((O[js] <= stop) if d > 0 else (O[js] >= stop))
        return (O[js] if gap else stop), "stop", k + js
    return target, "target", k + jt


def partial_exit(M, k, d, e, stop, t2, story):
    """50% at 2R (t2), stop to break-even (from the next M15 bar), rest to the story target.  Story at or inside 2R -> all at story.
    Returns (R, reason, exit index, stop_frac) with R on the fill risk."""
    risk = abs(e - stop)
    if (story - t2) * d <= 0:
        px, why, j = walk_px(M, k, d, stop, story)
        return (px - e) * d / risk, why, j, 1.0 if why == "stop" else 0.0
    px, why, j = walk_px(M, k, d, stop, t2)
    if why != "target":
        return (px - e) * d / risk if why == "stop" else np.nan, why, j, 1.0 if why == "stop" else 0.0
    r1 = 0.5 * (t2 - e) * d / risk
    hit_story = (M["h"][j] >= story) if d > 0 else (M["l"][j] <= story)
    if hit_story:
        return r1 + 0.5 * (story - e) * d / risk, "target", j, 0.0
    if j + 1 >= len(M["t"]):
        return np.nan, "open", j, 0.0
    px2, why2, j2 = walk_px(M, j + 1, d, e, story)
    if why2 == "open":
        return np.nan, "open", j2, 0.0
    return r1 + 0.5 * (px2 - e) * d / risk, "partial+" + why2, j2, 0.5 if why2 == "stop" else 0.0


def variant_rows(base, Mx, variants):
    """base: one row per entry (pair, k, dir, e, stop, lim, story, near, tf_e, entry_time, signal_time ...).  Returns {variant: trades}."""
    out = {v: [] for v in variants}
    for r in base.itertuples():
        M = Mx[r.pair]
        k, d, e, stop = int(r.k), int(r.dir), float(r.e), float(r.stop)
        R0 = abs(r.lim - stop)
        res = {}
        for v in variants:
            sf = None
            if v in ("3R", "2R", "native"):
                tgt = r.lim + d * (3.0 if v in ("3R", "native") else 2.0) * R0
            elif v == "story":
                tgt = r.story
            elif v == "nearest":
                tgt = r.near
            if v == "partial":
                R, why, j, sf = partial_exit(M, k, d, e, stop, r.lim + d * 2.0 * R0, r.story)
                tgt = r.story
            elif v == "native":
                hrs = {"H1": 1, "H2": 2, "H4": 4, "D": 24, "W": 120, "M": 520}[r.tf_e] * 60
                t_cap = np.datetime64(pd.Timestamp(r.fill_time).tz_localize(None).to_datetime64()) + np.timedelta64(hrs, "h")
                R, why, j, _ = S.exit_walk(M, k, d, e, stop, tgt, t_cap)
            else:
                if tgt is None or not np.isfinite(tgt) or (tgt - e) * d <= 0:
                    R, why, j = np.nan, "no_target", k
                else:
                    R, why, j, _ = S.exit_walk(M, k, d, e, stop, tgt)
            res[v] = (R, why, j, tgt, sf)
        if any(w in ("open",) for _, w, _, _, _ in res.values()):
            continue                                                   # identical entries in every variant: drop any still open
        for v, (R, why, j, tgt, sf) in res.items():
            if why == "no_target":
                continue
            out[v].append(dict(pair=r.pair, tf_e=r.tf_e, dir=d, entry_time=r.entry_time, exit_time=pd.Timestamp(M["t"][j], tz="UTC"),
                               entry=e, stop=stop, target=tgt, r=float(R), reason=why, ambiguous=False,
                               stop_frac=float(sf if sf is not None else (1.0 if why == "stop" else 0.0)), max_bars=False))
    return {v: S.finish(pd.DataFrame(x)) for v, x in out.items() if len(x)}


def kk2_base(run, inst, Mx):
    rows = []
    for p in PAIRS:
        t = run[p]["trades"]
        if t is None or len(t) == 0:
            continue
        sig = run[p]["sig"].set_index("order")
        near = inst[p]["near"]
        M = Mx[p]
        for r in t.itertuples():
            et = pd.Timestamp(r.entry_time).tz_convert("UTC").tz_localize(None)
            k = int(np.searchsorted(M["t"], np.datetime64(et), "left"))
            if k >= len(M["t"]) or M["t"][k] != np.datetime64(et):
                continue
            o = sig.loc[r.order]
            rows.append(dict(pair=p, order=r.order, k=k, dir=int(r.dir), e=float(r.entry), stop=float(r.stop), lim=float(o.entry),
                             story=float(r.target), near=near.get(r.order), tf_e=r.tf_e, entry_time=pd.Timestamp(r.entry_time).tz_convert("UTC"),
                             r_native=float(r.r), reason_native=r.reason))
    return pd.DataFrame(rows)


def bot_base(run, Mx):
    rows = []
    for p, r in run.items():
        M = Mx[p]
        for t in r["trades"]:
            k = int(t["_m15"])
            d = -1 if t["side"] == "SELL" else 1
            lim, stop = float(t["entry"]), float(t["stop"])
            e = min(lim, M["o"][k]) if d > 0 else max(lim, M["o"][k])
            rows.append(dict(pair=p, k=k, dir=d, e=e, stop=stop, lim=lim, story=float(t["tp2"]), near=float(t["tp1"]), tf_e=t["tf"],
                             fill_time=pd.Timestamp(t["fill_time"]).tz_localize("UTC") if pd.Timestamp(t["fill_time"]).tzinfo is None else pd.Timestamp(t["fill_time"]),
                             entry_time=pd.Timestamp(M["t"][k], tz="UTC")))
    return pd.DataFrame(rows)


def tsum(d):
    if len(d) < 3:
        return dict(n=len(d))
    g, n = d.r.to_numpy(), d.net.to_numpy()
    return dict(n=len(d), win=float((g > 0).mean()), gross=float(g.mean()), gross_ci=PE.boot_ci(g, clusters=d.ym.to_numpy()),
                net=float(n.mean()), net_ci=PE.boot_ci(n, clusters=d.ym.to_numpy()), maxdd_net=PE.max_dd(d.sort_values("exit_time").net),
                total_net=float(n.sum()), rr_med=float(d.rr.median()))


def part2(kk_runs, kk_inst, bot_run, bot_thr):
    Mx = {p: S.m15(p)[1] for p in PAIRS}
    sets = OrderedDict()
    KV = ("story", "3R", "2R", "nearest", "partial")
    BV = ("native", "story", "2R", "partial", "3R")
    sets["bot"] = (bot_base(bot_run, Mx), BV)
    sets["bot_through"] = (bot_base(bot_thr, Mx), BV)
    checks = {}
    for nm, (run, run_thr) in kk_runs.items():
        b = kk2_base(run, kk_inst[nm], Mx)
        sets[nm] = (b, KV)
        bt = kk2_base(run_thr, kk_inst[nm], Mx)
        # near of the trade-through run: same order ids, only kept where the order is identical to the touch run's
        ok = []
        for r in bt.itertuples():
            s0 = run[r.pair]["sig"]
            m = s0[s0.order == r.order]
            ok.append(len(m) == 1 and abs(float(m.entry.iloc[0]) - r.lim) < 1e-9 and abs(float(m.stop.iloc[0]) - r.stop) < 1e-9)
        checks[nm + "_through_orders_identical"] = float(np.mean(ok)) if ok else None
        sets[nm + "_through"] = (bt[np.array(ok, bool)] if ok else bt, KV)
    T, res, sel = OrderedDict(), OrderedDict(), OrderedDict()
    for nm, (b, V) in sets.items():
        T[nm] = variant_rows(b, Mx, V)
        res[nm] = OrderedDict()
        for v, d in T[nm].items():
            res[nm][v] = dict(ALL=tsum(d), EARLY=tsum(d[d.entry_time < HALF]), LATE=tsum(d[d.entry_time >= HALF]))
        if not nm.endswith("_through"):
            early = {v: res[nm][v]["EARLY"].get("net", -9) for v in V}
            best = max(early, key=early.get)
            sel[nm] = dict(chosen=best, early=early, late=res[nm][best]["LATE"])
    # native-exit reference and re-walk check for kk2
    for nm in KK2:
        st = T[nm]["story"]
        ref = S.kk2_trades(kk_runs[nm][0])
        res[nm]["engine_native_exit"] = dict(ALL=tsum(ref), EARLY=tsum(ref[ref.entry_time < HALF]), LATE=tsum(ref[ref.entry_time >= HALF]))
        b = sets[nm][0]
        mm = b.merge(st[["pair", "entry_time", "dir", "r"]], on=["pair", "entry_time", "dir"], how="inner")
        checks[nm + "_story_rewalk_same_R"] = float((np.abs(mm.r - mm.r_native) < 1e-6).mean()) if len(mm) else None
    # how sure: chosen-target LATE net, bot vs each kk2 set (joint month bootstrap)
    diffs = {}
    for nm in KK2:
        a = T["bot"][sel["bot"]["chosen"]]
        b = T[nm][sel[nm]["chosen"]]
        a, b = a[a.entry_time >= HALF], b[b.entry_time >= HALF]
        diffs[f"bot({sel['bot']['chosen']}) - {nm}({sel[nm]['chosen']}) LATE net"] = dict(
            diff=float(a.net.mean() - b.net.mean()), ci=joint_diff_ci(a.net.to_numpy(), a.ym, b.net.to_numpy(), b.ym))
    # within each entry set: chosen target minus native target, LATE (paired by entry)
    for nm in ("bot", *KK2):
        nat = "native" if nm == "bot" else "story"
        ch = sel[nm]["chosen"]
        if ch == nat:
            continue
        a, b = T[nm][ch], T[nm][nat]
        a, b = a[a.entry_time >= HALF], b[b.entry_time >= HALF]
        diffs[f"{nm}: {ch} - {nat} LATE net"] = dict(diff=float(a.net.mean() - b.net.mean()), ci=joint_diff_ci(a.net.to_numpy(), a.ym, b.net.to_numpy(), b.ym))
    # the two engines' own target rules on the same entries: fixed 3R (bot) minus story (kk2), ALL and LATE (paired by entry)
    for nm in ("bot", *KK2):
        a, b = T[nm]["3R"], T[nm]["story"]
        for sp, f in (("ALL", lambda d: d), ("LATE", lambda d: d[d.entry_time >= HALF])):
            x, y = f(a), f(b)
            diffs[f"{nm}: 3R - story {sp} net"] = dict(diff=float(x.net.mean() - y.net.mean()), ci=joint_diff_ci(x.net.to_numpy(), x.ym, y.net.to_numpy(), y.ym))
    return res, sel, diffs, checks


# ------------------------------------------------------------------ Kevin's targets vs the rules
def kevin_targets(kk_inst, bot):
    pre = set(r["trade_id"] for r in json.load(open(os.path.join(HERE, "..", "telegram", "verify_m1.json")))["trades"]
              if r.get("first_kind") == "pre-trade" and r.get("status") == "filled")
    rows = []
    for t in kevin_trades():
        if t["pair"] not in PAIRS or None in (t["entry"], t["stop"], t["target"]) or t["direction"] not in ("buy", "sell"):
            continue
        e, s, g = float(t["entry"]), float(t["stop"]), float(t["target"])
        d = 1 if t["direction"] == "buy" else -1
        risk = abs(e - s)
        if risk <= 0 or (g - e) * d <= 0 or (e - s) * d <= 0:
            continue
        A = pd.Timestamp(t["first_post_time"]).tz_convert("UTC")
        his = (g - e) * d / risk
        q = kk_inst["kk2_primary"][t["pair"]]["q"].get(t["trade_id"], {})
        conf = bot[t["pair"]]["conf"]
        tl = pd.to_datetime(conf.t).dt.tz_localize("UTC") if len(conf) else pd.Series([], dtype="datetime64[ns, UTC]")
        bs = None
        if len(conf):
            last = tl[tl < A].max() if (tl < A).any() else None
            if last is not None:
                c = conf[(tl == last).to_numpy() & (conf.dir == d).to_numpy()]
                c = c[c.target.notna()]
                if len(c):
                    x = float(c.sort_values("confirm_time").target.iloc[-1])
                    bs = x if (x - e) * d > 0 else None
        R = lambda x: None if x is None or not np.isfinite(x) or (x - e) * d <= 0 else float((x - e) * d / risk)
        ks, kn = R(q.get("story")), R(q.get("nearest"))
        rows.append(dict(id=t["trade_id"], pair=t["pair"], pre=t["trade_id"] in pre, his=his, R3=3.0, R2=2.0, bot_story=R(bs),
                         kk2_story=ks, kk2_nearest=kn, kk2_native=R(q.get("rule")), split="TRAIN" if A < CUT else "TEST"))
    return pd.DataFrame(rows)


RULES = ("R3", "R2", "bot_story", "kk2_story", "kk2_nearest", "kk2_native")


def target_match(K):
    out = {}
    for grp, g in (("pre17", K[K.pre]), ("full", K)):
        o = dict(n=len(g), his_R_med=float(g.his.median()) if len(g) else None, his_R_q=[float(x) for x in g.his.quantile([.25, .75])] if len(g) else None)
        closest = {r: 0 for r in RULES if r not in ("kk2_native",)}
        for r in g.itertuples():
            cand = {ru: getattr(r, ru) for ru in closest if getattr(r, ru) is not None and np.isfinite(getattr(r, ru))}
            if cand:
                closest[min(cand, key=lambda ru: abs(cand[ru] - r.his))] += 1
        for ru in RULES:
            v = g[ru].astype(float)
            has = v.notna()
            err = (v[has] - g.his[has])
            match = (err.abs() <= 0.25 * g.his[has])
            o[ru] = dict(has=int(has.sum()), match=int(match.sum()), match_rate_all=float(match.sum() / len(g)) if len(g) else None,
                         med_R=float(v[has].median()) if has.any() else None, med_abs_err_R=float(err.abs().median()) if has.any() else None,
                         med_err_R=float(err.median()) if has.any() else None)
        o["closest"] = closest
        # bot rule (3R) vs kk2 rule (story, else nearest): which is nearer his target, per trade
        b = (g.R3 - g.his).abs()
        k = (g.kk2_native.astype(float) - g.his).abs()
        both = k.notna()
        o["bot3R_vs_kk2native"] = dict(n=int(both.sum()), bot_closer=int((b[both] < k[both]).sum()), kk2_closer=int((k[both] < b[both]).sum()),
                                       p=binom_p(int((b[both] < k[both]).sum()), int((b[both] != k[both]).sum())))
        out[grp] = o
    return out


# ------------------------------------------------------------------ report
def report():
    kk_inst = stage_kk2()
    bot = stage_bot()
    E = load_bias(kk_inst, bot)
    K = kevin_bias_records()
    A = score_agreement(E, K)
    a1, a1d = part1a(A)
    F = fwd_table(kk_inst)
    b1 = part1b(E, F)
    b1d = part1b_diff(E, F)
    c1 = part1c(E)
    bot_run, bot_thr = S.stage_bot()
    kk_runs = S.stage_kk2()
    p2, sel, p2d, checks = part2(kk_runs, kk_inst, bot_run, bot_thr)
    KT = kevin_targets(kk_inst, bot)
    tm = target_match(KT)
    cov = {nm: dict(days=len(d), **{c: float((d[c] != 0).mean()) for c in (*TFS, "trade")}) for nm, d in E.items()}
    js = dict(doc=__doc__, records={s: int((K.src == s).sum()) for s in ("course", "markup", "trades")}, bias_coverage=cov,
              agreement=a1, agreement_diff=a1d, predictive=b1, predictive_diff=b1d, engines_agree=c1,
              target=p2, target_selection=sel, target_diff=p2d, checks=checks, kevin_targets=tm,
              kevin_target_rows=KT.to_dict("records"))
    json.dump(js, open(os.path.join(HERE, "bias_target.json"), "w"), indent=1,
              default=lambda o: o.tolist() if hasattr(o, "tolist") else (None if o is None else str(o)))
    A.to_csv(os.path.join(CACHE, "agreement_rows.csv"), index=False)
    md = tables(js)
    open(os.path.join(HERE, "bias_target_tables.md"), "w").write(md)
    print(md)


def _ci(c, pct=False):
    if c is None or c[0] is None or not np.isfinite(c[0]):
        return ""
    return f" [{c[0]:.0%}, {c[1]:.0%}]" if pct else f" [{c[0]:+.3f}, {c[1]:+.3f}]"


def tables(js):
    L = []
    a = js["agreement"]
    L += ["## Part 1a: agreement with Kevin's stated bias (engine direction at the last daily close before his statement)", "",
          "rate = agree / records where the engine has a direction (chance 50%), [95% CI], p vs 50%; cov = share of records with a direction.", ""]
    cols = [("bot", c) for c in (*TFS, "trade", "his_tf")] + [("kk2_primary", c) for c in (*TFS, "his_tf")] + [(nm, "trade") for nm in KK2]
    for src in ("course", "markup", "trades"):
        L += [f"**{src}** (records: {js['records'][src]})", "", "| engine | bias | TRAIN | TEST | ALL |", "|---|---|---|---|---|"]
        for nm, c in cols:
            cells = []
            for sp in ("TRAIN", "TEST", "ALL"):
                x = a.get(f"{src}|{sp}|{nm}|{c}")
                if not x or not x["n"]:
                    cells.append(f"0/{x['N'] if x else 0}")
                    continue
                cells.append(f"{x['agree']}/{x['n']} = {x['rate']:.0%}{_ci(x['ci'], True)} p={x['p']:.2g} cov {x['coverage']:.0%}")
            L.append(f"| {'kk2' if (nm == 'kk2_primary' and c != 'trade') else nm} | {c} | " + " | ".join(cells) + " |")
        L.append("")
    L += ["Paired, his trades: mean of (+1 engine agrees, -1 engine opposes, 0 no direction), bot minus kk2 [95% CI, week clusters]", "",
          "| split | bias | bot | kk2 | bot - kk2 |", "|---|---|---|---|---|"]
    for k, v in js["agreement_diff"].items():
        sp, c, who = k.split("|")
        L.append(f"| {sp} | {c} ({who}) | {v['bot_net']:+.3f} | {v['kk2_net']:+.3f} | {v['diff']:+.3f}{_ci(v['ci'])} |")
    b = js["predictive"]
    L += ["", "## Part 1b: forward move in the bias direction (ATR14(D) units; close-to-close after the bias close)", "",
          "| engine | bias | days with a bias | 1d hit | 1d mean | 3d hit | 3d mean | 5d hit | 5d mean [95% CI month] | TEST 5d mean |",
          "|---|---|---|---|---|---|---|---|---|---|"]
    for nm in ("bot", "kk2_primary", "kk2_graded"):
        for c in (*TFS, "trade"):
            x1 = b.get(f"{nm}|{c}|ALL|1")
            if not x1 or "hit" not in x1:
                if x1 is not None:
                    L.append(f"| {nm} | {c} | {x1.get('n', 0)} | - | - | - | - | - | - | - |")
                continue
            x3, x5, t5 = b[f"{nm}|{c}|ALL|3"], b[f"{nm}|{c}|ALL|5"], b.get(f"{nm}|{c}|TEST|5", {})
            L.append(f"| {'kk2' if (nm == 'kk2_primary' and c != 'trade') else nm} | {c} | {x1['n']} ({x1['n'] / x1['days']:.0%}) | {x1['hit']:.1%} | {x1['mean']:+.3f}{_ci(x1['mean_ci'])} | "
                     f"{x3['hit']:.1%} | {x3['mean']:+.3f} | {x5['hit']:.1%}{_ci(x5['hit_ci'], True)} | {x5['mean']:+.3f}{_ci(x5['mean_ci'])} | "
                     + (f"{t5['mean']:+.3f}{_ci(t5['mean_ci'])}" if "mean" in t5 else "-") + " |")
    L += ["", "bot minus kk2, 5-day mean move in the bias direction [95% CI, joint month bootstrap]", "", "| bias | diff |", "|---|---|"]
    for k, v in js["predictive_diff"].items():
        L.append(f"| {k} | {v['diff']:+.3f}{_ci(v['ci'])} |")
    L += ["", "## Part 1c: how often the two engines agree (days where both have a direction)", "",
          "| bias | days | both have one | same direction | bot has one | kk2 has one |", "|---|---|---|---|---|---|"]
    for k, v in js["engines_agree"].items():
        L.append(f"| {k} | {v['days']} | {v['both']} | {v['same']:.1%} | {v['bot_has']:.0%} | {v['kk2_has']:.0%} |")
    L += ["", "## Part 2: target swap on identical entries (M15, stop-first, costs as SIDE_BY_SIDE)", "",
          "| entries | target | trades | win | gross R [95% CI] | net R [95% CI] | max DD net R | RR med | EARLY net (< 2024-12-01) | LATE net (>= 2024-12-01) |",
          "|---|---|---|---|---|---|---|---|---|---|"]
    for nm, V in js["target"].items():
        for v, s in V.items():
            x = s["ALL"]
            if x.get("n", 0) < 3:
                continue
            ch = " **(chosen on EARLY)**" if js["target_selection"].get(nm, {}).get("chosen") == v else ""
            ln = s["LATE"]
            L.append(f"| {nm} | {v}{ch} | {x['n']} | {x['win']:.1%} | {x['gross']:+.3f}{_ci(x['gross_ci'])} | {x['net']:+.3f}{_ci(x['net_ci'])} | "
                     f"{x['maxdd_net']:.1f} | {x['rr_med']:.1f} | {s['EARLY'].get('net', float('nan')):+.3f} (n={s['EARLY'].get('n', 0)}) | "
                     f"{ln.get('net', float('nan')):+.3f}{_ci(ln.get('net_ci'))} (n={ln.get('n', 0)}) |")
    L += ["", "Selection (EARLY half only) and the LATE half, reported once", "", "| entries | chosen target | EARLY net by target | LATE net of chosen [95% CI] |", "|---|---|---|---|"]
    for nm, s in js["target_selection"].items():
        L.append(f"| {nm} | {s['chosen']} | " + ", ".join(f"{k} {v:+.3f}" for k, v in s["early"].items()) +
                 f" | {s['late']['net']:+.3f}{_ci(s['late']['net_ci'])} (n={s['late']['n']}) |")
    L += ["", "| comparison | diff net R [95% CI, joint month bootstrap] |", "|---|---|"]
    for k, v in js["target_diff"].items():
        L.append(f"| {k} | {v['diff']:+.3f}{_ci(v['ci'])} |")
    L += ["", "Checks: " + ", ".join(f"{k} = {v if v is None else round(v, 4)}" for k, v in js["checks"].items()), ""]
    tm = js["kevin_targets"]
    L += ["## Kevin's targets vs the target rules", "",
          "match = rule target within 25% of his reward; err = rule R - his R (median); closest = rule nearest his target, per trade", ""]
    for grp in ("pre17", "full"):
        o = tm[grp]
        L += [f"**{grp}**: n = {o['n']}, his target median {o['his_R_med']:.1f}R (IQR {o['his_R_q'][0]:.1f}-{o['his_R_q'][1]:.1f})", "",
              "| rule | has a target | match | match / all | median R | median err R | median abs err R | closest |", "|---|---|---|---|---|---|---|---|"]
        for ru in RULES:
            x = o[ru]
            L.append(f"| {ru} | {x['has']} | {x['match']} | {x['match_rate_all']:.0%} | " +
                     (f"{x['med_R']:.1f} | {x['med_err_R']:+.1f} | {x['med_abs_err_R']:.1f}" if x["med_R"] is not None else "- | - | -") +
                     f" | {o['closest'].get(ru, '-')} |")
        v = o["bot3R_vs_kk2native"]
        L += ["", f"bot rule (3R) vs kk2 rule (story if >= min_rr, else nearest/next level >= min_rr), trades where kk2 has one: n={v['n']}, bot closer {v['bot_closer']}, "
                  f"kk2 closer {v['kk2_closer']}, p={v['p'] if v['p'] is None else round(v['p'], 3)}", ""]
    return "\n".join(L) + "\n"


if __name__ == "__main__":
    what = sys.argv[1] if len(sys.argv) > 1 else "report"
    if what == "kk2":
        stage_kk2()
    elif what == "bot":
        stage_bot()
    elif what == "report":
        report()
