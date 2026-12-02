from datetime import date, datetime, timezone
import unittest
from unittest.mock import patch

from scripts import fetch_macro_brief as brief


class MacroBriefTests(unittest.TestCase):
    def test_moves_to_next_calendar_year_and_cross_month_decision(self):
        body = """
        <h4>2026 FOMC Meetings</h4>
        <div class="fomc-meeting__month"><strong>December</strong></div>
        <div class="fomc-meeting__date">8-9*</div>
        <h4>2027 FOMC Meetings</h4>
        <div class="fomc-meeting__month">April/May</div>
        <div class="fomc-meeting__date">30-1</div>
        """
        self.assertEqual(brief.meeting_dates(body), [date(2026, 12, 9), date(2027, 5, 1)])
        self.assertEqual(brief.contract_for(date(2026, 12, 9), [date(2026, 12, 9)])[1], "ZQZ26.CBT")

    def test_uses_next_clean_month_for_late_meeting(self):
        day = date(2027, 1, 29)
        month, symbol = brief.contract_for(day, [day, date(2027, 3, 17)])
        self.assertEqual((month, symbol), (date(2027, 2, 1), "ZQG27.CBT"))
        self.assertEqual(brief.estimate(day, month, 96.25, 4.0)["delta_bp"], -25)
        with self.assertRaises(ValueError):
            brief.contract_for(day, [day, date(2027, 2, 14)])

    def test_distinguishes_a_meeting_month_average_from_post_meeting_rate(self):
        day = date(2026, 12, 9)
        monthly = (9 * 3.89 + 22 * 4.14) / 31
        out = brief.estimate(day, day.replace(day=1), 100 - monthly, 3.89)
        self.assertEqual((out["direction"], out["delta_bp"], out["implied_rate"]), ("hike", 25, 4.14))
        self.assertEqual(brief.estimate(day, day.replace(day=1), 96.11, 3.89)["direction"], "hold")

    def test_unavailable_sources_do_not_publish_a_guessed_expectation(self):
        now = datetime.fromisoformat("2026-12-02T02:00:00+00:00")
        prior = {"policy": {"as_of": "2026-11-30", "lower": 3.75, "upper": 4.0, "effr": 3.89}}
        with patch.object(brief, "fetch", side_effect=OSError("offline")):
            d = brief.collect(now, prior)
        self.assertTrue(d["partial"])
        self.assertTrue(d["policy"]["retained"])
        self.assertIsNone(d["expectation"])
        self.assertIsNone(d["meeting"])

    def test_news_does_not_mislabel_nominal_pce_spending_as_inflation(self):
        xml = b"""<rss><channel><item name="Personal Income and Outlays">
        <link>https://www.bea.gov/news/2026/release</link><pubDate>Wed, 25 Nov 2026 08:30:00 EST</pubDate>
        <data><main><current><infoDate>October 2026</infoDate><percentChange>+0.7</percentChange></current></main></data>
        </item></channel></rss>"""
        d = brief.news_items(xml, "BEA", datetime(2026, 12, 2, tzinfo=timezone.utc))
        self.assertEqual(d[0]["kind"], "pce")
        self.assertNotIn("0.7", d[0]["summary"])
        self.assertIsNone(brief.pce_year_over_year("PCE increased 0.3 percent."))
        self.assertEqual(brief.pce_year_over_year("<a>From the same month one year ago, the PCE price index for October increased 3.8 percent</a>."), "PCE 物价同比 +3.8%")
