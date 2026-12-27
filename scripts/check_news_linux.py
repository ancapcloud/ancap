import unittest
from datetime import datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from zoneinfo import ZoneInfo
from news_linux import schedule, moltbook


class TestLinux(unittest.TestCase):
    def test_calendar(self):
        for month in (1, 7):
            start = datetime(2026, month, 1, tzinfo=ZoneInfo("Europe/Berlin"))
            ticks = [schedule(start+timedelta(minutes=30*i)) for i in range(48)]
            self.assertEqual([x[1] for x in ticks if x], [32, -1, *range(10), 16])
            self.assertEqual(ticks[1][0].date(), start.date()-timedelta(days=1))

    @patch.dict("os.environ", MOLTBOOK_API_TOKEN="test")
    @patch("urllib.request.build_opener")
    def test_pending(self, opener):
        response = opener.return_value.open.return_value.__enter__.return_value
        response.read.return_value = b'{"post":{"id":"a","verification_status":"pending"}}'
        with TemporaryDirectory() as tmp:
            receipt = Path(tmp)/"receipt.txt"
            row = dict(topic="ai", title="Example", summary="Demo", sources=["https://example.com"])
            with self.assertRaises(RuntimeError):
                moltbook(row, receipt)
            self.assertEqual(receipt.read_text(), "")
            self.assertEqual(receipt.with_suffix(".review").read_text(), "a")


if __name__ == "__main__":
    unittest.main()
