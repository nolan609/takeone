import unittest
from unittest.mock import patch
from urllib.parse import parse_qs

from feedback import SUPPORT_EMAIL, open_report_problem, report_problem_url


class FeedbackTests(unittest.TestCase):
    def test_report_url_targets_support_email(self) -> None:
        url = report_problem_url().toString()
        self.assertTrue(url.startswith(f"mailto:{SUPPORT_EMAIL}?"), url)

    def test_report_url_has_prefilled_subject_and_body(self) -> None:
        url = report_problem_url().toString()
        params = parse_qs(url.split("?", 1)[1])
        self.assertIn("TakeOne", params["subject"][0])
        self.assertIn("problème", params["body"][0])

    def test_open_report_problem_uses_desktop_services(self) -> None:
        with patch("feedback.QDesktopServices.openUrl", return_value=True) as mocked:
            self.assertTrue(open_report_problem())
            mocked.assert_called_once()
            opened_url = mocked.call_args.args[0]
            self.assertIn(SUPPORT_EMAIL, opened_url.toString())


if __name__ == "__main__":
    unittest.main()
