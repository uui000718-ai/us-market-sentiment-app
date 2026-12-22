import unittest
from datetime import date, datetime
from tempfile import TemporaryDirectory
from pathlib import Path

import app
import dip_strategy as dip
import signal_study as study
import research


class StrategyTests(unittest.TestCase):
    def test_display_precision_does_not_turn_30_into_a_signal(self):
        for value in [29.9998, 30.0002]:
            d = dip.evaluate([100.] * 251 + [93.], [value] * 252, [37.] * 252, 251)
            self.assertFalse(d["eligible"])
            self.assertEqual(d["parts"][1]["points"], 0)

    def test_bear_market_confirmation_required_even_above_threshold(self):
        prices = [100.] * 250 + [82., 80.]
        fear = [18.] * 250 + [40., 39.]
        r = dip.rsi6(prices)
        d = dip.evaluate(prices, r, fear, 251)
        self.assertEqual(d["score"], 75)
        self.assertFalse(d["eligible"])
        self.assertEqual(d["recommendation"], "观望")
        prices[-1], fear[-1] = 83., 37.
        d = dip.evaluate(prices, dip.rsi6(prices), fear, 251)
        self.assertTrue(d["eligible"])
        self.assertEqual(d["score"], 85)
        self.assertEqual(sum(x["points"] for x in d["parts"]), d["score"])

    def test_relative_spike_no_forward_leakage(self):
        prices = [100.] * 252
        vix = [18.] * 251 + [22.]
        r = dip.rsi6(prices)
        d = dip.evaluate(prices, r, vix, 251)
        self.assertEqual(d["parts"][2]["points"], 15)
        self.assertFalse(d["eligible"])
        self.assertEqual(d, dip.evaluate(prices+[10.], r+[0], vix+[50.], 251))
        vix[245] = None
        self.assertIsNone(dip.evaluate(prices, r, vix, 251)["score"])

    def test_stretch_and_rsi_are_calculated_as_of_close(self):
        c = [100 + i % 7 for i in range(252)]
        v = [20.] * 249 + [22.] * 3
        r = dip.rsi6(c)
        self.assertAlmostEqual(r[-1], app.wilder_rsi(c, 6))
        self.assertEqual(dip.evaluate(c, r, v, 251)["parts"][2]["points"], 15)
        self.assertEqual(dip.latest_session(date(2026, 11, 26)), "2026-11-25")
        self.assertEqual(dip.latest_session(date(2026, 4, 5)), "2026-04-02")

    def test_live_and_history_share_rules_and_reject_stale(self):
        days = [str(i) for i in range(251)] + ["2026-12-21"]
        c, v = [100.] * 251 + [90.], [20.] * 251 + [35.]
        series = {"QQQ":{"closes": c, "dates": days}, "^VIX":{"closes": v, "dates": days}}
        now = datetime(2026, 12, 21, 17, tzinfo=app.EASTERN)
        self.assertEqual(app.daily_decision(series, now), dip.evaluate(c, dip.rsi6(c), v, 251))
        self.assertIsNone(app.daily_decision(series, now.replace(day=22))["score"])

    def test_next_open_weekly_comparison_no_partial_windows(self):
        bars = [(str(i), 100 if i <= 5 else 120, 90 if i < 10 else 120) for i in range(11)]
        gain, low, dca = study.outcome(bars, 0, 10)
        self.assertAlmostEqual(gain, 20)
        self.assertAlmostEqual(low, -10)
        self.assertAlmostEqual(dca, 10)
        self.assertIsNone(study.outcome(bars, 1, 10))
        self.assertEqual(list(study.spaced([0,1,9,10,15],10)), [0,10])

    def test_history_excludes_old_or_early_records(self):
        bars = [(f"2026-12-{i:02}", 100, 95) for i in range(1, 10)]
        events = [{"market_date": bars[i][0], "recorded_at": bars[i][0] + "T" + t,
                   "version": version, "decision_score": 70} for i,(version,t) in enumerate([
                       ("v1","22:00:00Z"), (dip.VERSION,"08:00:00Z"), (dip.VERSION,"22:00:00Z")])]
        details, stats = study.track(bars, events)
        self.assertTrue(details[bars[1][0]]["status"])
        self.assertEqual(stats[5]["all"]["n"], 1)
        self.assertEqual(stats[5]["legacy"]["n"], 1)
        self.assertEqual(stats[20]["all"]["n"], 0)
        self.assertEqual(stats[5]["regular"]["loss5"], 100)

    def test_rolloff_keeps_episode_start_and_versions(self):
        with TemporaryDirectory() as temp:
            path = Path(temp) / "signals.json"
            def record(day, version):
                return app.update_buy_signal_history({
                    "market_date": day, "generated_at": day+"T22:00:00Z",
                    "decision": {"recommendation": "建议买入", "version": version, "score": 70},
                }, path, window_days=2)
            self.assertEqual(record("2026-12-01", "v1")[0]["version"], "v1")
            self.assertEqual(len(record("2026-12-02", dip.VERSION)), 2)
            self.assertEqual(len(record("2026-12-03", dip.VERSION)), 1)
            self.assertEqual(record("2026-12-04", dip.VERSION), [])

    def test_breadth_missing_or_insufficient_never_counts_as_down(self):
        series = [(str(i), None, i+1) for i in range(210)]
        days = [s[0] for s in series]
        b = research.breadth_data([series]*9+[series[-40:]], days)
        self.assertEqual(b["windows"][50], {"above":9,"valid":9,"pct":100})
        self.assertEqual(b["common"], 9)
        self.assertIsNone(research.breadth_data([series, None], days)["windows"][20]["pct"])

    def test_volatility_requires_same_session(self):
        self.assertIsNone(research.implied("2026-12-21", 17, {"2026-12-20":30}, {})["ratio"])
        v = research.implied("d", 17, {"d":23}, {"d":20})
        self.assertEqual(v["spread"], 6)
        self.assertEqual(v["ratio"], 0.85)
        self.assertIsNone(v["pct"])
