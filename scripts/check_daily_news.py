import json
import os
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import news_task as task


class TestNews(unittest.TestCase):
    def setUp(self):
        self.end = datetime.fromisoformat("2026-12-26T07:00:00+00:00")
        self.rows = [dict(title=f"Event{i} company{i} reports milestone{i}",
                          topic="ai" if i % 2 else "crypto", summary="Example. " * 10,
                          published=self.end.isoformat(),
                          sources=[f"https://site{j}.example/{i}" for j in range(i+1)])
                     for i in range(10)]

    def test_order_and_duplicates(self):
        self.assertEqual(task.rank(self.rows, self.end)[:3], self.rows[::-1][:3])
        self.rows[0] = self.rows[1]
        with self.assertRaises(ValueError):
            task.rank(self.rows, self.end)

    def test_delivery(self):
        with tempfile.TemporaryDirectory() as folder:
            day = "2026-12-26"
            state = Path(folder) / day
            state.mkdir()
            (state / "edition.json").write_text(json.dumps(self.rows))
            def send(args, **kw):
                Path(args[-1]).write_text("ok")
            with patch.object(sys, "argv", ["task", day, self.end.isoformat(), folder, "0"]), \
                    patch.dict(os.environ, TELEGRAM_BOT_TOKEN="test"), \
                    patch.object(task, "load_env"), patch.object(task.time, "time") as clock, \
                    patch.object(task, "telegram", return_value="1") as tg, \
                    patch("subprocess.run", side_effect=send) as mb:
                for i in range(48):
                    sys.argv[-1] = str(i)
                    clock.return_value = i * 1800
                    task.main()
                    task.main()
                    self.assertEqual(tg.call_count, min(i + 1, 10))
                    self.assertEqual(mb.call_count, i // 16 + 1)
                self.assertEqual((tg.call_count, mb.call_count), (10, 3))

    def test_history(self):
        old = [task.fingerprints(self.rows[0])]
        self.assertTrue(task.repeated(dict(self.rows[0], sources=["https://another.example/abc"]), old))
        self.assertTrue(task.repeated(dict(self.rows[1], sources=["https://www.site0.example/0/?utm=x"]), old))
        self.assertFalse(task.repeated(self.rows[1], old))


    def test_query_identity(self):
        first = dict(self.rows[0], sources=["https://publisher.example/article?id=101"])
        other = dict(self.rows[1], sources=["https://publisher.example/article?id=102"])
        self.assertEqual(len(task.rank([first, other] + self.rows[2:], self.end)), 10)
        self.assertFalse(task.repeated(other, [task.fingerprints(first)]))


if __name__ == "__main__":
    unittest.main()
