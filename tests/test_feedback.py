import unittest
from unittest.mock import MagicMock, patch
from urllib.parse import parse_qs

import feedback
from feedback import SUPPORT_EMAIL, contact_url, open_report_problem


class FeedbackTests(unittest.TestCase):
    def test_contact_url_targets_github_new_issue(self) -> None:
        url = contact_url().toString()
        self.assertTrue(
            url.startswith("https://github.com/nolan609/takeone/issues/new?"), url
        )
        params = parse_qs(url.split("?", 1)[1])
        self.assertIn("TakeOne", params["title"][0])
        self.assertIn("problème", params["body"][0])

    def test_contact_url_falls_back_to_mailto(self) -> None:
        with patch.object(feedback, "GITHUB_NEW_ISSUE_URL", ""):
            url = contact_url().toString()
        self.assertTrue(url.startswith(f"mailto:{SUPPORT_EMAIL}?"), url)
        params = parse_qs(url.split("?", 1)[1])
        self.assertIn("TakeOne", params["subject"][0])

    def test_open_report_problem_opened(self) -> None:
        with patch("feedback.QDesktopServices.openUrl", return_value=True):
            self.assertEqual(open_report_problem(), "opened")

    def test_open_report_problem_falls_back_to_clipboard(self) -> None:
        clipboard = MagicMock()
        with (
            patch("feedback.QDesktopServices.openUrl", return_value=False),
            patch("feedback.QGuiApplication.clipboard", return_value=clipboard),
        ):
            self.assertEqual(open_report_problem(), "copied")
            clipboard.setText.assert_called_once_with(SUPPORT_EMAIL)

    def test_open_report_problem_failed_without_clipboard(self) -> None:
        with (
            patch("feedback.QDesktopServices.openUrl", return_value=False),
            patch("feedback.QGuiApplication.clipboard", return_value=None),
        ):
            self.assertEqual(open_report_problem(), "failed")


if __name__ == "__main__":
    unittest.main()
