import unittest
from unittest.mock import patch
import pandas as pd
from app import scoring


class WeekendScoringTests(unittest.TestCase):
    def test_only_recorded_absences_reduce_weekend_score(self):
        attendance = pd.DataFrame([
            {"이름": "김가현", "일정명": "주말 조모임 1", "상태": "출석"},
            {"이름": "김가현", "일정명": "주말 조모임 2", "상태": "결석"},
        ])
        with patch.object(scoring, "load_csv", return_value=attendance):
            result = scoring.get_weekend_meeting_status("김가현")
        self.assertEqual(result["absences"], 1)
        self.assertEqual(result["score"], 0.5)
        self.assertEqual([event["status"] for event in result["events"][:3]], ["출석", "결석", "미정"])


if __name__ == "__main__":
    unittest.main()
