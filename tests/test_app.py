import tempfile
import unittest
import io
import json
from datetime import date, datetime
from pathlib import Path
from unittest.mock import patch
from zoneinfo import ZoneInfo

import app


class SentimentTests(unittest.TestCase):
    def test_official_naaim_public_table_preserves_delayed_survey_dates(self):
        records = [
            ("08/05/2026", "82.55"), ("08/26/2026", "102.66"),
            ("08/12/2026", "95.52"), ("08/19/2026", "94.49"),
            ("12/30/2026", "199.00"), ("08/26/2026", "0.0"),
        ]
        body = "<table><tr><th>Date</th><th>NAAIM Number</th></tr>" + "".join(
            f"<tr><td>{day}</td><td>{val}</td></tr>" for day, val in records
        ) + "</table>"
        result = app.parse_naaim_public_table(body, as_of=date(2026, 12, 2))
        self.assertEqual(result["date"], "2026-08-26")
        self.assertEqual(result["exposure"], 102.66)
        self.assertAlmostEqual(result["four_week_average"], 93.805)
        self.assertFalse(app.buy_signal_fresh(result, as_of=date(2026, 12, 2))[0])
        self.assertEqual(app.build_decision({"naaim": result}, {}, {}, as_of=date(2026, 12, 2))["available_indicators"], 0)
        incomplete = app.parse_naaim_public_table(body.replace("08/12/2026", "07/01/2026"), as_of=date(2026, 12, 2))
        self.assertIsNone(incomplete["four_week_average"])

    def test_yahoo_rejects_incomplete_vix_and_future_daily_bars(self):
        ny = ZoneInfo("America/New_York")
        stamps = [datetime(2026, 12, day, hour, tzinfo=ny).timestamp()
                  for day, hour in [(2, 9), (1, 3)]]
        stamps.append(datetime(2026, 11, 30, 9, 30, tzinfo=ny).timestamp())
        data = {"timestamp": stamps, "indicators": {"quote": [{"close": [31, 36, 24]}]}}
        for hour, minute in [(6, 12), (16, 0), (16, 29)]:
            result = app.closed_yahoo_history(data, "^VIX", datetime(2026, 12, 1, hour, minute, tzinfo=ny))
            self.assertEqual(result["dates"], ["2026-11-30"])
            self.assertEqual(result["closes"], [24])
        after = app.closed_yahoo_history(data, "^VIX", datetime(2026, 12, 1, 16, 30, tzinfo=ny))
        self.assertEqual(after["dates"], ["2026-11-30", "2026-12-01"])
        self.assertEqual(after["closes"], [24, 36])

    def test_market_date_requires_matching_vix_and_qqq_not_other_sources(self):
        data = {"^VIX": {"dates": ["2026-11-30"]}, "QQQ": {"dates": ["2026-11-30"]},
                "^NDX": {"dates": ["2026-12-01"]}}
        self.assertEqual(app.shared_decision_date(data), "2026-11-30")
        data["QQQ"]["dates"] = ["2026-11-27"]
        self.assertIsNone(app.shared_decision_date(data))
        self.assertIsNone(app.shared_decision_date({"^VIX": data["^VIX"]}))

    def test_missing_matching_date_does_not_overwrite_buy_history(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "signals.json"
            day = datetime.now(app.EASTERN).date().isoformat()
            app.update_buy_signal_history({"market_date": day, "decision": {"recommendation": "建议买入"}}, path)
            saved = path.read_bytes()
            events = app.update_buy_signal_history({"market_date": None, "decision": {"recommendation": "观望"}}, path)
            self.assertEqual(path.read_bytes(), saved)
            self.assertEqual([e["market_date"] for e in events], [day])

    def test_aaii_prefers_current_official_history_table(self):
        page = b"""
        <table><tr><th>Reported Date</th><th>Bullish</th><th>Neutral</th><th>Bearish</th></tr>
        <tr><td>Aug 5</td><td>37.0%</td><td>25.0%</td><td>38.0%</td></tr></table>
        """
        with patch("app.http_bytes", return_value=page) as mocked:
            result = app.fetch_aaii()
        self.assertEqual(mocked.call_count, 1)
        self.assertEqual(result["bullish"], 37.0)
        self.assertEqual(result["neutral"], 25.0)
        self.assertEqual(result["bearish"], 38.0)
        self.assertEqual(result["source"], "AAII官方历史结果页")

    def test_demo_report_is_complete(self):
        report = app.collect(demo=True)
        self.assertEqual(report["available_indicators"], 6)
        self.assertGreaterEqual(report["score"], 0)
        self.assertLessEqual(report["score"], 100)
        cftc = next(item for item in report["indicators"] if item["name"] == "cftc_positioning")
        self.assertEqual(cftc["weight"], 0)
        self.assertEqual(report["decision"]["total_indicators"], 5)

    def test_utf8_split_respects_limit(self):
        parts = app.split_utf8("标题\n" + "美股情绪" * 100, max_bytes=80)
        self.assertGreater(len(parts), 1)
        self.assertTrue(all(len(part.encode("utf-8")) <= 80 for part in parts))

    def test_save_report(self):
        with tempfile.TemporaryDirectory() as folder, patch.dict("os.environ", {"DATA_DIR": folder}):
            path = app.save_report(app.collect(demo=True))
            self.assertEqual(path, Path(folder) / "latest.json")
            self.assertTrue(path.exists())
            self.assertIn("buy_signal_history", json.loads(path.read_text(encoding="utf-8")))

    def test_buy_signal_history_records_only_transitions_within_180_days(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "signals.json"

            def report(day, recommendation, score):
                return {
                    "market_date": day,
                    "generated_at": f"{day}T12:00:00+00:00",
                    "decision": {
                        "recommendation": recommendation,
                        "score": score,
                        "triggers": [{"direction": "buy", "reason": "测试买入原因"}] if "买入" in recommendation else [],
                    },
                }

            app.update_buy_signal_history(report("2025-12-01", "建议买入", 25), path)
            app.update_buy_signal_history(report("2026-06-01", "观望", 0), path)
            app.update_buy_signal_history(report("2026-06-02", "建议买入", 30), path)
            events = app.update_buy_signal_history(report("2026-06-03", "强烈买入", 55), path)
            self.assertEqual([item["market_date"] for item in events], ["2026-06-02"])
            stored = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(stored["window_days"], 180)
            self.assertNotIn("2025-12-01", [item["market_date"] for item in stored["records"]])

    def test_serverchan_payload_and_response(self):
        response = io.BytesIO(b'{"code":0,"message":"ok"}')
        response.__enter__ = lambda value: value
        response.__exit__ = lambda *args: None
        environment = {"SERVERCHAN3_TITLE": "测试日报", "SERVERCHAN3_TAGS": "美股|测试"}
        with patch.dict("os.environ", environment), patch("app.urlopen", return_value=response) as mocked:
            app.send_serverchan("## test", "sctp123tSecretKey")
        request = mocked.call_args.args[0]
        self.assertEqual(request.method, "POST")
        self.assertEqual(request.full_url, "https://123.push.ft07.com/send/sctp123tSecretKey.send")
        payload = app.json.loads(request.data)
        self.assertEqual(payload["title"], "测试日报")
        self.assertEqual(payload["desp"], "## test")
        self.assertEqual(payload["tags"], "美股|测试")

    def test_serverchan_rejects_invalid_sendkey(self):
        with self.assertRaises(ValueError):
            app.send_serverchan("test", "invalid-key")

    def test_report_types(self):
        report = app.collect(demo=True)
        self.assertNotIn("VIX 波动率", app.render_report(report, "brief"))
        standard = app.render_report(report, "standard")
        self.assertIn("| AAII 投资者情绪 |", standard)
        self.assertIn("4周均值 78.60", standard)
        self.assertRegex(standard, r"RSI6 \d+\.\d{2} / RSI14 \d+\.\d{2} / RSI21 \d+\.\d{2}")
        self.assertNotRegex(standard, r"\bRSI1\b")
        self.assertIn("买入决策", standard)
        self.assertIn("触发理由", standard)
        self.assertIn("美东时间", standard)
        self.assertIn("纳斯达克100 52周位置", standard)
        self.assertTrue("距52周收盘高点回撤" in standard or "创52周收盘新高" in standard)
        self.assertEqual(standard.count("市场情绪温度"), 1)
        self.assertIn("当前值", app.render_report(report, "full"))
        self.assertIn("市场情绪温度", app.render_report(report, "custom"))

    def test_wilder_rsi_for_rising_series(self):
        self.assertEqual(app.wilder_rsi([float(value) for value in range(1, 30)]), 100.0)
        self.assertEqual(app.wilder_rsi([3.0, 2.0], period=1), 0.0)

    def test_short_qqq_history_keeps_existing_rsi_and_omits_rsi21(self):
        original = app.demo_history

        def short_qqq(symbol, *args, **kwargs):
            return original(symbol, days=15) if symbol == "QQQ" else original(symbol, *args, **kwargs)

        with patch("app.demo_history", side_effect=short_qqq):
            report = app.collect(demo=True)
        qqq = next(item for item in report["indicators"] if item["name"] == "qqq_rsi")
        self.assertRegex(qqq["value"], r"^RSI6 \d+\.\d{2} / RSI14 \d+\.\d{2} / RSI21 —$")
        self.assertEqual(report["legacy_decision"]["available_indicators"], 5)
        self.assertIsNone(report["decision"]["score"])

    def test_fifty_two_week_position(self):
        drawdown = app.fifty_two_week_position([100.0, 120.0, 110.0])
        self.assertFalse(drawdown["is_new_high"])
        self.assertEqual(drawdown["latest"], 110.0)
        self.assertEqual(drawdown["high"], 120.0)
        self.assertAlmostEqual(drawdown["drawdown_pct"], 8.333333, places=5)

        new_high = app.fifty_two_week_position([100.0, 120.0, 121.0])
        self.assertTrue(new_high["is_new_high"])
        self.assertEqual(new_high["latest"], 121.0)
        self.assertEqual(new_high["high"], 121.0)
        self.assertEqual(new_high["drawdown_pct"], 0.0)

    def test_weighted_decision_rules_and_reasons(self):
        self.assertEqual(app.DECISION_WEIGHTS, {
            "aaii": 20,
            "ndx_forward_pe": 10,
            "naaim": 20,
            "vix": 25,
            "qqq_rsi": 25,
        })
        source_data = {
            "aaii": {"date": "2026-08-05", "bullish": 49.0, "bearish": 30.0},
            "ndx_pe": {"date": "2026-08-05", "forward_pe": 22.5},
            "naaim": {"date": "2026-08-05", "exposure": 69.0, "four_week_average": 96.0},
        }
        histories = {"^VIX": {"closes": [36.0]}}
        decision = app.build_decision(source_data, histories, {1: 0.0, 6: 18.0, 14: 19.5}, as_of=date(2026, 8, 5))
        self.assertEqual(decision["recommendation"], "强烈买入")
        self.assertTrue(decision["extreme_oversold"])
        self.assertNotIn("全仓", str(decision))
        self.assertEqual(decision["buy_triggers"], 4)
        self.assertEqual(decision["sell_triggers"], 2)
        reasons = "\n".join(item["reason"] for item in decision["triggers"])
        self.assertIn("预估市盈率 22.50x < 23x", reasons)
        self.assertIn("AAII看涨 49.0% > 45%", reasons)
        self.assertIn("NAAIM 4周均值 96.00 > 95", reasons)
        self.assertIn("VIX 36.00 > 35", reasons)
        self.assertIn("QQQ RSI6 18.00 ≤ 20", reasons)

    def test_aaii_bearish_near_45_triggers_buy(self):
        decision = app.build_decision(
            {"aaii": {"date": "2026-08-05", "bullish": 31.0, "bearish": 42.3}},
            {},
            {},
            as_of=date(2026, 8, 5),
        )
        self.assertEqual(decision["buy_triggers"], 1)
        self.assertEqual(decision["sell_triggers"], 0)
        self.assertEqual(decision["triggers"][0]["direction"], "buy")
        self.assertIn("42.3% 位于42%–45%", decision["triggers"][0]["reason"])

    def test_aaii_bullish_above_45_sells_and_bearish_above_45_buys(self):
        bullish = app.build_decision(
            {"aaii": {"date": "2026-08-05", "bullish": 46.0, "bearish": 30.0}}, {}, {}, as_of=date(2026, 8, 5)
        )
        self.assertEqual(bullish["sell_triggers"], 1)
        self.assertLess(bullish["score"], 0)
        self.assertIn("AAII看涨 46.0% > 45%", bullish["triggers"][0]["reason"])

        bearish = app.build_decision(
            {"aaii": {"date": "2026-08-05", "bullish": 30.0, "bearish": 46.0}}, {}, {}, as_of=date(2026, 8, 5)
        )
        self.assertEqual(bearish["buy_triggers"], 1)
        self.assertEqual(bearish["sell_triggers"], 0)
        self.assertGreater(bearish["score"], 0)
        self.assertIn("AAII看跌 46.0% > 45%（强买入）", bearish["triggers"][0]["reason"])

    def test_stale_aaii_and_pe_do_not_trigger_buy(self):
        decision = app.build_decision(
            {
                "aaii": {"date": "2026-07-28", "bullish": 30.0, "bearish": 46.0},
                "ndx_pe": {"date": "2026-07-28", "forward_pe": 22.0},
            },
            {},
            {},
            as_of=date(2026, 8, 5),
        )
        self.assertEqual(decision["buy_triggers"], 0)
        self.assertEqual(len(decision["suppressed_signals"]), 2)
        self.assertIn("AAII数据已8天", decision["suppressed_signals"][0])
        self.assertIn("预估市盈率数据已8天", decision["suppressed_signals"][1])

    def test_seven_day_old_data_can_still_trigger_buy(self):
        decision = app.build_decision(
            {
                "aaii": {"date": "2026-07-29", "bullish": 30.0, "bearish": 46.0},
                "ndx_pe": {"date": "2026-07-29", "forward_pe": 22.0},
            },
            {},
            {},
            as_of=date(2026, 8, 5),
        )
        self.assertEqual(decision["buy_triggers"], 2)
        self.assertEqual(decision["suppressed_signals"], [])

    def test_stale_naaim_is_display_only_and_excluded_from_decision(self):
        decision = app.build_decision(
            {"naaim": {"date": "2026-07-29", "exposure": 69.0, "four_week_average": 96.0}},
            {},
            {},
            as_of=date(2026, 8, 12),
        )
        self.assertEqual(decision["available_indicators"], 0)
        self.assertEqual(decision["buy_triggers"], 0)
        self.assertEqual(decision["sell_triggers"], 0)
        self.assertEqual(decision["score"], 0.0)
        self.assertIn("NAAIM数据已14天", decision["suppressed_signals"][0])
        self.assertIn("已停止参与综合判断", decision["suppressed_signals"][0])

    def test_macromicro_series_uses_latest_row(self):
        result = app.parse_macromicro_series({
            "series": [
                {"date": "2026-07-01", "val": 80.0},
                {"date": "2026-07-08", "val": 82.95},
            ]
        })
        self.assertEqual(result["date"], "2026-07-08")
        self.assertEqual(result["exposure"], 82.95)
        self.assertEqual(result["four_week_average"], 81.475)
        self.assertEqual(result["source"], "MacroMicro授权API")

    def test_manual_naaim_update_and_four_week_average(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "naaim.json"
            path.write_text(json.dumps({"records": [
                {"date": "2026-07-22", "exposure": 84.02},
                {"date": "2026-07-15", "exposure": 95.64},
                {"date": "2026-07-08", "exposure": 82.95},
            ]}), encoding="utf-8")
            app.update_manual_naaim(79.7, "2026-07-29", path)
            result = app.load_manual_naaim(path)
        self.assertEqual(result["date"], "2026-07-29")
        self.assertEqual(result["exposure"], 79.7)
        self.assertAlmostEqual(result["four_week_average"], 85.5775)
        self.assertEqual(result["source"], "GitHub手动记录")

    def test_cftc_reference_indicator_has_zero_weight(self):
        rows = [{
            "report_date_as_yyyy_mm_dd": "2026-07-28T00:00:00.000",
            "pct_of_oi_asset_mgr_long": "60.0",
            "pct_of_oi_asset_mgr_short": "10.0",
        }, {
            "report_date_as_yyyy_mm_dd": "2026-07-21T00:00:00.000",
            "pct_of_oi_asset_mgr_long": "55.0",
            "pct_of_oi_asset_mgr_short": "15.0",
        }]
        with patch("app.http_bytes", return_value=json.dumps(rows).encode("utf-8")):
            result = app.fetch_cftc_asset_manager_positioning()
        self.assertEqual(result["net_pct"], 50.0)
        self.assertEqual(result["four_week_average"], 45.0)
        self.assertEqual(result["three_year_percentile"], 100.0)

    def test_naaim_reminder_uses_beijing_friday(self):
        friday = datetime(2026, 8, 7, 8, 47, tzinfo=ZoneInfo("Asia/Shanghai"))
        reminder = app.naaim_update_reminder({"date": "2026-07-29"}, friday)
        self.assertIn("美东周四", reminder)
        self.assertIn("北京时间周五", reminder)
        fresh = app.naaim_update_reminder({"date": "2026-08-05"}, friday)
        self.assertIsNone(fresh)

    def test_serverchan_uid_must_match_sendkey(self):
        with self.assertRaises(ValueError):
            app.serverchan3_endpoint("sctp123tSecretKey", "456")


if __name__ == "__main__":
    unittest.main()
