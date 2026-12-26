import io
import json
import unittest
from unittest.mock import patch
import news_search


class TestSearch(unittest.TestCase):
    def test_collection(self):
        def answer(url, timeout):
            self.assertTrue(url.startswith("http://127.0.0.1:9080/search?"))
            self.assertIn("time_range=day", url)
            self.assertIn("categories=news", url)
            hits = [{"title": "Sample", "url": "https://example.org/" + str(i) + "?utm_source=test"}
                    for i in range(10)]
            hits.append({"title": "Bad", "url": "file:///test"})
            hits.append({"title": "Unique", "url": "https://example.org/" + str(client.open.call_count + 10)})
            return io.BytesIO(json.dumps({"results": hits}).encode())
        with patch("news_search.build_opener") as factory:
            client = factory.return_value
            client.open.side_effect = answer
            self.assertEqual(len(news_search.collect()), 18)
            self.assertEqual(client.open.call_count, 8)
            client.open.side_effect = OSError()
            with self.assertRaises(RuntimeError):
                news_search.collect()


if __name__ == "__main__":
    unittest.main()
