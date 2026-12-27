"""固定轨迹的结构与事实都应能单独验证。"""

import unittest
from unittest.mock import patch

import compaction_demo as demo


class CompactionTests(unittest.TestCase):
    def test_last_completed_pair_and_invalid_histories(self):
        task, call1, result1, call2, result2, *_ = demo.fixture()
        history = [task, call1, call2, result2, result1]
        self.assertEqual(demo.views(history)["clear_and_summarize"][-2:], [call1, result1])
        for broken in ([task], [task, call1], [task, result1], history + [call1], history + [result1]):
            with self.assertRaises(ValueError):
                demo.views(broken)

    def test_wrong_page_or_reversed_fact_fails(self):
        for change in (
            {"evidence": {"path": "tests/test_scores.py", "offset": 999}},
            {"confirmed": "The caller forbids returning None."},
        ):
            with patch.dict(demo.SUMMARY, change), self.assertRaisesRegex(ValueError, "checkpoint"):
                demo.main()

    def test_changed_source_fails(self):
        history = demo.fixture()
        history[2]["text"] = "The function raises KeyError when the name is missing."
        with patch.object(demo, "fixture", return_value=history), self.assertRaisesRegex(ValueError, "checkpoint"):
            demo.main()


if __name__ == "__main__":
    unittest.main()
