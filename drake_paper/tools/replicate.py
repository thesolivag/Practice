#!/usr/bin/env python3
"""Reverse-engineer DakeTradesFX's real trades from his screenshots, then backtest and improve.

Usage:
  python tools/replicate.py clean      # step 1: findings/his_trades_clean.csv (+ alignment to M1)
  python tools/replicate.py context    # step 2: market context per aligned trade -> findings/replica_context.csv
  python tools/replicate.py charts     # step 2: PNG charts -> findings/replica_charts/
  python tools/replicate.py induce     # step 3: candidate rules scored by replication recall/precision
  python tools/replicate.py backtest   # step 4: replica over all 18 months (flat + his sizing)
  python tools/replicate.py improve    # step 5: variants chosen on TRAIN, frozen winner run ONCE on TEST
  python tools/replicate.py all

Conventions: candles are IC Markets M1 bid, UTC bar-open. His chart clock = UTC+1 fixed. Internally all
minutes are CHART minutes (UTC+1), as in tools/research.py (whose Data loader is reused). Gold price
tolerance vs his feed: 1.5 pts. Costs: 0.25 pts round trip on gold.
"""
from __future__ import annotations

import math
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import research as R  # noqa: E402

ROOT = R.ROOT
FIND = os.path.join(ROOT, "findings")
TOL = {"XAUUSD": 1.5, "GBPUSD": 0.0003}
COST = 0.25

# --------------------------------------------------------------------------------------------
# Step 1: curated list of HIS trades (hand-transcribed from findings/screens_*_trades.csv + .md)
# t = time hint in UTC "YYYY-MM-DD HH:MM"; kind:
#   entry  = he states/draws the entry time (chart box, signal call, MT5 open)   -> match entry time
#   close  = MT5 history close time                                               -> match exit time
#   window = only a time window is known (t = start, t2 = end)                    -> entry+exit inside
#   day    = only the date                                                         -> anywhere that day
# dir +1 long / -1 short. sl/tp blank if not shown. exit = realised exit price if known.
# outcome: win / loss / win_early (manual close in profit) / be / ? ; acct = which of his accounts.
# --------------------------------------------------------------------------------------------
H = [
    # id, sym, dir, entry, sl, tp, exit, outcome, t, kind, t2, acct, photo, note
    ("J01", "XAUUSD", -1, 4558.390, None, None, 4554.767, "win", "2026-05-25 08:28", "close", None, "Exness z", "14", ""),
    ("J02", "XAUUSD", -1, 4529.403, None, None, 4535.304, "loss", "2026-05-26 06:25", "close", None, "Exness z", "14", ""),
    ("J03", "XAUUSD", -1, 4525.620, None, None, 4518.893, "win", "2026-05-26 09:15", "close", None, "Exness z", "14", "re-entry same dir after loss"),
    ("J04", "XAUUSD", -1, 4431.753, None, None, 4401.610, "win", "2026-05-28 02:12", "close", None, "Exness z", "14", "30pt"),
    ("J05", "XAUUSD", -1, 4510.85, None, None, 4521.492, "loss", "2026-06-01 08:19", "close", None, "Atlas 200k", "3", ""),
    ("J06", "XAUUSD", -1, 4521.97, None, None, 4510.29, "win", "2026-06-01 09:21", "close", None, "Atlas 200k", "3", "re-entry after loss"),
    ("J07", "XAUUSD", -1, 4521.82, None, None, 4490.30, "win", "2026-06-01 16:11", "close", None, "Atlas 200k", "3", "held ~7h"),
    ("J08", "XAUUSD", -1, 4508.60, None, None, 4490.34, "win", "2026-06-01 16:11", "close", None, "Atlas 200k", "3", "pyramid add"),
    ("J09", "XAUUSD", -1, 4498.00, None, None, 4490.34, "win", "2026-06-01 16:11", "close", None, "Atlas 200k", "3", "pyramid add"),
    ("J10", "XAUUSD", -1, 4517.29, None, None, 4506.39, "win", "2026-06-01 06:22", "close", None, "Maven 100k", "1;4", "TP hit"),
    ("J11", "XAUUSD", 1, 4532.94, None, None, 4527.67, "loss", "2026-06-02 11:48", "close", None, "50k acct", "15", "account owner uncertain"),
    ("J12", "XAUUSD", 1, 4528.56, None, None, 4515.86, "loss", "2026-06-02 15:54", "close", None, "50k acct", "15", ""),
    ("J13", "XAUUSD", -1, 4523.26, None, None, 4511.35, "win", "2026-06-02 16:22", "close", None, "50k acct", "15", "flip after 2 buy losses"),
    ("J14", "XAUUSD", -1, 4468.257, None, 4456.789, 4456.789, "win", "2026-06-03 06:45", "close", None, "Exness z", "9;14", "TP line"),
    ("J15", "XAUUSD", -1, 4450.765, None, None, 4424.584, "win", "2026-06-03 22:16", "close", None, "Exness z", "14", "3rd position that day"),
    ("J16", "XAUUSD", 1, 4471.221, 4457.700, 4483.769, 4483.769, "win", "2026-06-04 11:26", "close", None, "Exness z", "13;14", "M15"),
    ("J17", "XAUUSD", -1, 4303.530, None, 4280.96, 4280.960, "win", "2026-06-08 09:29", "close", None, "Exness z", "18;19", "TV 5m box"),
    ("J18", "XAUUSD", 1, 4334.252, None, None, 4348.957, "win", "2026-06-09 13:48", "close", None, "Exness z", "20;22", ""),
    ("J19", "XAUUSD", -1, 4168.152, 4180.19, 4156.62, 4156.625, "win", "2026-06-10 11:05", "close", None, "Exness z", "22", "counter-trend call"),
    ("J20", "XAUUSD", -1, 4075.986, 4097.28, 4058.50, 4058.505, "win", "2026-06-11 14:10", "close", None, "Exness z", "27;30", ""),
    ("J21", "XAUUSD", -1, 4305.990, None, None, 4309.470, "loss", "2026-06-15 06:57", "close", None, "Exness z", "35;36", "3.5pt loss"),
    ("J22", "XAUUSD", 1, 4343.373, None, None, 4324.503, "loss", "2026-06-15 17:36", "close", None, "Exness z", "36", ""),
    ("J23", "XAUUSD", 1, 4320.048, None, None, 4326.766, "win", "2026-06-16 07:31", "close", None, "Exness z", "36;37", ""),
    ("J24", "XAUUSD", -1, 4331.296, 4349.88, 4317.50, 4325.568, "win_early", "2026-06-17 08:41", "close", None, "Exness z", "37;38;39", "TV 5m"),
    ("J25", "XAUUSD", -1, 4303.898, None, None, 4260.695, "win", "2026-06-18 09:12", "close", None, "Exness z", "42;43", "43pt"),
    ("J26", "XAUUSD", 1, 4190.934, 4170.250, 4206.960, 4206.960, "win", "2026-06-22 09:06", "close", None, "Exness z", "51;52", "M15, 'got in late'"),
    ("J27", "XAUUSD", -1, 4203.61, 4220.63, 4184.22, None, "win?", "2026-06-22 12:50", "entry", None, "signal M3", "56;57", "msg ~13:50 UTC+1"),
    ("J28", "XAUUSD", -1, 4117.6, 4148.08, 4092.53, 4092.53, "win", "2026-06-23 12:00", "window", "2026-06-23 20:00", "signal M15", "60;61;62", "held ~17h"),
    ("J29", "XAUUSD", -1, 4055.887, 4076.191, 4039.529, 4046.716, "win_early", "2026-06-29 05:58", "entry", None, "main", "77;78;82;84", "MT5 open time"),
    ("J30", "XAUUSD", -1, 4061.211, None, None, 4066.864, "loss", "2026-06-29 07:51", "close", None, "main", "97", ""),
    ("J31", "XAUUSD", -1, 4046.29, 4068.57, 4025.45, 4025.45, "win", "2026-06-29 10:15", "entry", None, "TV", "82;84", "TV box ~11:15 UTC+1"),
    ("J32", "XAUUSD", -1, 4023.339, 4053.252, 4000.588, 4000.588, "win", "2026-06-29 14:40", "entry", None, "main", "85;84;97", "closed 30 Jun 00:36"),
    ("J33", "XAUUSD", 1, 4031.137, None, None, 4006.932, "loss", "2026-06-30 20:56", "close", None, "main", "97", "24pt loss"),
    ("J34", "XAUUSD", 1, 4066.706, 4053.812, 4079.371, None, "win_early", "2026-07-02 08:43", "entry", None, "signal M5", "88", "msg 09:43 UTC (time of float), entry before"),
    ("J35", "XAUUSD", -1, None, 4172.418, None, 4172.418, "loss", "2026-07-03 15:05", "close", None, "Exness", "95", "entry not shown"),
    ("J36", "XAUUSD", 1, 4156.699, None, None, 4144.467, "loss", "2026-07-06 09:26", "close", None, "MT5", "96", ""),
    ("J37", "XAUUSD", -1, 4151.19, 4166.96, None, 4135.878, "win", "2026-07-06 12:41", "close", None, "MT5", "96", "flip after loss"),
    ("J38", "XAUUSD", -1, 4129.09, None, None, 4141.651, "loss", "2026-07-07 11:18", "close", None, "MT5", "97", ""),
    ("J39", "GBPUSD", -1, 1.33434, None, None, 1.33426, "be", "2026-07-08 12:59", "close", None, "MT5", "97", "10 lots"),
    ("J40", "GBPUSD", -1, 1.33429, None, None, 1.335958, "loss", "2026-07-08 13:33", "close", None, "MT5", "97", "50 lots"),
    ("J41", "XAUUSD", 1, 4008.272, None, None, 4028.564, "win", "2026-07-20 08:24", "close", None, "MT5", "101", "15m TV"),
    ("J42", "XAUUSD", -1, 4125.437, None, None, 4109.556, "win", "2026-07-22 12:56", "close", None, "MT5", "101", ""),
    ("J43", "XAUUSD", 1, 4136.443, None, None, 4125.451, "loss", "2026-07-23 07:12", "close", None, "MT5", "101", ""),
    ("J44", "XAUUSD", 1, 4064.411, None, None, 4091.816, "win", "2026-07-26 22:01", "close", None, "MT5", "101", "Sunday night"),
    ("J45", "XAUUSD", -1, 4100.03, None, None, 4090.192, "win_early", "2026-07-27 09:55", "close", None, "MT5", "101", ""),
    ("J46", "XAUUSD", -1, 4038.857, None, None, 4031.986, "win_early", "2026-07-28 18:02", "close", None, "MT5", "101", ""),
    ("J47", "XAUUSD", -1, 4036.887, 4055.5, 4017.2, 4029.461, "win_early", "2026-07-29 06:03", "entry", None, "MT5", "102", "closed 12:19"),
    ("J48", "XAUUSD", 1, 4044.340, 3996.08, 4088.3, 4048.755, "win_early", "2026-07-30 10:23", "entry", None, "MT5/TV", "104;105", "box 11:23 UTC+1"),
    ("J49", "XAUUSD", 1, 4057.142, None, None, 4064.647, "win_early", "2026-08-04 07:08", "close", None, "MT5", "107", "'do not like resistance'"),
    ("J50", "XAUUSD", 1, 4265.675, None, None, 4223.733, "loss", "2026-08-06 16:24", "close", None, "MT5", "110", "42pt stop"),
    ("J51", "XAUUSD", 1, 4257.97, None, None, 4267.873, "win", "2026-08-06 06:50", "window", "2026-08-06 10:43", "$500 Exness", "115;116", ""),
    ("J52", "XAUUSD", 1, 4304.018, None, None, 4316.097, "win", "2026-08-07 06:50", "window", "2026-08-07 10:43", "$500 Exness", "115;116", ""),
    ("J53", "XAUUSD", 1, 4342.809, None, None, 4378.315, "win", "2026-08-10 18:36", "close", None, "MT5", "111", "box 19:36 UTC+1"),
    ("J54", "XAUUSD", 1, 4350.922, None, None, 4359.691, "win", "2026-08-10 06:50", "window", "2026-08-10 10:43", "$500 Exness", "115;116", ""),
    ("J55", "XAUUSD", 1, 4368.023, None, None, 4377.359, "win", "2026-08-11 06:50", "window", "2026-08-11 10:43", "$500 Exness", "115;116", ""),
    ("J56", "XAUUSD", 1, 4383.706, None, None, 4420.839, "win", "2026-08-12 09:25", "close", None, "MT5", "112", ""),
    ("J57", "XAUUSD", 1, 4405.412, None, None, 4412.325, "win", "2026-08-12 06:50", "window", "2026-08-12 10:43", "$500 Exness", "115;116", ""),
    ("J58", "XAUUSD", 1, 4375.026, None, None, 4368.768, "loss", "2026-08-13 06:50", "window", "2026-08-13 10:43", "$500 Exness", "115;116", ""),
    ("J59", "XAUUSD", 1, 4381.814, None, None, 4389.868, "win", "2026-08-13 06:50", "window", "2026-08-13 10:43", "$500 Exness", "115;116", "bigger lot after loss"),
    ("J60", "XAUUSD", 1, 4332.386, None, None, 4337.995, "win", "2026-08-14 06:50", "window", "2026-08-14 10:43", "$500 Exness", "115;116", ""),
    ("J61", "XAUUSD", 1, 4393.131, None, None, 4401.191, "win", "2026-08-17 06:50", "window", "2026-08-17 10:43", "$500 Exness", "115;116", ""),
    ("J62", "GBPUSD", -1, 1.32243, 1.3256, None, 1.31923, "win", "2026-10-05 06:53", "entry", None, "TV+MT5", "149;160", "15m 'A+ setup'"),
    ("J63", "XAUUSD", 1, 4120.51, 4114.15, 4126.72, 4126.72, "win", "2026-10-08 06:57", "entry", None, "signal 3m limit", "153;154", "TP 08:17 UTC+1"),
    ("J64", "XAUUSD", 1, 4193.96, 4189.33, 4198.47, 4198.47, "win", "2026-10-09 07:05", "entry", None, "signal 3m limit", "155;156", "TP 09:23 UTC+1"),
    ("J65", "XAUUSD", -1, 4187.2, 4193.249, 4181.451, 4181.451, "win", "2026-10-12 06:57", "entry", None, "signal 3m limit", "163;164", "TP ~08:45 UTC+1"),
    ("J66", "XAUUSD", -1, 4192.6, 4201.092, 4184.204, 4184.204, "win", "2026-10-13 07:01", "entry", None, "signal 3m", "165;166", "TP 08:45 UTC+1"),
    # Nov 2-6 'martingale experiment' account (server clock unverified -> alignment tests offsets)
    ("N01", "XAUUSD", -1, 3907.21, None, None, 3910.16, "loss", "2026-11-02 09:00", "entry", None, "mart test", "173", "stage1"),
    ("N02", "XAUUSD", 1, 3906.83, None, None, 3903.44, "loss", "2026-11-02 09:33", "entry", None, "mart test", "173", "stage2 flip"),
    ("N03", "XAUUSD", -1, 3902.97, None, None, 3893.90, "win", "2026-11-02 10:18", "entry", None, "mart test", "173", "stage3"),
    ("N04", "XAUUSD", -1, 3896.12, None, None, 3892.73, "win", "2026-11-02 10:26", "entry", None, "mart test", "173", "extra"),
    ("N05", "XAUUSD", -1, 3910.90, None, None, 3913.74, "loss", "2026-11-03 09:30", "entry", None, "mart test", "174", "stage1"),
    ("N06", "XAUUSD", 1, 3909.86, None, None, 3908.27, "loss", "2026-11-03 09:36", "entry", None, "mart test", "174", "stage2 flip"),
    ("N07", "XAUUSD", -1, 3911.02, None, None, 3904.80, "win", "2026-11-03 10:42", "entry", None, "mart test", "174", "stage3"),
    ("N08", "XAUUSD", 1, 4022.17, None, None, 4014.48, "loss", "2026-11-04 09:08", "entry", None, "mart test", "175", "stage1"),
    ("N09", "XAUUSD", -1, 4021.70, None, None, 4029.09, "loss", "2026-11-04 09:48", "entry", None, "mart test", "175", "stage2 2x"),
    ("N10", "XAUUSD", 1, 4021.96, None, None, 4031.68, "win", "2026-11-04 10:06", "entry", None, "mart test", "175", "stage3"),
    ("N11", "XAUUSD", 1, 4126.01, None, None, 4120.68, "loss", "2026-11-05 09:24", "entry", None, "mart test", "176", "stage1"),
    ("N12", "XAUUSD", -1, 4123.32, None, None, 4126.47, "loss", "2026-11-05 10:12", "entry", None, "mart test", "176", "stage2"),
    ("N13", "XAUUSD", 1, 4127.03, None, None, 4133.07, "win", "2026-11-05 11:08", "entry", None, "mart test", "176", "stage3"),
    ("N14", "XAUUSD", 1, 4047.05, None, None, 4052.39, "win", "2026-11-06 09:52", "entry", None, "mart test", "177", "single"),
    # Nov-Dec 'zero lost day' period: drawn TV 3m boxes (chart time UTC+1 -> UTC)
    ("B01", "XAUUSD", -1, 4110.0, 4114.4, 4105.7, 4105.7, "win", "2026-11-09 07:02", "entry", None, "TV box 3m", "178;179", "prices approximate"),
    ("B02", "XAUUSD", -1, 4123.29, 4128.39, 4118.06, 4118.06, "win", "2026-11-10 07:00", "entry", None, "TV box 3m", "184;185", ""),
    ("B03", "XAUUSD", -1, 4059.59, 4062.65, 4056.43, 4056.43, "win", "2026-11-11 08:22", "entry", None, "TV box 3m", "186;187", "Replay; 3rd attempt of day"),
    ("B04", "XAUUSD", -1, 3971.57, 3980.78, 3962.44, 3962.44, "win", "2026-11-12 07:00", "entry", None, "TV box 3m", "189;190", ""),
    ("B05", "XAUUSD", 1, 3873.31, 3870.33, 3876.22, 3876.179, "win", "2026-11-16 11:30", "entry", None, "TV box 3m + Exness", "200-202", "TP 12:51 UTC+1"),
    ("B06", "XAUUSD", -1, 3870.55, 3879.32, 3861.81, 3861.81, "win", "2026-11-17 08:30", "entry", None, "TV box 3m", "203;204", "Replay"),
    ("B07", "XAUUSD", -1, 3770.46, 3776.06, 3764.86, 3764.86, "win", "2026-11-18 07:50", "entry", None, "TV box 3m", "211;212", ""),
    ("B08", "XAUUSD", -1, 3733.92, 3741.55, 3726.28, 3726.28, "win", "2026-11-19 09:30", "entry", None, "TV box 3m", "217;218", ""),
    ("B09", "XAUUSD", 1, 3553.23, 3540.55, 3565.90, 3565.90, "win", "2026-11-20 07:00", "entry", None, "TV box 3m", "222;223", ""),
    ("B10", "XAUUSD", 1, 3626.46, 3620.92, 3632.01, 3632.01, "win", "2026-11-23 07:05", "entry", None, "TV box 3m", "228;229", ""),
    ("B11", "XAUUSD", 1, 3626.08, 3621.98, 3630.17, 3630.17, "win", "2026-11-24 11:08", "entry", None, "TV box 3m", "233;234", "Replay"),
    ("B12", "XAUUSD", 1, 3522.33, 3512.65, 3532.10, 3532.10, "win", "2026-11-25 08:00", "entry", None, "TV box 3m", "237;238", ""),
    ("B13", "XAUUSD", -1, 3661.75, 3676.92, 3646.51, 3658.049, "win_early", "2026-11-30 07:10", "entry", None, "TV box 3m + MT5 1k", "245;246;256", "MT5 closed +3.7 at 11:42"),
    ("B14", "XAUUSD", 1, 3644.26, 3636.60, 3652.01, 3652.02, "win", "2026-12-01 08:03", "entry", None, "TV box 3m + MT5 1k", "248;249;256", "3rd attempt of day"),
    ("B15", "XAUUSD", 1, 3620.33, 3613.50, 3626.73, 3627.046, "win", "2026-12-02 08:40", "entry", None, "TV box 3m + MT5 1k", "252;253;256", ""),
    ("B16", "XAUUSD", 1, 3653.14, 3647.83, 3658.47, 3658.47, "win", "2026-12-03 09:00", "entry", None, "TV box 3m", "259;260", "3 trades/1 win that day"),
    ("B17", "XAUUSD", -1, 3643.23, 3653.56, 3632.90, 3632.90, "win", "2026-12-04 07:05", "entry", None, "TV box 3m", "265;266", ""),
    # Nov-Dec MT5 trades that are NOT the drawn box (his 1k account, prop accounts)
    ("M01", "XAUUSD", 1, 3658.19, None, None, 3650.11, "loss", "2026-11-30 07:00", "window", "2026-11-30 13:30", "MT5 1k", "256", "reversal after early close"),
    ("M02", "XAUUSD", -1, 3653.29, None, None, 3640.48, "win", "2026-11-30 13:24", "close", None, "MT5 1k", "256", "recovery, bigger lot"),
    ("M03", "XAUUSD", 1, 3670.11, None, None, None, "?", "2026-12-03 06:00", "window", "2026-12-03 11:00", "$30k acct", "262", "stacked buys 1.2+0.7"),
    ("M04", "XAUUSD", -1, 3878.93, None, None, 3894.63, "loss", "2026-11-16 00:00", "day", None, "100k prop", "208;209", ""),
    ("M05", "XAUUSD", -1, 3894.65, None, None, 3835.36, "win", "2026-11-16 00:00", "day", None, "100k prop", "208;209", "double lot same price"),
    ("M06", "XAUUSD", -1, 3784.44, 3797.72, 3755.13, None, "?", "2026-11-18 00:00", "day", None, "5-lot acct", "214;215", "R:R 2.2"),
    ("M07", "XAUUSD", -1, 3519.39, 3541.38, 3495.23, 3495.23, "win", "2026-11-25 00:00", "day", None, "$20k challenge", "241", ""),
]
HCOLS = ["id", "symbol", "dir", "entry", "sl", "tp", "exit", "outcome", "t_hint_utc", "kind", "t2_utc",
         "account", "photo", "note"]

# Rows that are NOT his trades (kept as a separate list, excluded from everything).
EXCLUDED = [
    ("2026-06-30", "XAUUSD.x follower account sell 3979.53 -1062 ('First SL')", "86", "follower/.x account"),
    ("2026-07-01", "XAUUSD.x follower account sell 3970.98 +1062 (recovery)", "87", "follower/.x account"),
    ("2026-07-02", "student MT5 4 stacked buys 4064-4077", "91", "student"),
    ("2026-07-02", "student MT5 3 buys 4067.1", "92", "student"),
    ("2026-07-20..08-05", "student $10k account (7 trades)", "114", "student"),
    ("2026-08-17..21", "student multi-symbol trades", "122", "student"),
    ("2026-08-24..27", "student $50k FTM (6 trades)", "123", "student"),
    ("2026-09-15..21", "student $269 account (5 trades)", "140", "student"),
    ("2026-09-21", "student GBPUSD/XAUUSD charts", "137;138;139", "student"),
    ("2026-09-22", "student 5m sell", "142", "student"),
    ("2026-10-09", "students copying 9 Oct limit", "157", "student"),
    ("2026-10-13", "student afternoon sell", "168", "student"),
    ("2026-06-03", "EURUSD sells (no EURUSD candles loaded)", "12;14", "his, not alignable"),
    ("2026-07-02", "EURUSD buy", "97", "his, not alignable"),
    ("2026-08-05", "AUDUSD buys", "108", "his, not alignable"),
    ("2026-06-03..07-02", "duplicates of the same June trades in photo 98", "98", "duplicate"),
    ("2026-09-07", "TV sell, no prices legible", "134", "his, no prices"),
    ("2026-11-09", "MT5 buy 0.5 4123.48->4128.70 (date/time contradictory with video)", "182", "his, unreliable"),
    ("2026-11-12..18", "other prop trades without prices/times (0.1 lot -293, 3 layered sells, 10k flip)", "208;209;216", "his, incomplete"),
    ("2026-12-01", "two losers before box trade (prices not shown: buy -135, sell -229)", "256", "his, no prices"),
    ("various", "net summaries, payouts, journal totals", "97;126-131;179-180", "summary"),
]


class Px:
    """M1 arrays in UTC minutes (separate from research.Data which is in chart minutes)."""

    def __init__(self, sym):
        D = R.Data(sym)
        self.D = D
        self.t = D.t - R.OFFSET_MIN  # UTC minutes
        self.o, self.h, self.l, self.c = D.o, D.h, D.l, D.c


def tmin(s):
    return int(pd.Timestamp(s).value // 60_000_000_000)


def tstr(m):
    return str(pd.Timestamp(int(m) * 60, unit="s"))[:16]


def first_hit(P, i0, i1, side, lvl, favorable, tol=0.0):
    """Index of first M1 bar in [i0,i1) where price reaches lvl (favorable: in trade direction)."""
    if i1 <= i0:
        return None
    if (side == 1) == favorable:
        m = P.h[i0:i1] >= lvl - tol
    else:
        m = P.l[i0:i1] <= lvl + tol
    return i0 + int(np.argmax(m)) if m.any() else None


def align_one(P, r, tol, offsets=(0,)):
    """Return the chosen entry bar plus the window of all feasible entry bars.
    Entry touch uses +-tol (feed difference). His SL/TP are simulated on exact levels (no tolerance),
    and the closest approach to the SL before the TP is reported as 'sl_margin'."""
    side, E = r["dir"], r["entry"]
    ex = r["exit"] if not pd.isna(r["exit"]) else None
    sl = r["sl"] if not pd.isna(r["sl"]) else None
    tp = r["tp"] if not pd.isna(r["tp"]) else None
    k = r["kind"]
    found = None
    for off in offsets:
        T = tmin(r["t_hint_utc"]) + off * 60
        if k == "entry":
            lo, hi = T - 120, T + 120
        elif k == "close":
            lo, hi = T - 16 * 60, T
        elif k == "window":
            lo, hi = T, tmin(r["t2_utc"]) + off * 60
        else:
            lo, hi = T - 60, T + 24 * 60
        i0, i1 = np.searchsorted(P.t, [lo, hi])
        touch = np.where((P.l[i0:i1] <= E + tol) & (P.h[i0:i1] >= E - tol))[0] + i0
        iend = np.searchsorted(P.t, hi + 24 * 60)
        cands = []
        for i in touch:
            i_sl = first_hit(P, i + 1, iend, side, sl, False) if sl else None
            i_tp = first_hit(P, i + 1, iend, side, tp, True) if tp else None
            i_ex = None
            if ex is not None:
                i_ex = first_hit(P, i + 1, iend, side, ex, (ex - E) * side > 0, tol)
            if k == "entry":
                score = abs(P.t[i] - T)
            elif k == "close":
                if i_ex is None:
                    continue
                score = abs(P.t[i_ex] - T)
            elif k == "window":
                if ex is not None and (i_ex is None or P.t[i_ex] > hi + 30):
                    continue
                score = 0
            else:
                if ex is not None and i_ex is None:
                    continue
                score = 0
            cands.append(dict(i=int(i), off=off, score=score + abs(off) * 600, i_sl=i_sl, i_tp=i_tp, i_ex=i_ex, T=T))
        if not cands:
            continue
        m = min(c["score"] for c in cands)
        tolsc = m + (10 if k == "close" else 0)
        feas = [c for c in cands if c["score"] <= tolsc]
        if k == "entry":
            ch = min(feas, key=lambda c: c["score"])
        elif k == "close":
            ch = feas[-1]  # latest feasible touch before the exit
        else:
            ch = feas[0]
        ch["w0"], ch["w1"] = P.t[feas[0]["i"]], P.t[feas[-1]["i"]]
        if found is None or ch["score"] < found["score"]:
            found = ch
    if found is not None and sl and tp:
        a = found["i_sl"] if found["i_sl"] is not None else 10 ** 12
        c = found["i_tp"] if found["i_tp"] is not None else 10 ** 12
        j0, j1 = found["i"] + 1, min(a, c, len(P.t) - 1)
        if j1 > j0:
            adv = P.h[j0:j1].max() if side == -1 else P.l[j0:j1].min()
            found["sl_margin"] = (sl - adv) * side * -1 if side == 1 else (sl - adv)
            if side == 1:
                found["sl_margin"] = adv - sl
    return found


def step_clean():
    P = {s: Px(s) for s in ("XAUUSD", "GBPUSD")}
    df = pd.DataFrame(H, columns=HCOLS)
    rows = []
    for _, r in df.iterrows():
        out = r.to_dict()
        out["date"] = r["t_hint_utc"][:10]
        out["risk_pts"] = abs(r["entry"] - r["sl"]) if not (pd.isna(r["sl"]) or pd.isna(r["entry"])) else np.nan
        out["reward_pts"] = abs(r["tp"] - r["entry"]) if not (pd.isna(r["tp"]) or pd.isna(r["entry"])) else np.nan
        if pd.isna(r["entry"]):
            out.update(align_quality="none", note=(r["note"] + "; no entry price").strip("; "))
            rows.append(out)
            continue
        p = P[r["symbol"]]
        tol = TOL[r["symbol"]]
        offs = (0, -1, -2, -3, 1) if r["id"].startswith("N") else (0,)
        b = align_one(p, r, tol, offs)
        if b is None:
            out.update(align_quality="none")
            rows.append(out)
            continue
        i = b["i"]
        out["aligned_utc"] = tstr(p.t[i])
        out["entry_window_utc"] = f"{tstr(b['w0'])[11:]}-{tstr(b['w1'])[11:]}" if b["w1"] > b["w0"] else ""
        width = b["w1"] - b["w0"]
        out["clock_offset_h"] = b["off"]
        out["bar_range"] = f"{p.l[i]:.2f}-{p.h[i]:.2f}" if r["symbol"] == "XAUUSD" else f"{p.l[i]:.5f}-{p.h[i]:.5f}"
        if r["kind"] == "entry":
            dt = p.t[i] - b["T"]
            out["dt_min"] = int(dt)
            q = "clean" if abs(dt) <= 15 else ("ok" if abs(dt) <= 60 else "poor")
        elif r["kind"] in ("close", "window"):
            if r["kind"] == "close":
                out["dt_min"] = int(p.t[b["i_ex"]] - b["T"])
            q = "clean" if width <= 20 else ("ok" if width <= 120 else "poor")
            if r["kind"] == "close" and abs(out["dt_min"]) > 30:
                q = "poor"
        else:
            q = "ambiguous"
        if b["off"] != 0:
            q += f"(clock{b['off']:+d}h)"
        out["align_quality"] = q
        cons = "n/a"
        win = str(r["outcome"]).startswith("win")
        loss = r["outcome"] == "loss"
        if not pd.isna(r["sl"]) and not pd.isna(r["tp"]):
            a = b["i_sl"] if b["i_sl"] is not None else 10 ** 12
            c = b["i_tp"] if b["i_tp"] is not None else 10 ** 12
            first = "tp" if c < a else ("sl" if a < c else ("same-bar" if a < 10 ** 12 else "neither"))
            out["candles_first"] = first
            out["candles_first_utc"] = tstr(p.t[min(a, c)]) if min(a, c) < 10 ** 12 else ""
            out["sl_margin_pts"] = round(b.get("sl_margin", np.nan), 2)
            if r["outcome"] in ("win", "win?"):
                cons = "yes" if first == "tp" else ("unclear" if first in ("same-bar", "neither") else "NO")
                if first == "sl" and (c - a) < 10 ** 11 and abs(p.t[a] - p.t[min(c, len(p.t) - 1)]) >= 0:
                    # SL traded on our feed first; within feed tolerance?
                    adv = p.h[a] - r["sl"] if r["dir"] == -1 else r["sl"] - p.l[a]
                    if adv <= tol:
                        cons = "yes(SL pierced <=%.1f, feed diff)" % tol
            elif r["outcome"] == "win_early":
                if b["i_ex"] is not None:
                    cons = "yes" if b["i_ex"] < a else "NO"
                else:  # no exit price: price must reach 90% of the TP distance before the SL
                    i90 = first_hit(p, i + 1, len(p.t), r["dir"], r["entry"] + 0.9 * (r["tp"] - r["entry"]), True)
                    cons = "yes(90% of TP before SL)" if i90 is not None and i90 < a else "NO"
            elif loss:
                cons = "yes" if first == "sl" else "NO"
        if cons == "n/a" and b["i_ex"] is not None and (win or loss):
            cons = "yes(exit reached)"
        out["outcome_consistent"] = cons
        if b["i_ex"] is not None:
            out["exit_reached_utc"] = tstr(p.t[b["i_ex"]])
        rows.append(out)
    out = pd.DataFrame(rows)
    cols = ["id", "date", "t_hint_utc", "kind", "symbol", "dir", "entry", "sl", "tp", "exit", "risk_pts", "reward_pts",
            "outcome", "account", "photo", "aligned_utc", "entry_window_utc", "dt_min", "clock_offset_h", "bar_range", "align_quality",
            "candles_first", "candles_first_utc", "sl_margin_pts", "exit_reached_utc", "outcome_consistent", "note"]
    for c in cols:
        if c not in out:
            out[c] = np.nan
    out = out[cols]
    out.to_csv(os.path.join(FIND, "his_trades_clean.csv"), index=False)
    print(out[["id", "date", "kind", "dir", "entry", "risk_pts", "outcome", "aligned_utc", "entry_window_utc", "dt_min", "align_quality",
               "sl_margin_pts", "outcome_consistent"]].to_string())
    print("\nalign quality:", out.align_quality.value_counts().to_dict())
    print("outcome consistent:", out.outcome_consistent.value_counts().to_dict())
    return out


# --------------------------------------------------------------------------------------------
# Step 2: context + charts
# --------------------------------------------------------------------------------------------
def load_clean():
    df = pd.read_csv(os.path.join(FIND, "his_trades_clean.csv"))
    return df


def bars(P, tf, t0, t1):
    """Resample UTC M1 to tf minutes over [t0,t1) (UTC minutes). Returns DataFrame indexed by UTC minute."""
    i0, i1 = np.searchsorted(P.t, [t0, t1])
    d = pd.DataFrame({"k": P.t[i0:i1] // tf * tf, "o": P.o[i0:i1], "h": P.h[i0:i1], "l": P.l[i0:i1], "c": P.c[i0:i1]})
    return d.groupby("k").agg(o=("o", "first"), h=("h", "max"), l=("l", "min"), c=("c", "last"))


def plot_trade(P, r, path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    te = tmin(r["aligned_utc"])
    day0 = te // 1440 * 1440 - 60  # chart midnight (UTC+1) in UTC minutes
    h1 = bars(P, 60, day0 - 24 * 60 + 18 * 60, day0 + 14 * 60)
    m3 = bars(P, 3, te - 150, te + 90)
    fig, ax = plt.subplots(1, 2, figsize=(16, 6.5), gridspec_kw=dict(width_ratios=[1, 1.6]))
    for a, B, w, lab in ((ax[0], h1, 40, "1H"), (ax[1], m3, 2.2, "3m")):
        for k, b in B.iterrows():
            col = "#2e7d32" if b.c >= b.o else "#c62828"
            x = (k + 60) / 60.0 if lab == "1H" else (k + 60)
            ww = 0.35 if lab == "1H" else 1.0
            a.vlines(x, b.l, b.h, color=col, lw=1)
            a.add_patch(plt.Rectangle((x - ww, min(b.o, b.c)), 2 * ww, max(abs(b.c - b.o), 1e-6), color=col))
        a.set_title(f"{r['id']} {r['date']} {lab}  dir={'LONG' if r['dir'] == 1 else 'SHORT'}  (times = chart UTC+1)")
    # lines
    for a in ax:
        a.axhline(r["entry"], color="k", lw=1, ls="-", label="entry")
        if not pd.isna(r["sl"]):
            a.axhline(r["sl"], color="#c62828", lw=1, ls="--", label="SL")
        if not pd.isna(r["tp"]):
            a.axhline(r["tp"], color="#1565c0", lw=1, ls="--", label="TP")
    ax[0].axvline((te + 60) / 60.0, color="orange", lw=1)
    ax[1].axvline(te + 60, color="orange", lw=1)
    xt = ax[0].get_xticks()
    ax[0].set_xticks(xt)
    ax[0].set_xticklabels([f"{int(x) % 24:02d}" for x in xt])
    xt = np.arange((te - 150 + 60) // 15 * 15, te + 90 + 60, 15)
    ax[1].set_xticks(xt)
    ax[1].set_xticklabels([f"{(int(x) // 60) % 24:02d}:{int(x) % 60:02d}" for x in xt], rotation=45)
    ax[1].set_xlim(te - 150 + 60, te + 90 + 60)
    lo = min(m3.l.min(), r["sl"] if not pd.isna(r["sl"]) else 1e9) - 2
    hi = max(m3.h.max(), r["sl"] if not pd.isna(r["sl"]) else -1e9) + 2
    ax[1].set_ylim(lo, hi)
    ax[1].legend(loc="best")
    ax[1].grid(alpha=0.3)
    ax[0].grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(path, dpi=80)
    plt.close(fig)


def step_charts(ids=None):
    P = Px("XAUUSD")
    df = load_clean()
    out = os.path.join(FIND, "replica_charts")
    os.makedirs(out, exist_ok=True)
    sel = df[(df.symbol == "XAUUSD") & df.aligned_utc.notna()]
    if ids:
        sel = sel[sel.id.isin(ids)]
    else:
        sel = sel[sel.id.str[0].isin(["B"]) | sel.id.isin(["J63", "J64", "J65", "J66", "J29", "J47", "J26", "J31"])]
    for _, r in sel.iterrows():
        plot_trade(P, r, os.path.join(out, f"{r['id']}_{r['date']}.png"))
    print("charts:", len(sel))



# --------------------------------------------------------------------------------------------
# Step 3: the induced rule ("50% leg" model) - signal engine, chart minutes (UTC+1)
# A leg runs from an anchor A (start of the move) to its running extreme B. The FIRST time price
# retraces to A + f*(B-A)... i.e. back to the leg's 50% level, that is the entry (limit order):
#   SHORT after a down leg / LONG after an up leg; SL = A (start of trend), TP = B (end of trend) -> 1:1.
# Then the leg flips (new leg starts at B). If price breaks beyond A before retracing, the anchor
# resets (the leg is invalid; new leg from B in the other direction).
# --------------------------------------------------------------------------------------------
DEF = dict(f=0.5, minleg=5.0, maxleg=30.0, minleg_atr=0.0, maxdur=120, bos=0, ws=8 * 60, we=11 * 60,
           bias="none", buf=0.0, scan_from=5 * 60, day_end=17 * 60, max_att=4, tp_r=1.0, skip_first=False,
           reentry="next", retest_age=999)


def day_signals(D, d, p):
    """All 50%-retrace signals of chart day d (fill time inside [ws, we)). Returns list of dicts."""
    base = d * 1440
    i0, i1 = np.searchsorted(D.t, [base + p["scan_from"], base + p["we"]])
    t, h, l = D.t, D.h, D.l
    if i1 - i0 < 30:
        return []
    atr = D.D.atr.get(d, np.nan)
    minleg = max(p["minleg"], p["minleg_atr"] * atr if not np.isnan(atr) else 0)
    maxleg = p["maxleg"] if p["maxleg"] else 1e9
    sig = []
    # init leg from first bar
    dirn = 1 if D.c[i0] >= D.o[i0] else -1
    A, tA = (l[i0], t[i0]) if dirn == 1 else (h[i0], t[i0])
    B, tB = (h[i0], t[i0]) if dirn == 1 else (l[i0], t[i0])
    prevA = np.nan  # anchor of previous leg (= swing the current leg should break for a BOS)
    for i in range(i0 + 1, i1):
        if dirn == -1:  # down leg: A high, B running low
            if h[i] > A:  # invalidated -> new up leg from B
                prevA, dirn, A, tA, B, tB = A, 1, B, tB, h[i], t[i]
                continue
            if l[i] < B:
                B, tB = l[i], t[i]
                continue
            mid = B + p["f"] * (A - B)
            if h[i] >= mid and (A - B) >= minleg:
                leg = A - B
                ok = (minleg <= leg <= maxleg and t[i] >= base + p["ws"] and (tB - tA) <= p["maxdur"]
                      and (not p["bos"] or (not np.isnan(prevA) and B < prevA)))
                if ok:
                    sig.append(dict(t=int(t[i]), i=i, side=-1, entry=mid, sl=A + p["buf"], tp=mid - p["tp_r"] * (A + p["buf"] - mid),
                                    A=A, B=B, tA=int(tA), tB=int(tB), leg=leg))
                prevA, dirn, A, tA, B, tB = A, 1, B, tB, h[i], t[i]
        else:
            if l[i] < A:
                prevA, dirn, A, tA, B, tB = A, -1, B, tB, l[i], t[i]
                continue
            if h[i] > B:
                B, tB = h[i], t[i]
                continue
            mid = B - p["f"] * (B - A)
            if l[i] <= mid and (B - A) >= minleg:
                leg = B - A
                ok = (minleg <= leg <= maxleg and t[i] >= base + p["ws"] and (tB - tA) <= p["maxdur"]
                      and (not p["bos"] or (not np.isnan(prevA) and B > prevA)))
                if ok:
                    sig.append(dict(t=int(t[i]), i=i, side=1, entry=mid, sl=A - p["buf"], tp=mid + p["tp_r"] * (mid - A + p["buf"]),
                                    A=A, B=B, tA=int(tA), tB=int(tB), leg=leg))
                prevA, dirn, A, tA, B, tB = A, -1, B, tB, l[i], t[i]
    return sig


def day_signals_ma(D, d, p):
    """Multi-anchor version. Every M1 high that is the highest of the previous `wpre` minutes is a
    candidate 'start of trend' A for a down leg (mirror for lows/up legs). Its leg end B is the running
    extreme since A. The first touch of the 50% level after B (with minleg <= A-B <= maxleg, leg
    duration <= maxdur) is a signal. Each anchor fires at most once and dies when price trades beyond A."""
    base = d * 1440
    i0, i1 = np.searchsorted(D.t, [base + p["scan_from"], base + p["we"]])
    if i1 - i0 < 30:
        return []
    t, h, l = D.t, D.h, D.l
    W = p.get("wpre", 60)
    atr = D.D.atr.get(d, np.nan)
    minleg = max(p["minleg"], p["minleg_atr"] * atr if not np.isnan(atr) else 0)
    maxleg = p["maxleg"] if p["maxleg"] else 1e9
    f = p["f"]
    act = {1: [], -1: []}  # side -> list of [A, tA, B, tB, iB]
    sig = []
    j0 = np.searchsorted(t, base + p["scan_from"] - W)
    for i in range(i0, i1):
        hi, lo, ti = h[i], l[i], t[i]
        # signals / updates for existing legs (check retrace with B as of previous bars first)
        for side in (-1, 1):
            keep = []
            for leg in act[side]:
                A, tA, B, tB, iB = leg
                if side == -1:
                    if hi > A:
                        continue
                    mid = B + f * (A - B)
                    if iB < i and hi >= mid and minleg <= A - B <= maxleg and (tB - tA) <= p["maxdur"]:
                        if ti >= base + p["ws"]:
                            sig.append(dict(t=int(ti), i=i, side=-1, entry=mid, sl=A + p["buf"],
                                            tp=mid - p["tp_r"] * (A + p["buf"] - mid), A=A, B=B, tA=int(tA), tB=int(tB), leg=A - B))
                        if not p.get("rearm"):
                            continue
                        leg[4] = 10 ** 12  # disarmed until a new extreme
                    if lo < B:
                        leg[2], leg[3], leg[4] = lo, ti, i
                else:
                    if lo < A:
                        continue
                    mid = B - f * (B - A)
                    if iB < i and lo <= mid and minleg <= B - A <= maxleg and (tB - tA) <= p["maxdur"]:
                        if ti >= base + p["ws"]:
                            sig.append(dict(t=int(ti), i=i, side=1, entry=mid, sl=A - p["buf"],
                                            tp=mid + p["tp_r"] * (mid - A + p["buf"]), A=A, B=B, tA=int(tA), tB=int(tB), leg=B - A))
                        if not p.get("rearm"):
                            continue
                        leg[4] = 10 ** 12
                    if hi > B:
                        leg[2], leg[3], leg[4] = hi, ti, i
                if ti - tA <= p["maxdur"] + 60:
                    keep.append(leg)
            act[side] = keep
        # new anchors
        k0 = np.searchsorted(t, ti - W)
        if hi >= h[k0:i + 1].max():
            act[-1].append([hi, ti, lo, ti, i])
        if lo <= l[k0:i + 1].min():
            act[1].append([lo, ti, hi, ti, i])
    sig.sort(key=lambda s: (s["t"], -s["leg"]))
    sbmin = p.get("sbmin", 0)
    if sbmin:
        sig = [s for s in sig if extreme_age(D, s) >= sbmin]
    return sig


def extreme_age(D, s, cap=600):
    """Minutes the leg end B had been the extreme before it was made (B breaks structure if large)."""
    iB = np.searchsorted(D.t, s["tB"])
    j0 = max(0, np.searchsorted(D.t, s["tB"] - cap))
    if s["side"] == -1:
        idx = np.where(D.l[j0:iB] < s["B"])[0]
    else:
        idx = np.where(D.h[j0:iB] > s["B"])[0]
    return cap if not len(idx) else int(s["tB"] - D.t[j0 + idx[-1]])


def resolve(D, s, d, p, cost=None):
    """Outcome of a filled signal: walk M1 from the bar after the fill (on the fill bar only the SL
    can be hit, SL wins ties). Flat at day_end. Returns (r_net, why, t_exit).
    cost defaults to the instrument's own round-trip cost (D.cost; 0.25 on XAUUSD)."""
    cost = getattr(D, "cost", COST) if cost is None else cost
    side, e, sl, tp = s["side"], s["entry"], s["sl"], s["tp"]
    i = s["i"]
    risk = (e - sl) * side
    if (side == 1 and D.l[i] <= sl) or (side == -1 and D.h[i] >= sl):
        return (-risk - cost) / risk, "sl", int(D.t[i]) + 1
    ide = np.searchsorted(D.t, d * 1440 + p["day_end"])
    res = R._resolve(D, i + 1, ide, side, e, sl, tp)
    if res is None:
        return np.nan, "none", int(D.t[i])
    px, tx, why = res
    return ((px - e) * side - cost) / risk, why, int(tx)


def bias_ok(D, d, side, p, t_sig):
    b = p["bias"]
    if b == "none":
        return True
    H = D.bars[60]
    if b == "lastH1":  # direction of the last CLOSED H1 candle before the signal
        j = np.searchsorted(H["t"], t_sig // 60 * 60) - 1
        return j >= 0 and np.sign(H["c"][j] - H["o"][j]) == side
    if b == "lastH1_not":
        j = np.searchsorted(H["t"], t_sig // 60 * 60) - 1
        return j >= 0 and np.sign(H["c"][j] - H["o"][j]) != -side
    v = D.bias.get(b, {}).get(d, 0) if b in D.bias else 0
    return v == side


def day_trades(D, d, p):
    """His day logic: take the first signal in the window; after a stop take the next signal
    (reentry='next') or flip at the stop price (reentry='flip'); stop at the first win; max_att."""
    sigs = [s for s in (day_signals_ma if p.get("ma") else day_signals)(D, d, p) if bias_ok(D, d, s["side"], p, s["t"])]
    out, t_free = [], -1
    for s in sigs:
        if s["t"] < t_free:
            continue
        if not out and s["t"] >= d * 1440 + p.get("we_first", p["we"]):
            break  # first trade of the day must start inside the first-entry window
        if not out and p.get("bias_first", "none") != "none" and not bias_ok(D, d, s["side"], dict(p, bias=p["bias_first"]), s["t"]):
            continue  # first trade only: must agree with bias_first (e.g. last closed H1 candle)
        if out and p.get("rb", "none") != "none" and not bias_ok(D, d, s["side"], dict(p, bias=p["rb"]), s["t"]):
            continue
        if out and p.get("same_dir") and s["side"] != out[0]["side"]:
            continue
        r, why, tx = resolve(D, s, d, p)
        if np.isnan(r):
            break
        out.append(dict(s, r=r, why=why, t_exit=tx, att=len(out) + 1))
        if r > 0 or len(out) >= p["max_att"]:
            break
        t_free = tx
        if p["reentry"] == "flip":
            # immediate opposite entry at the stop price, same distance, 1:1
            while len(out) < p["max_att"]:
                last = out[-1]
                side = -last["side"]
                e = last["sl"]
                risk = abs(last["entry"] - last["sl"])
                i = np.searchsorted(D.t, last["t_exit"] - 1)
                fs = dict(t=int(D.t[i]), i=i, side=side, entry=e, sl=e - side * risk, tp=e + side * risk, A=np.nan, B=np.nan,
                          tA=0, tB=0, leg=2 * risk)
                r, why, tx = resolve(D, dict(fs, i=i + 1) if i + 1 < len(D.t) else fs, d, p)
                if np.isnan(r):
                    break
                out.append(dict(fs, r=r, why=why, t_exit=tx, att=len(out) + 1))
                if r > 0:
                    break
            break
    return out


def stake(trs, cost=COST):
    """His sizing: each attempt sized so that a TP win recovers all prior losses + 1 unit (cost-aware);
    stop at first win. trs = list of trade dicts (r, entry, sl). Returns (day P/L in units, peak stake)."""
    pnl, L, peak = 0.0, 0.0, 0.0
    for tr in trs:
        risk = abs(tr["entry"] - tr["sl"])
        r_tp = (tr.get("tp_r", 1.0) * risk - cost) / risk
        st = (L + 1.0) / max(r_tp, 0.05)
        peak = max(peak, st)
        pnl += st * tr["r"]
        if tr["r"] > 0:
            break
        L += st * -tr["r"]
    return pnl, peak


# --------------------------------------------------------------------------------------------
# Acceptance test: his Nov 2 - Dec 4 2026 'zero lost day' challenge, day by day
# his: (n trades best estimate, sequence of directions/outcomes as known, first dir, source)
# --------------------------------------------------------------------------------------------
HIS_DAYS = {
    "2026-11-02": (4, "S L, B L, S W, S W", -1, "MT5 p173 (test acct); Exness +105"),
    "2026-11-03": (3, "S L, B L, S W", -1, "MT5 p174"),
    "2026-11-04": (3, "B L, S L, B W", 1, "MT5 p175"),
    "2026-11-05": (3, "B L, S L, B W", 1, "MT5 p176"),
    "2026-11-06": (1, "B W", 1, "MT5 p177"),
    "2026-11-09": (1, "S W", -1, "video + box p178"),
    "2026-11-10": (1, "S W", -1, "video + box p184"),
    "2026-11-11": (3, "S L, B L, S W", -1, "video (popup 3 trades 1 win) + box p186"),
    "2026-11-12": (1, "S W", -1, "video popup + box p189"),
    "2026-11-13": (0, "not traded on challenge acct (prop: S W)", 0, "video"),
    "2026-11-16": (2, "? L, B W", 0, "box p200 + day net < trade gross"),
    "2026-11-17": (3, "?, S W (box)", 0, "journal 24 after d11 (2 days 5 trades); box p203"),
    "2026-11-18": (1, "S W", -1, "journal +1; box p211"),
    "2026-11-19": (4, "3 L + S W (box)", 0, "journal +4 trades/+1 win"),
    "2026-11-20": (1, "B W", 1, "journal +1; box p222"),
    "2026-11-23": (1, "B W", 1, "journal +1; box p228"),
    "2026-11-24": (3, "2 L + B W (box)", 0, "journal +3; box p233 (Replay)"),
    "2026-11-25": (2, "1 L + B W (box)", 0, "journal +2; box p237"),
    "2026-11-26": (1, "W (no chart posted)", 0, "journal +1 (approx)"),
    "2026-11-27": (None, "unknown", 0, "no evidence"),
    "2026-11-30": (3, "S W(early), B L, S W", -1, "MT5 1k p256; box p245"),
    "2026-12-01": (3, "B L, S L, B W", 1, "MT5 1k p256; box p248"),
    "2026-12-02": (1, "B W", 1, "MT5 1k p256; box p252"),
    "2026-12-03": (3, "2 L + B W (box)", 0, "journal 3 trades/1 win; box p259"),
    "2026-12-04": (1, "S W (box)", -1, "box p265 (rest of day unknown)"),
}


def challenge(D, p, verbose=True):
    rows = []
    for ds, (n, seq, fdir, src) in HIS_DAYS.items():
        d = R.dnum(ds)
        tr = day_trades(D, d, p)
        pnl, peak = stake(tr) if tr else (0.0, 0.0)
        rep = ", ".join(f"{tstr(x['t'])[11:]} {'B' if x['side'] == 1 else 'S'} {x['entry']:.2f} ({x['r']:+.2f}R)" for x in tr)
        his_green = n is None or n > 0
        rfd = tr[0]["side"] if tr else 0
        match = ("no trade" if not tr else ("GREEN" if pnl > 0 else "RED"))
        rows.append(dict(day=ds, his_n=n, his=seq, his_first=fdir, rep_n=len(tr), replica=rep, rep_first=rfd,
                         rep_day_units=round(pnl, 2), peak_stake=round(peak, 2), result=match,
                         first_dir_match=("" if fdir == 0 or not tr else ("yes" if fdir == rfd else "no")), src=src))
    X = pd.DataFrame(rows)
    if verbose:
        print(X[["day", "his_n", "his", "his_first", "rep_n", "replica", "rep_day_units", "result", "first_dir_match"]].to_string())
        traded = X[X.his_n.fillna(1) > 0]
        print(f"replica red days on his traded days: {(traded.result == 'RED').sum()} / {len(traded)}; "
              f"no-trade days: {(traded.result == 'no trade').sum()}; first-dir match "
              f"{(X.first_dir_match == 'yes').sum()}/{(X.first_dir_match != '').sum()}")
    return X


TRAIN, TEST = R.TRAIN, R.TEST
REPLICA_V1 = dict(DEF, ma=1, rearm=1, wpre=3, minleg=4.0, maxleg=60.0, maxdur=240, sbmin=30, ws=8 * 60, we=12 * 60)
# v2: first entry 08:00-12:00, re-entries after a stop allowed until 17:00 (his re-entries on 2 Jun, 15 Jun,
# 6 Jul, 30 Nov run into the afternoon)
REPLICA = dict(REPLICA_V1, we_first=12 * 60, we=17 * 60)


def run_days(D, p, a, b):
    days = R.days_between(D, a, b)
    T, Dd = [], []
    for d in days:
        tr = day_trades(D, d, p)
        for x in tr:
            T.append(dict(day=d, att=x["att"], side=x["side"], entry=x["entry"], risk=abs(x["entry"] - x["sl"]),
                          r=x["r"], why=x["why"], t=x["t"]))
        pnl, peak = stake(tr) if tr else (0.0, 0.0)
        Dd.append(dict(day=d, n=len(tr), pnl=pnl, peak=peak, traded=bool(tr),
                       allloss=bool(tr) and all(x["r"] <= 0 for x in tr)))
    return pd.DataFrame(T), pd.DataFrame(Dd)


def summarize(T, Dd, label):
    if not len(T):
        return f"{label}: no trades", {}
    t1 = T[T.att == 1]
    st_all, st_1 = R.stats(T), R.stats(t1)
    dd = Dd[Dd.traded]
    eq = dd.pnl.cumsum()
    mdd = float((eq.cummax().clip(lower=0) - eq).max())
    res = dict(n=len(T), win=st_all["win"], avgR=st_all["avgR"], t=st_all["t"], n1=len(t1), win1=st_1["win"], avgR1=st_1["avgR"],
               days=len(dd), green=100 * (dd.pnl > 0).mean(), worst=dd.pnl.min(), tot=dd.pnl.sum(), mdd=mdd,
               fail=int(dd.allloss.sum()), peak=dd.peak.max())
    txt = (f"{label}: trades={res['n']} win={res['win']:.1f}% avgR={res['avgR']:+.3f} (t={res['t']:+.2f}) | first trade only: "
           f"n={res['n1']} win={res['win1']:.1f}% avgR={res['avgR1']:+.3f} | his sizing: days={res['days']} green={res['green']:.1f}% "
           f"total={res['tot']:+.1f}u worst_day={res['worst']:+.1f}u maxDD={res['mdd']:.1f}u red days (all attempts lost)={res['fail']} peak stake={res['peak']:.1f}u")
    return txt, res


def step_backtest(p=None):
    D = R.Data("XAUUSD")
    p = p or REPLICA
    print("Acceptance test (Nov 2 - Dec 4 2026):")
    challenge(D, p)
    out = {}
    for lab, (a, b) in (("TRAIN", TRAIN), ("TEST", TEST), ("ALL", (TRAIN[0], TEST[1])), ("HIS-PERIOD Jun-Dec 2026", ("2026-06-01", TEST[1])),
                        ("CHALLENGE Nov2-Dec4", ("2026-11-02", TEST[1]))):
        T, Dd = run_days(D, p, a, b)
        txt, res = summarize(T, Dd, lab)
        print(txt)
        out[lab] = (T, Dd, res)
    T, Dd, _ = out["ALL"]
    print("monthly (flat, all attempts):")
    print(R.monthly(T).to_string())
    return out


# --------------------------------------------------------------------------------------------
# Step 3: replication scoring
# --------------------------------------------------------------------------------------------
def targets(D):
    df = load_clean()
    T = df[(df.symbol == "XAUUSD") & df.align_quality.isin(["clean", "ok"]) & df.sl.notna() & df.tp.notna()
           & (df.kind == "entry")].copy()
    T["tc"] = T.aligned_utc.map(tmin) + R.OFFSET_MIN
    T["d"] = T.tc // 1440
    return T


def match_sig(s, r, dt=10, de=2.0, dsl=0.3):
    return (s["side"] == r.dir and abs(s["t"] - r.tc) <= dt and abs(s["entry"] - r.entry) <= de
            and abs(abs(s["entry"] - s["sl"]) / abs(r.entry - r.sl) - 1) <= dsl)


def replication(D, p, T, verbose=False):
    q = dict(p, ws=0, we=24 * 60 - 1, scan_from=4 * 60)
    eng = day_signals_ma if p.get("ma") else day_signals
    hits, rows = 0, []
    for _, r in T.iterrows():
        sg = eng(D, r.d, q)
        m = next((s for s in sg if match_sig(s, r)), None)
        hits += m is not None
        rows.append(dict(id=r.id, his_t=tstr(r.tc)[11:], dir=r.dir, entry=r.entry, sl=r.sl, hit=m is not None,
                         rule_t=tstr(m["t"])[11:] if m else "", rule_entry=round(m["entry"], 2) if m else np.nan,
                         rule_sl=round(m["sl"], 2) if m else np.nan))
    X = pd.DataFrame(rows)
    if verbose:
        print(X.to_string())
    return hits, X


def precision(D, p, T):
    """On his 3m-box days (Oct-Dec): sequential replica signals in the trading window (one open trade at
    a time, no stop-at-win) and how many of them are one of his known trades that day."""
    known = load_clean()
    known = known[(known.symbol == "XAUUSD") & known.aligned_utc.notna() & known.align_quality.str.startswith(("clean", "ok"))]
    known = known.assign(tc=known.aligned_utc.map(tmin) + R.OFFSET_MIN)
    eng = day_signals_ma if p.get("ma") else day_signals
    days = sorted(set(T[T.id.str[0].isin(["B"]) | T.id.isin(["J63", "J64", "J65", "J66"])].d))
    n_sig = n_his = n_first = 0
    for d in days:
        kd = known[known.tc // 1440 == d]
        tfree = -1
        first = True
        for s in eng(D, d, p):
            if s["t"] < tfree:
                continue
            _, _, tx = resolve(D, s, d, p)
            tfree = tx
            n_sig += 1
            ok = any(s["side"] == k.dir and abs(s["t"] - k.tc) <= 10 and abs(s["entry"] - k.entry) <= 2 for k in kd.itertuples())
            n_his += ok
            if first:
                n_first += ok
                first = False
    return dict(days=len(days), signals=n_sig, his=n_his, first_is_his=n_first)


def step_induce():
    D = R.Data("XAUUSD")
    T = targets(D)
    t3 = T[T.id.str[0].isin(["B"]) | T.id.isin(["J63", "J64", "J65", "J66"])]
    print(f"targets: {len(T)} trades with exact entry/SL/TP ({len(t3)} Oct-Dec 3m boxes, {len(T) - len(t3)} Jun-Jul 5m/15m)")
    variants = []
    # family 1: single zigzag leg (anchor resets at each 50% retrace)
    for ml in (3, 4, 5):
        variants.append(("zigzag", dict(DEF, minleg=ml, maxleg=40, maxdur=999)))
    # family 2: multi-anchor, anchor = extreme of the last W minutes, fires once
    for W in (3, 15, 60):
        for ml in (3, 4):
            variants.append(("multi-anchor, once", dict(DEF, ma=1, wpre=W, minleg=ml, maxleg=60, maxdur=240)))
    # family 3: multi-anchor, re-arms after a new extreme; + structure-break filter sbmin
    for W in (3, 6, 15, 30):
        for ml in (3, 4, 5, 6, 8):
            for sb in (0, 30, 60, 120):
                variants.append(("multi-anchor, rearm", dict(DEF, ma=1, rearm=1, wpre=W, minleg=ml, maxleg=60, maxdur=240, sbmin=sb)))
    rows = []
    for fam, p in variants:
        h, X = replication(D, p, T)
        h3 = int(X[X.id.isin(t3.id)].hit.sum())
        pr = precision(D, dict(p, ws=8 * 60, we=12 * 60), T)
        rows.append(dict(family=fam, W=p.get("wpre", "-"), minleg=p["minleg"], sbmin=p.get("sbmin", 0), recall_all=f"{h}/{len(T)}",
                         recall_3m=f"{h3}/{len(t3)}", sig_per_day=round(pr["signals"] / pr["days"], 2),
                         precision=f"{pr['his']}/{pr['signals']}", first_signal_is_his=f"{pr['first_is_his']}/{pr['days']}"))
    G = pd.DataFrame(rows)
    print(f"variants tried: {len(G)}")
    print(G.to_string())
    print("\nChosen replica:", {k: REPLICA[k] for k in ("wpre", "minleg", "maxleg", "maxdur", "sbmin", "f", "ws", "we")})
    h, X = replication(D, REPLICA, T, verbose=True)
    print("recall:", h, "/", len(T), " precision (08:00-12:00):", precision(D, dict(REPLICA, we=12 * 60), T))
    return G, X


# --------------------------------------------------------------------------------------------
# Step 5: improvement search on TRAIN only, frozen winner evaluated ONCE on TEST
# --------------------------------------------------------------------------------------------
_W = {}


def _imp_work(args):
    name, p = args
    D = _W["D"]
    T, Dd = run_days(D, p, *TRAIN)
    _, res = summarize(T, Dd, name)
    return dict(name=name, **{k: v for k, v in p.items() if k in IMP_KEYS}, **res)


IMP_KEYS = ["bias", "we_first", "minleg", "sbmin", "f", "max_att", "rb", "same_dir", "buf"]


def step_improve():
    import itertools
    from multiprocessing import Pool
    D = R.Data("XAUUSD")
    _W["D"] = D
    grid = []
    for bias, wf, ml, sb, f, ma in itertools.product(["none", "lastH1", "prevH1", "struct", "msswin"], [10 * 60, 11 * 60, 12 * 60],
                                                    [4.0, 6.0, 8.0], [30, 60], [0.5, 0.618], [1, 2, 4]):
        p = dict(REPLICA, bias=bias, we_first=wf, minleg=ml, sbmin=sb, f=f, max_att=ma)
        grid.append((f"g{len(grid)}", p))
    for rb, sd, buf in itertools.product(["none", "lastH1"], [False, True], [0.0, 0.5]):
        p = dict(REPLICA, rb=rb, same_dir=sd, buf=buf)
        grid.append((f"re{len(grid)}", p))
    with Pool(os.cpu_count()) as pool:
        G = pd.DataFrame(pool.map(_imp_work, grid, chunksize=4))
    n_var = len(G)
    base = G.iloc[-8] if False else None
    print(f"variants evaluated on TRAIN: {n_var}")
    print(f"share with avgR>0: {100 * (G.avgR > 0).mean():.1f}%  median avgR {G.avgR.median():+.3f}  "
          f"expected best |t| under null ~{math.sqrt(2 * math.log(n_var)):.2f}")
    for k in IMP_KEYS:
        print(f"  {k:<9}", G.groupby(k).avgR.median().round(3).to_dict())
    el = G[G.n >= 150].sort_values("avgR", ascending=False)
    cols = ["name"] + IMP_KEYS + ["n", "win", "avgR", "t", "green", "worst", "mdd", "fail"]
    print("top 12 on TRAIN (n>=150, by flat avgR):")
    print(el[cols].head(12).round(3).to_string())
    win = el.iloc[0]
    p_best = dict(grid[int(win["name"][1:]) if win["name"].startswith("g") else int(win["name"][2:])][1])
    # one-trade-a-day version of the winner (the user's '1:1 in and out, done for the day')
    one = el[el.max_att == 1].iloc[0]
    p_one = dict(grid[int(one["name"][1:])][1])
    print("\nFROZEN (chosen on TRAIN):")
    for lab, p in (("REPLICA", REPLICA), ("BEST", p_best), ("BEST 1-trade/day", p_one)):
        print(f" {lab}: " + ", ".join(f"{k}={p.get(k)}" for k in IMP_KEYS))
        for per, (a, b) in (("TRAIN", TRAIN), ("TEST", TEST)):
            T, Dd = run_days(D, p, a, b)
            print("   " + summarize(T, Dd, per)[0])
    G.to_csv(os.path.join(ROOT, "findings", "replica_improve_grid.csv.gz"), index=False) if False else None
    return G


def plot_day(D, ds, p, path, his=None):
    """3m chart 06:00-13:00 chart time with the replica's trades (and his known trades as markers)."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    d = R.dnum(ds)
    base = d * 1440
    B = D.bars[3]
    j0, j1 = np.searchsorted(B["t"], [base + 6 * 60, base + 13 * 60])
    H = D.bars[60]
    k0, k1 = np.searchsorted(H["t"], [base - 12 * 60, base + 14 * 60])
    fig, ax = plt.subplots(1, 2, figsize=(17, 6.5), gridspec_kw=dict(width_ratios=[1, 2]))
    for a, X, a0, a1, w in ((ax[0], H, k0, k1, 20), (ax[1], B, j0, j1, 1)):
        for j in range(a0, a1):
            o, h, l, c, t = X["o"][j], X["h"][j], X["l"][j], X["c"][j], X["t"][j] - base
            col = "#2e7d32" if c >= o else "#c62828"
            a.vlines(t + (30 if w == 20 else 1.5), l, h, color=col, lw=1)
            a.add_patch(plt.Rectangle((t + (10 if w == 20 else 0.5), min(o, c)), 40 if w == 20 else 2, max(abs(c - o), 1e-6), color=col))
    tr = day_trades(D, d, p)
    for x in tr:
        x0, x1 = x["t"] - base, x["t_exit"] - base
        ax[1].hlines(x["entry"], x0, x1, color="k")
        ax[1].hlines(x["sl"], x0, x1, color="#c62828", ls="--")
        ax[1].hlines(x["tp"], x0, x1, color="#1565c0", ls="--")
        ax[1].annotate(f"{x['att']}:{'B' if x['side'] == 1 else 'S'} {x['r']:+.2f}R", (x0, x["entry"]), fontsize=9)
        if not np.isnan(x.get("A", np.nan)):
            ax[1].plot([x["tA"] - base, x["tB"] - base], [x["A"], x["B"]], color="orange", lw=1.5)
    for (tt, side, e) in (his or []):
        ax[1].plot(tt - base, e, marker="^" if side == 1 else "v", color="purple", ms=11)
    for a in ax:
        a.axvline(8 * 60, color="grey", lw=0.8)
        xt = a.get_xticks()
        a.set_xticks(xt)
        a.set_xticklabels([f"{int(v) // 60 % 24:02d}:{int(v) % 60:02d}" for v in xt], rotation=45)
        a.grid(alpha=0.3)
    ax[1].set_xlim(6 * 60, 13 * 60)
    ax[0].set_title(f"{ds} 1H (chart UTC+1)")
    ax[1].set_title(f"{ds} 3m: replica trades (orange = impulse leg, purple = his known entries)")
    fig.tight_layout()
    fig.savefig(path, dpi=80)
    plt.close(fig)


def step_context():
    """Adds market-context columns to his_trades_clean.csv for every aligned XAUUSD trade."""
    D = R.Data("XAUUSD")
    P = Px("XAUUSD")
    df = load_clean()
    H1 = D.bars[60]
    new = {k: [] for k in ("entry_chart", "leg_anchor", "leg_anchor_chart", "leg_end", "leg_end_chart", "leg_pts", "leg_min",
                           "entry_fib", "sl_minus_anchor", "tp_minus_end", "leg_end_extreme_age_min", "lastH1_dir",
                           "h1_struct", "h1_0700_dir", "risk_over_dailyATR", "range60_pts", "ctx_fit")}
    for _, r in df.iterrows():
        vals = dict.fromkeys(new, np.nan)
        if r.symbol == "XAUUSD" and isinstance(r.aligned_utc, str) and not pd.isna(r.entry):
            te = tmin(r.aligned_utc)
            tc = te + R.OFFSET_MIN
            d = tc // 1440
            s_, E = int(r.dir), r.entry
            ie = np.searchsorted(P.t, te)
            vals["entry_chart"] = tstr(tc)[11:]
            best = None
            for L in (15, 30, 45, 60, 90, 120, 180, 240):
                i0 = np.searchsorted(P.t, te - L)
                hh, ll = P.h[i0:ie + 1], P.l[i0:ie + 1]
                if s_ == -1:
                    j = int(np.argmin(ll)); end = ll[j]; ja = int(np.argmax(hh[:j + 1])); anc = hh[ja]
                else:
                    j = int(np.argmax(hh)); end = hh[j]; ja = int(np.argmin(ll[:j + 1])); anc = ll[ja]
                if anc == end:
                    continue
                err = (abs(r.sl - anc) if not pd.isna(r.sl) else 0) + (abs(r.tp - end) if not pd.isna(r.tp) else 0)
                if pd.isna(r.sl) and pd.isna(r.tp):
                    err = -abs(anc - end) if L == 60 else 1e9  # no levels: report the 60-min leg
                if best is None or err < best[0]:
                    best = (err, anc, end, P.t[i0 + ja], P.t[i0 + j])
            if best:
                _, anc, end, ta, tb = best
                vals.update(leg_anchor=round(anc, 2), leg_end=round(end, 2), leg_anchor_chart=tstr(ta + 60)[11:],
                            leg_end_chart=tstr(tb + 60)[11:], leg_pts=round(abs(anc - end), 2), leg_min=int(tb - ta),
                            entry_fib=round((E - end) / (anc - end), 2),
                            sl_minus_anchor=round((r.sl - anc) if not pd.isna(r.sl) else np.nan, 2),
                            tp_minus_end=round((r.tp - end) if not pd.isna(r.tp) else np.nan, 2))
                vals["leg_end_extreme_age_min"] = extreme_age(D, dict(side=s_, B=end, tB=int(tb + 60)))
                if not pd.isna(r.sl) and not pd.isna(r.tp):
                    vals["ctx_fit"] = "SL=leg start, TP=leg end, entry=50%" if abs(vals["sl_minus_anchor"]) <= 1.5 and abs(vals["tp_minus_end"]) <= 1.5 else "no"
            j = np.searchsorted(H1["t"], tc // 60 * 60) - 1
            vals["lastH1_dir"] = int(np.sign(H1["c"][j] - H1["o"][j])) * s_  # +1 = same as trade
            if d in D.D.index:
                vals["h1_struct"] = int(D.D.struct[d]) * s_
                vals["h1_0700_dir"] = int(D.D.prevH1[d]) * s_
                vals["risk_over_dailyATR"] = round(abs(E - r.sl) / D.D.atr[d], 3) if not pd.isna(r.sl) else np.nan
            i0 = np.searchsorted(P.t, te - 60)
            vals["range60_pts"] = round(P.h[i0:ie].max() - P.l[i0:ie].min(), 2) if ie > i0 else np.nan
        for k in new:
            new[k].append(vals[k])
    for k, v in new.items():
        df[k] = v
    df.to_csv(os.path.join(FIND, "his_trades_clean.csv"), index=False)
    X = df[df.ctx_fit.notna()]
    print(X[["id", "entry_chart", "dir", "entry", "sl", "tp", "leg_anchor", "leg_end", "leg_pts", "leg_min", "entry_fib",
             "sl_minus_anchor", "tp_minus_end", "leg_end_extreme_age_min", "lastH1_dir", "h1_struct", "ctx_fit"]].to_string())
    print("fit:", X.ctx_fit.value_counts().to_dict())
    print("with lastH1 (same dir share):", (X.lastH1_dir == 1).mean().round(2), " h1_struct same:", (X.h1_struct == 1).mean().round(2))


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "all"
    steps = {"clean": step_clean, "context": step_context, "charts": step_charts, "induce": step_induce, "backtest": step_backtest, "improve": step_improve}
    if cmd == "all":
        for f in steps.values():
            f()
    else:
        steps[cmd]()
