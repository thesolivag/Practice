"""H4 (+H1 zoom) charts of KK paper entries. Usage: python plot.py export.json audit.json bars_dir out_dir id..."""
import json, sys
import pandas as pd, matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt

def ohlc(df, rule):
    return df.resample(rule, offset="22h" if rule != "1h" else None).agg(
        {"open": "first", "high": "max", "low": "min", "close": "last"}).dropna() if rule != "1h" else \
        df.resample("1h").agg({"open": "first", "high": "max", "low": "min", "close": "last"}).dropna()

def candles(ax, d, w):
    for t, r in d.iterrows():
        c = "#2a9d8f" if r.close >= r.open else "#e76f51"
        ax.vlines(t, r.low, r.high, color=c, lw=0.8)
        ax.add_patch(plt.Rectangle((matplotlib.dates.date2num(t) - w / 2, min(r.open, r.close)), w,
                                   max(abs(r.close - r.open), 1e-9), color=c))

def main(exp, aud, bars, out, *ids):
    d = json.load(open(exp)); A = {r["id"]: r for r in json.load(open(aud))}; B = {b["id"]: b for b in d["bias"]}
    E = {e["id"]: e for e in d["entries"]}
    for i in map(int, ids):
        e, a, b = E[i], A[i], B.get(E[i]["bias_id"], {})
        df = pd.read_csv(f"{bars}/{e['pair']}_M15_paper.csv.gz"); df["time"] = pd.to_datetime(df.time, utc=True)
        df = df.set_index("time")
        c = pd.Timestamp(e["created_at"], tz="UTC")
        fig, axs = plt.subplots(1, 2, figsize=(16, 6.5), gridspec_kw={"width_ratios": [3, 2]})
        for ax, rule, back, fwd, w in ((axs[0], "4h", 14, 4, 0.12), (axs[1], "1h", 2.5, 1.5, 0.03)):
            seg = ohlc(df[(df.index >= c - pd.Timedelta(days=back)) & (df.index < c + pd.Timedelta(days=fwd))], rule)
            candles(ax, seg, w)
            lines = [("entry", e["entry"], "blue", "-"), ("stop", e["stop"], "red", "-"), ("3R target", e["tp2"], "green", "-"),
                     ("story target", b.get("target"), "green", ":"), (f"{b.get('story')} level ({b.get('level_kind')})", b.get("level"), "purple", "--")]
            lo, hi = seg.low.min(), seg.high.max()
            for name, v, col, ls in lines:
                if v is None: continue
                ax.axhline(v, color=col, ls=ls, lw=1.1, label=f"{name} {v:g}")
            ax.axvline(c, color="black", ls="--", lw=1, label="order created")
            for tkey, col in (("confirm_time", "purple"), ("tap_time", "orange")):
                if b.get(tkey): ax.axvline(pd.Timestamp(b[tkey], tz="UTC"), color=col, ls=":", lw=1, label=tkey)
            f = (a.get("live_10d") or {}).get("fill") or e.get("filled_at")
            if f: ax.axvline(pd.Timestamp(f).tz_convert("UTC") if pd.Timestamp(f).tz else pd.Timestamp(f, tz="UTC"), color="blue", ls=":", lw=1, label="fill")
            pad = (hi - lo) * 0.08
            ax.set_ylim(min(lo, e["stop"]) - pad if abs(e["stop"] - lo) < 3 * (hi - lo) else lo - pad,
                        max(hi, e["entry"]) + pad if abs(e["entry"] - hi) < 3 * (hi - lo) else hi + pad)
            ax.set_title(f"{rule.upper()} view"); ax.tick_params(axis="x", labelsize=7)
        axs[0].legend(fontsize=7, loc="best")
        fig.suptitle(f"#{i} {e['pair']} {e['side']} {e['model']} {e['tf']} | {b.get('story')} story {b.get('rule')} {b.get('chain')} "
                     f"| stop {a['stop_pips']} pips | bot: {e['status']} {e['result_r']} | created {e['created_at'][:16]} UTC", fontsize=10)
        fig.tight_layout(); fig.savefig(f"{out}/paper_{i}_{e['pair']}.png", dpi=110); plt.close(fig)

if __name__ == "__main__":
    main(*sys.argv[1:])
