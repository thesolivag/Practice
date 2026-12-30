"""IC Markets cTrader execution for the Drake model (HIS method: recovery sizing, stop at the first win).

What it does each minute, per enabled account, from the broker's own records (restart-safe):
  * day state: our filled positions today (orders labelled DRAKE), their net results, attempts used
  * no open trade, no win yet, attempts < 4, inside the window, not over the daily loss limit
      -> keep one LIMIT order per side at the nearest armed 50% leg (entry, SL = leg start, TP 1:1),
         sized so a win recovers today's losses + 1 unit (cost-aware), capped at maxlot
  * a trade is open -> cancel the other pending order; SL/TP live on IC's server
  * 17:00 chart (16:00 UTC) -> cancel pendings, close an open trade at market
Accounts live in the DB settings key `drake_accounts` (not in the public repo). Live accounts trade only after
`/account live NAME CONFIRM`. Needs the cTrader client from the claude-kevin-king branch on PYTHONPATH.
The model session also gates entries: no catch-up orders for an already-filled paper setup,
and its first win ends new entries for the day. Recovery sizing uses broker losses only.
"""
from __future__ import annotations

import json
import time
from datetime import datetime, timezone

import pandas as pd

LABEL = "DRAKE"
SYMBOL = "XAUUSD"
CONTRACT = 100.0        # oz per lot
COMM_PER_LOT = 7.0      # IC raw spread round-trip commission, USD per lot (approx.)
MAX_ATT = 4
KEY = "drake_accounts"
HELP = ("Accounts (IC Markets cTrader):\n"
        "/account_list\n/account_add NAME LOGIN demo|live\n/account_test NAME   (place + delete a far order)\n"
        "/account_pause NAME   /account_resume NAME\n/account_risk NAME USD   (1 unit; default = /risk)\n"
        "/account_live NAME CONFIRM   (allow a live account to trade)\n/account_remove NAME\n"
        "/maxlot NAME LOTS   /daylimit NAME USD\n(\"/account add ...\" with a space works too)")


def lots_for(loss_usd, unit_usd, dist, maxlot):
    """Lots so that a 1:1 win (dist points) pays back today's losses + 1 unit after commission."""
    per_lot = dist * CONTRACT - COMM_PER_LOT
    if per_lot <= 0:
        return 0.0, "stop too small for costs"
    raw = (loss_usd + unit_usd) / per_lot
    lots = max(0.01, round(raw, 2))
    note = ""
    if raw < 0.005:
        note = "minimum lot, ABOVE your risk"
    if maxlot and lots > maxlot:
        lots, note = maxlot, f"capped at maxlot {maxlot:g}"
    return lots, note


class Executor:
    def __init__(self, send, settings=None, photo=None):
        from ctrader import tokens
        self.send = send
        self.photo = photo         # photo(png_bytes, caption) -> bool; trade charts on fill and close
        self.settings = settings or tokens.default_settings()
        self.clients = {}          # name -> CTraderClient
        self.seen = {}             # name -> {"orders": {side: entry}, "pos": [ids], "closed": [ids]}; bind() to persist

    # ------------------------------------------------------------ registry
    def accounts(self):
        try:
            return json.loads(self.settings.get(KEY) or "{}")
        except ValueError:
            return {}

    def _save(self, acc):
        self.settings.set(KEY, json.dumps(acc))

    @staticmethod
    def _pick(acc, question, prefix):
        """Reply with one button per account; tapping it sends '<prefix> NAME'."""
        if not acc:
            return "No accounts yet. Add one: /account_add demo1 10146800 demo"
        return question, [[(n, f"{prefix} {n}")] for n in acc]

    def command(self, text, default_risk):
        """Telegram command -> reply text, (text, buttons), or None if not ours."""
        p = text.split()
        if p and p[0].lower().split("@")[0].startswith("/account_"):  # menu form: /account_add x -> /account add x
            p = ["/account", p[0].lower().split("@")[0][len("/account_"):]] + p[1:]
        cmd = p[0].lower().split("@")[0] if p else ""
        if cmd not in ("/account", "/accounts", "/maxlot", "/daylimit"):
            return None
        acc = self.accounts()
        if cmd == "/accounts" or (cmd == "/account" and (len(p) == 1 or p[1].lower() == "list")):
            if not acc:
                return "No accounts yet.\n\n" + HELP
            rows = []
            for n, a in acc.items():
                st = "ON" if a.get("on") else "paused"
                live = (" LIVE" + ("" if a.get("live_ok") else " (blocked: needs /account live " + n + " CONFIRM)")
                        if a["env"] == "live" else " demo")
                rows.append(f"{n}: login {a['login']}{live}, {st}, unit ${a.get('risk') or default_risk or '-'}, "
                            f"maxlot {a.get('maxlot', 1.0):g}, daylimit {('$' + str(a['daylimit'])) if a.get('daylimit') else 'none'}")
            return "\n".join(rows)
        if cmd in ("/maxlot", "/daylimit"):
            if len(p) == 2 and p[1] in acc:
                a = acc[p[1]]
                cur = f"{a.get('maxlot', 1.0):g} lot" if cmd == "/maxlot" else (f"${a['daylimit']:g}" if a.get("daylimit") else "none")
                ex = "0.5" if cmd == "/maxlot" else "200"
                return f"{p[1]}: {cmd[1:]} now {cur}.\nTo change, type: {cmd} {p[1]} {ex}"
            if len(p) != 3 or p[1] not in acc:
                return self._pick(acc, f"{cmd} for which account?", cmd)
            try:
                v = float(p[2])
            except ValueError:
                return "Value must be a number."
            if v <= 0 or (cmd == "/maxlot" and v > 50):
                return "Value out of range."
            acc[p[1]]["maxlot" if cmd == "/maxlot" else "daylimit"] = v
            self._save(acc)
            return f"{p[1]}: {cmd[1:]} set to {v:g}"
        sub = p[1].lower()
        if sub == "add":
            if len(p) != 5 or not p[3].isdigit() or p[4].lower() not in ("demo", "live"):
                return "Use: /account add NAME LOGIN demo|live   e.g. /account add demo1 10146800 demo"
            name = p[2][:20]
            acc[name] = dict(login=int(p[3]), env=p[4].lower(), on=True, live_ok=False, risk=None, maxlot=1.0, daylimit=None)
            self._save(acc)
            extra = ("\nLive accounts stay blocked until: /account live " + name + " CONFIRM") if p[4].lower() == "live" else ""
            return f"Added {name} (login {p[3]}, {p[4].lower()}). It trades from the next minute in a session.{extra}"
        if sub not in ("remove", "pause", "resume", "risk", "live", "test"):
            return HELP
        if len(p) < 3 or p[2] not in acc:
            bad = f"No account named '{p[2]}'. " if len(p) >= 3 else ""
            return self._pick(acc, f"{bad}{sub.capitalize()} which account?", "/account " + sub)
        name, a = p[2], acc[p[2]]
        if sub == "remove":
            if len(p) < 4 or p[3].upper() != "YES":
                return f"Remove {name} (login {a['login']})?", [[(f"Yes, remove {name}", f"/account remove {name} YES")]]
            acc.pop(name); self._save(acc)
            return f"Removed {name}. Its open orders/trades on IC are NOT touched; delete them in cTrader if needed."
        if sub in ("pause", "resume"):
            a["on"] = sub == "resume"; self._save(acc)
            return f"{name}: {'trading ON' if a['on'] else 'paused (pending orders are deleted next minute; an open trade keeps its SL/TP)'}"
        if sub == "risk":
            try:
                a["risk"] = float(p[3]); self._save(acc)
                return f"{name}: 1 unit = ${a['risk']:g}"
            except IndexError:
                cur = a.get("risk") or default_risk
                return f"{name}: 1 unit = {'$%g' % cur if cur else 'not set'}" + \
                       (" (default /risk)" if not a.get("risk") and cur else "") + f".\nTo change, type: /account_risk {name} 20"
            except ValueError:
                return f"Use: /account_risk {name} 20"
        if sub == "live":
            if a["env"] != "live":
                return f"{name} is a demo account."
            if len(p) < 4 or p[3] != "CONFIRM":
                return f"This lets {name} trade REAL money. Send exactly: /account live {name} CONFIRM"
            a["live_ok"] = True; self._save(acc)
            return f"{name}: LIVE trading allowed. /account pause {name} stops it."
        if sub == "test":
            return self.test_order(name, a)
        return HELP

    # ------------------------------------------------------------ broker
    def client(self, name, a):
        c = self.clients.get(name)
        if c is not None:
            return c
        from ctrader import CTraderClient
        c = CTraderClient(env=a["env"], account_id=str(a["login"]), settings=self.settings)
        c.connect(); c.app_auth(); c.account_auth()
        self.clients[name] = c
        return c

    def drop(self, name):
        c = self.clients.pop(name, None)
        if c is not None:
            try:
                c.close()
            except Exception:
                pass

    def close_all(self):
        for n in list(self.clients):
            self.drop(n)

    def m1(self, start_s, end_s):
        """M1 bars from the first enabled account's connection (IC prices, the backtest's source)."""
        acc = {n: a for n, a in self.accounts().items() if a.get("on")}
        if not acc:
            return None
        n, a = next(iter(acc.items()))
        try:
            rows = self.client(n, a).trendbar_rows(SYMBOL, "M1", start_s, end_s)
        except Exception:
            self.drop(n)
            raise
        cut = int(time.time()) // 60 * 60  # drop the forming bar
        rows = [r for r in rows if r[0] < cut]
        df = pd.DataFrame([r[:5] for r in rows], columns=["t", "open", "high", "low", "close"])
        df["time"] = pd.to_datetime(df.t, unit="s")
        return df[["time", "open", "high", "low", "close"]]

    def _history(self, c, start_ms, end_ms):
        """Our positions since start: {position_id: dict(side, open_t, net, closed, close_t)}."""
        from ctrader.framing import oa, model
        order_result = c.request(oa.ProtoOAOrderListReq(ctidTraderAccountId=c.account_id, fromTimestamp=start_ms,
                                                  toTimestamp=end_ms))
        if getattr(order_result,'hasMore',False):raise RuntimeError('Incomplete broker order history')
        orders = order_result.order
        ours = {o.positionId for o in orders if o.tradeData.label == LABEL and o.positionId}
        protection = {}
        for order in orders:
            if order.tradeData.label == LABEL and order.positionId:
                previous = protection.get(order.positionId, (None, None))
                protection[order.positionId] = (order.stopLoss if order.HasField("stopLoss") else previous[0],
                                                order.takeProfit if order.HasField("takeProfit") else previous[1])
        if not ours:
            return {}
        deal_result = c.request(oa.ProtoOADealListReq(ctidTraderAccountId=c.account_id, fromTimestamp=start_ms,
                                                toTimestamp=end_ms, maxRows=1000))
        if getattr(deal_result,'hasMore',False):raise RuntimeError('Incomplete broker deal history')
        deals = deal_result.deal
        out = {}
        for dl in sorted(deals, key=lambda x: x.executionTimestamp):
            if dl.positionId not in ours or model.ProtoOADealStatus.Name(dl.dealStatus) not in ("FILLED", "PARTIALLY_FILLED"):
                continue
            md = 10 ** (dl.moneyDigits or 2)
            p = out.setdefault(dl.positionId, dict(side=model.ProtoOATradeSide.Name(dl.tradeSide), open_t=dl.executionTimestamp,
                                                   net=0.0, closed=False, close_t=None, entry=dl.executionPrice,
                                                   sl=protection.get(dl.positionId, (None, None))[0],
                                                   tp=protection.get(dl.positionId, (None, None))[1]))
            p["net"] += dl.commission / md
            if dl.HasField("closePositionDetail"):
                cd = dl.closePositionDetail
                cmd_ = 10 ** (cd.moneyDigits or dl.moneyDigits or 2)
                p["net"] += (cd.grossProfit + cd.swap) / cmd_
                p["closed"], p["close_t"], p["exit"] = True, dl.executionTimestamp, dl.executionPrice
        return out

    def _report(self, txt, D, side, entry, sl, tp, t_fill, t_close, exit_px, title, pending=False):
        """Send the message as a chart caption; plain text if there is no chart (no SL/TP known, no bars, error)."""
        png = None
        if self.photo is not None and sl and tp and D is not None:
            try:
                import chart
                png = chart.trade_png(D, side, entry, sl, tp, t_fill, t_close, exit_px, title=title, pending=pending,
                                      subtitle="Times: chart clock (UTC+1). Box: green = TP zone, red = SL zone."
                                      + (" Dashed = pending limit order." if pending else ""))
            except Exception as e:
                print(f"chart failed: {type(e).__name__}: {e}", flush=True)
        delivered = False
        if png is not None:
            try:
                delivered = bool(self.photo(png, txt))
            except Exception as exc:
                print(f"broker chart delivery failed: {type(exc).__name__}", flush=True)
        if not delivered:
            self.send(txt)

    def test_order(self, name, a):
        try:
            c = self.client(name, a)
            bid, ask = c.get_spot(SYMBOL)
            px = round(bid * 0.8, 2)
            cid = f"drktest-{a['login']}-{int(time.time())}"
            r = c.place_limit_order(SYMBOL, "BUY", 100, px, stop_loss=px - 5, take_profit=px + 5, client_order_id=cid,
                                    label=LABEL, allow_live=bool(a["env"] == "live" and a.get("live_ok")))
            c.cancel_order(r["order_id"], allow_live=bool(a["env"] == "live" and a.get("live_ok")))
            return (f"{name}: TEST OK. Placed BUY LIMIT 0.01 at {px:.2f} (far below price {bid:.2f}) and deleted it "
                    f"(order {r['order_id']}). The account accepts orders.")
        except Exception as e:
            self.drop(name)
            return f"{name}: TEST FAILED: {type(e).__name__}: {str(e)[:200]}"

    def bind(self, store):
        """Persist what was already reported (in the bot's state) so a session restart does not repeat it."""
        self.seen = store

    # ------------------------------------------------------------ the minute step
    def step(self, D, d, now_t, setups_fn, default_risk, chart_off, entries_allowed=True,
             model_stop=None, model_open=None, model_attempt=None):
        """setups_fn(D, d, now_t, first: bool) -> list of dict(side, entry, sl, tp) (nearest per side)."""
        for name, a in self.accounts().items():
            try:
                self._step_one(name, a, D, d, now_t, setups_fn, default_risk, chart_off, entries_allowed,
                               model_stop,model_open,model_attempt)
            except Exception as e:
                permission = "TRADE permission required" in str(e) or "read-only" in str(e)
                code = "TRADE_PERMISSION_REQUIRED" if permission else type(e).__name__
                print(f"[{name}] step error: {code}", flush=True)
                mem = self.seen.setdefault(name, {})
                previous = mem.get("execution_error", {})
                now = time.time()
                if previous.get("code") != code or now - previous.get("at", 0) >= 1800:
                    text = (f"{name} | cTrader execution blocked: {code}.\n"
                            "No broker trade confirmed for this failed execution. Paper trading is disabled.")
                    if permission:
                        text += "\nReauthorize the cTrader application with trading permission (scope=trading). " \
                                "Refreshing a read-only token cannot grant trading permission."
                    if self.send(text) is not False:
                        mem["execution_error"] = {"code": code, "at": now}
                self.drop(name)

    def _step_one(self, name, a, D, d, now_t, setups_fn, default_risk, chart_off, entries_allowed=True,
                  model_stop=None, model_open=None, model_attempt=None):
        allow_live = bool(a["env"] == "live" and a.get("live_ok"))
        if a["env"] == "live" and not allow_live:
            return
        c = self.client(name, a)
        base = d * 1440
        day0_ms = (base - chart_off) * 60 * 1000
        now_ms = int(time.time() * 1000)
        pos = [p for p in c.get_positions() if p["label"] == LABEL]
        orders = [o for o in c.get_orders() if o["label"] == LABEL and o["type"] == "LIMIT"]
        mem = self.seen.setdefault(name, {})
        tag = f"{name} ({'LIVE' if a['env'] == 'live' else 'demo'})"
        known_stop = model_stop or (mem.get('day_stop',{}).get('reason')
                                   if mem.get('day_stop',{}).get('day')==d else None)
        # A saved stop remains actionable even if the next history request fails.
        if known_stop:
            for order in orders:
                c.cancel_order(order['order_id'],allow_live=allow_live)
                mem.setdefault('orders',{}).pop(order['side'],None)
                self.send(f"{tag} | DELETED {order['side']} LIMIT {order['limit_price']:.2f} ({known_stop})")
            orders=[]
        hist = self._history(c, day0_ms, now_ms)
        closed = sorted([h for h in hist.values() if h["closed"]], key=lambda h: h["close_t"])
        attempts = len(hist) if hist else len(pos)
        loss = sum(-h["net"] for h in closed if h["net"] <= 0)
        won = any(h["net"] > 0 for h in closed)
        unit = a.get("risk") or default_risk
        if won:mem['day_stop']={'day':d,'reason':'won'}
        broker_day_stop=mem.get('day_stop',{})
        mem.setdefault("orders", {}); mem.setdefault("pos", []); mem.setdefault("closed", [])
        mem["pos"], mem["closed"] = mem["pos"][-50:], mem["closed"][-50:]

        # report fills and closes (with a 3-minute chart when possible)
        sltp = mem.setdefault("sltp", {})
        for k in list(sltp)[:-30]:
            sltp.pop(k)
        cm = lambda ms: int(ms // 60000) + chart_off  # epoch ms -> chart minute
        for p in pos:
            if p["position_id"] not in mem["pos"]:
                mem["pos"].append(p["position_id"])
                mem["orders"] = {}
                sltp[str(p["position_id"])] = [p["stop_loss"], p["take_profit"], p["volume"] / 10000, attempts]
                txt = (f"{tag} | FILLED {p['side']} {p['volume'] / 10000:.2f} lot at {p['price']:.2f}\n"
                       f"SL {p['stop_loss'] or 0:.2f}  TP {p['take_profit'] or 0:.2f}  (attempt {attempts})\n"
                       f"cTrader position {p['position_id']}")
                self._report(txt, D, 1 if p["side"] == "BUY" else -1, p["price"], p["stop_loss"], p["take_profit"],
                             cm(p["open_time"]), None, None,
                             f"XAUUSD 3m | {tag} | {p['side']} {p['volume'] / 10000:.2f} lot | attempt {attempts} | FILLED")
        for pid, h in hist.items():
            if h["closed"] and pid not in mem["closed"]:
                mem["closed"].append(pid)
                txt = (f"{tag} | CLOSED {h['side']} from {h['entry']:.2f} at {h.get('exit', 0):.2f}: "
                       f"{'WIN' if h['net'] > 0 else 'LOSS'} ${h['net']:+.2f}\n"
                       f"cTrader position {pid}\nToday: {len(closed)} closed, ${sum(x['net'] for x in closed):+.2f}"
                       + ("  -> done for the day (first win)." if h["net"] > 0 else ""))
                sl_, tp_, lots_, att_ = (sltp.get(str(pid)) or [h.get("sl"), h.get("tp"), None, None])
                self._report(txt, D, 1 if h["side"] == "BUY" else -1, h["entry"], sl_, tp_, cm(h["open_t"]),
                             cm(h["close_t"]), h.get("exit"),
                             f"XAUUSD 3m | {tag} | {h['side']}" + (f" {lots_:.2f} lot" if lots_ else "")
                             + (f" | attempt {att_}" if att_ else "")
                             + f" | {'WIN' if h['net'] > 0 else 'LOSS'} ${h['net']:+.2f}")

        day_over = now_t >= base + 17 * 60
        stop_reason = None
        if not a.get("on"):
            stop_reason = "paused"
        elif day_over:
            stop_reason = "day end"
        elif won or broker_day_stop.get('day')==d:
            stop_reason = "won"
        elif model_stop:
            stop_reason = model_stop
        elif attempts >= MAX_ATT:
            stop_reason = "4 attempts used"
        elif a.get("daylimit") and loss >= a["daylimit"]:
            stop_reason = f"daily loss limit ${a['daylimit']:g} reached"
        elif not unit:
            stop_reason = "no risk set (/risk N)"
        elif not entries_allowed:
            stop_reason = "IC feed unavailable or stale"

        if day_over:
            for p in pos:
                c.close_position(p["position_id"], allow_live=allow_live)
                self.send(f"{tag} | 17:00 chart: closed {p['side']} at market (day end).")
        want = {}
        if stop_reason is None and not pos and model_open is None:
            for s in setups_fn(D, d, now_t, first=attempts == 0):
                lots, note = lots_for(loss, unit, abs(s["entry"] - s["sl"]), a.get("maxlot", 1.0))
                if lots > 0:
                    want["BUY" if s["side"] == 1 else "SELL"] = dict(s, lots=lots, note=note)
        # reconcile pending orders: keep exact matches, cancel the rest, place what is missing
        keep = set()
        for o in orders:
            if stop_reason is None and not pos and model_open is not None:
                side='BUY' if model_open['side']==1 else 'SELL'
                if o['side']==side and abs(o['limit_price']-model_open['entry'])<.015 and abs((o['stop_loss'] or 0)-model_open['sl'])<.015 and abs((o['take_profit'] or 0)-model_open['tp'])<.015:
                    keep.add(o['side']);continue
            w = want.get(o["side"])
            if w and abs(o["limit_price"] - w["entry"]) < 0.015 and abs((o["stop_loss"] or 0) - w["sl"]) < 0.015 \
                    and o["volume"] == int(round(w["lots"] * 10000)):
                keep.add(o["side"]); continue
            c.cancel_order(o["order_id"], allow_live=allow_live)
            if not w:
                mem["orders"].pop(o["side"], None)
                why = "a trade is open" if pos else (stop_reason or ('model trade is already open' if model_open else "setup no longer valid"))
                self.send(f"{tag} | DELETED {o['side']} LIMIT {o['limit_price']:.2f} ({why})")
        exp = (base - chart_off + 17 * 60) * 60  # epoch s of 17:00 chart
        for side, w in want.items():
            if side in keep:
                continue
            cid = f"drk{a['login']}-{RPday(base)}-{side[0]}-{w['entry']:.2f}-{w['lots']:.2f}"[:50]
            r = c.place_limit_order(SYMBOL, side, int(round(w["lots"] * 10000)), w["entry"], stop_loss=w["sl"],
                                    take_profit=w["tp"], client_order_id=cid, label=LABEL, allow_live=allow_live,
                                    max_volume=int(round(a.get("maxlot", 1.0) * 10000)), expiry=exp)
            mem.pop("execution_error", None)
            moved = mem["orders"].get(side)
            mem["orders"][side] = w["entry"]
            if moved and abs(moved - w["entry"]) < 0.5:
                mem["orders"][side] = moved  # small shift: order moved silently, no Telegram spam
                continue
            txt = (f"{tag} | {'MOVED' if moved else 'PLACED'} {side} LIMIT {w['lots']:.2f} lot at {w['entry']:.2f}\n"
                   f"SL {w['sl']:.2f}  TP {w['tp']:.2f}  attempt {attempts + 1}/4\ncTrader order {r.get('order_id')}"
                   + (f"\nModel attempt {model_attempt}/4 · broker attempt {attempts + 1}/4" if model_attempt else '')
                   + (f"  (recovering ${loss:.2f})" if loss else "") + (f"\n{w['note']}" if w["note"] else "")
                   + (f"\nstatus {r.get('status')}" if r.get("status") not in ("PENDING",) else ""))
            if moved:
                self.send(txt)
            else:  # new order: chart of the pending position box
                self._report(txt, D, 1 if side == "BUY" else -1, w["entry"], w["sl"], w["tp"], now_t, None, None,
                             f"XAUUSD 3m | {tag} | {side} LIMIT {w['lots']:.2f} lot | attempt {attempts + 1}/4 | PLACED",
                             pending=True)


def RPday(base_min):
    return datetime.fromtimestamp(base_min * 60, timezone.utc).strftime("%m%d")
