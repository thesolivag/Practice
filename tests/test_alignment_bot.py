import json
import tempfile
import unittest
from pathlib import Path

import pandas as pd

from slk.alignment_bot import breakout, command, evaluate, initial, mode, record, save


class AlignmentTests(unittest.TestCase):
    def setUp(self):
        self.s = initial()
        command(self.s, "/add EURUSD, GBPAUD")

    def test_override(self):
        s = self.s
        command(s, "/mode EURUSD weekly daily")
        self.assertEqual(mode(s, "EURUSD"), "W D")
        self.assertEqual(mode(s, "GBPAUD"), "W D H4")
        command(s, "/mode D 4H")
        self.assertEqual(mode(s, "EURUSD"), "W D")
        command(s, "/mode EURUSD reset")
        self.assertEqual(mode(s, "EURUSD"), "D H4")

    def test_invalid_atomic(self):
        before = json.dumps(self.s)
        for text in ["/mode W", "/mode W D H6", "/add USDJPY BAD", "/remove GBPAUD BAD"]:
            command(self.s, text)
            self.assertEqual(json.dumps(self.s), before)

    def test_restart(self):
        command(self.s, "/pause")
        command(self.s, "/mode EURUSD W D")
        command(self.s, "/remove GBPAUD")
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)/"state"
            save(path, self.s)
            s = json.loads(path.read_text())
            self.assertEqual(s["pairs"], {"EURUSD":"W D"})
            self.assertTrue(s["paused"])
            command(s, "/resume")
            self.assertFalse(s["paused"])

    def test_changes(self):
        def update(status):
            return record(self.s, "EURUSD", (status, "details"))
        self.assertTrue(update("UP"))
        self.assertIsNone(update("UNAVAILABLE"))
        self.assertIsNone(update("UP"))
        self.assertTrue(update("MIXED"))
        self.assertIsNone(update("MIXED"))
        self.assertTrue(update("UP"))
        self.assertIn("details", command(self.s, "/check EURUSD"))
        command(self.s, "/mode EURUSD W D")
        self.assertNotIn("EURUSD", self.s["last"])

    def test_close_only(self):
        bars = pd.DataFrame(dict(open=[1,1,3,2,3,4], close=[1,3,2,3,4,1],
                                 high=[5]*6, low=[0]*6, end=range(6)))
        self.assertIsNone(breakout(bars[:4]))
        self.assertEqual(breakout(bars[:5]), ("UP",3,4))
        self.assertEqual(breakout(bars), ("DOWN",2,5))

    def test_hourly_gap(self):
        from unittest.mock import patch
        from slk.alignment_bot import scan
        h = pd.DataFrame(index=[pd.Timestamp.now(tz="UTC").floor("h")-pd.Timedelta(hours=2)],data={"close":[1]})
        with patch("slk.alignment_bot.live.prepare_candles",return_value={}), patch(
                "slk.alignment_bot.store.recent",return_value=h):
            self.assertEqual(list(scan({"EURUSD":"W D"}))[0][1][0],"UNAVAILABLE")

    def test_private_polling(self):
        from unittest.mock import patch
        from io import BytesIO
        from slk.alignment_bot import main
        sent = []
        def api(req,timeout):
            body = json.loads(req.data)
            if req.full_url.endswith("/setMyCommands"):
                self.assertEqual(body["scope"]["chat_id"],7)
                return BytesIO(b'{"result":true}')
            if req.full_url.endswith("/getUpdates"):
                if body["offset"]:
                    raise KeyboardInterrupt
                result = [dict(update_id=i,message={"chat":{"id":chat},"from":{"id":user},"text":cmd})
                          for i,(chat,user,cmd) in enumerate([(7,7,"/pause"),(8,8,"/add GBPUSD"),
                            (-9,7,"/add USDJPY"),(7,7,"/add EURUSD"),(7,7,"/mode W D")],1)]
            else:
                sent.append(body)
                result = True
            return BytesIO(json.dumps(dict(result=result)).encode())
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)/"state"
            with patch.dict("os.environ",ALIGNMENT_OWNER_ID="7",ALIGNMENT_BOT_TOKEN="mock",
                            ALIGNMENT_STATE=str(path)), patch("urllib.request.urlopen",api):
                with self.assertRaises(KeyboardInterrupt):
                    main()
            state = json.loads(path.read_text())
            self.assertEqual(state["pairs"],{"EURUSD":None})
            self.assertEqual(state["mode"],"W D")
            self.assertEqual([x["chat_id"] for x in sent],[7,7,7])

    def test_gap_requires_weekend_and_reversal(self):
        times = pd.to_datetime(["2026-10-02 17:00","2026-10-04 21:00",
                                "2026-10-05 01:00","2026-10-05 05:00"],utc=True)
        bars = pd.DataFrame(dict(start=times,end=times+pd.Timedelta(hours=4),
                                 open=[5,1,2,4],close=[4,2,4,1]))
        self.assertEqual(breakout(bars)[:2],("DOWN",2))
        self.assertIsNone(breakout(bars.iloc[:3]))
        bars.loc[0,"end"] = times[1]
        self.assertIsNone(breakout(bars))

    def test_tied_breaks_are_consumed(self):
        # An old high at 9 and a recent high at 7 break on the same close.
        closes = [4,9]+[5]*21+[7,5,10,11]
        bars = pd.DataFrame(dict(open=[4]+closes[:-1],close=closes,end=range(len(closes))))
        self.assertEqual(breakout(bars),("UP",7,25))
        # If both are recent, keep the outer high.
        self.assertEqual(breakout(bars.iloc[[0,1,2,23,24,25,26]]),("UP",9,25))

    def test_button_flow(self):
        from slk.alignment_bot import panel, AVAILABLE
        s = initial()
        def tap(action):
            text, markup, refresh = panel(s,action)
            buttons = {b["callback_data"] for r in markup["inline_keyboard"] for b in r}
            self.assertTrue(all(0<len(x.encode())<=64 for x in buttons))
            self.assertLess(len(text),4096)
            return buttons
        self.assertIn("catalog",tap("home"))
        self.assertIn("add EURUSD",tap("catalog"))
        self.assertIn("modes EURUSD",tap("add EURUSD"))
        tap("add GBPUSD")
        self.assertIn("set EURUSD W D",tap("modes EURUSD"))
        tap("set EURUSD W D")
        tap("set * D H4")
        self.assertEqual(mode(s,"EURUSD"),"W D")
        self.assertEqual(mode(s,"GBPUSD"),"D H4")
        tap("set EURUSD RESET")
        self.assertEqual(mode(s,"EURUSD"),"D H4")
        self.assertIn("remove EURUSD",tap("confirm EURUSD"))
        self.assertIn("EURUSD",s["pairs"])
        tap("remove EURUSD")
        self.assertNotIn("EURUSD",s["pairs"])
        self.assertIn("resume",tap("pause"))
        self.assertTrue(panel(s,"scan")[2])
        self.assertIn("pause",tap("resume"))
        for p in AVAILABLE:
            tap("add "+p)
        self.assertIn("pair EURUSD",tap("pairs"))

    def test_callback_polling(self):
        from unittest.mock import patch
        from io import BytesIO
        from slk.alignment_bot import main
        edits,acks=[],[]
        def api(req,timeout):
            body=json.loads(req.data)
            method=req.full_url.split("/")[-1]
            result=True
            if method=="getUpdates":
                self.assertIn("callback_query",body["allowed_updates"])
                if body["offset"]:
                    raise KeyboardInterrupt
                result=[dict(update_id=i,callback_query=dict(id=str(i),data=data,
                    message=dict(chat=dict(id=7),message_id=45),**{"from":{"id":user}}))
                    for i,(user,data) in enumerate([(7,"pause"),(8,"add GBPUSD"),(7,"add EURUSD")],1)]
            elif method=="editMessageText":
                edits.append(body)
            elif method=="answerCallbackQuery":
                acks.append(body)
            return BytesIO(json.dumps(dict(result=result)).encode())
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"state"
            with patch.dict("os.environ",ALIGNMENT_OWNER_ID="7",ALIGNMENT_BOT_TOKEN="mock",
                            ALIGNMENT_STATE=str(path)),patch("urllib.request.urlopen",api):
                with self.assertRaises(KeyboardInterrupt):
                    main()
            self.assertEqual([x["message_id"] for x in edits],[45,45])
            self.assertEqual(len(acks),3)
            self.assertEqual(json.loads(path.read_text())["pairs"],{"EURUSD":None})
