"""Tests for smoke_test.py with mocked HTTP (no real API calls)."""

import os
import unittest
from unittest.mock import MagicMock, patch

os.environ.setdefault("TAVILY_API_KEY", "test")
os.environ.setdefault("GROQ_API_KEY", "test")
os.environ.setdefault("BREVO_API_KEY", "test")
os.environ.setdefault("SENDER_EMAIL", "noreply@test.example")
os.environ.setdefault("SPREADSHEET_ID", "test-sheet")

import smoke_test


class _Resp:
    def __init__(self, status_code: int, payload: dict):
        self.status_code = status_code
        self._payload = payload

    def json(self):
        return self._payload

    def raise_for_status(self):
        if self.status_code >= 400:
            raise smoke_test.requests.HTTPError(response=self)


class SmokeCredentialTests(unittest.TestCase):
    def test_groq_pass_on_200(self):
        with patch.object(smoke_test, "_http_get", return_value=_Resp(200, {"data": [{"id": "a"}]})):
            os.environ["GROQ_API_KEY"] = "gk"
            row = smoke_test.check_groq("gk")
        self.assertEqual(row.status, "PASS")

    def test_hunter_prints_remaining_credits(self):
        body = {
            "data": {
                "requests": {"credits": {"remaining": 42}},
            }
        }
        with patch.object(smoke_test, "_http_get", return_value=_Resp(200, body)):
            os.environ["HUNTER_API_KEY"] = "hk"
            row = smoke_test.check_hunter("hk")
        self.assertEqual(row.status, "PASS")
        self.assertIn("42", row.detail)

    def test_devto_org_uses_slug_and_matches_id(self):
        os.environ["DEV_TO_API_KEY"] = "dk"
        os.environ["DEV_TO_ORG_ID"] = "17071"
        os.environ.pop("DEV_TO_ORG_SLUG", None)

        def fake_get(url, **kwargs):
            self.assertIn("/organizations/freshly-funded", url)
            return _Resp(200, {"id": 17071, "name": "freshly-funded", "username": "freshly-funded"})

        with patch.object(smoke_test, "_http_get", side_effect=fake_get):
            row = smoke_test.check_devto_org()
        self.assertEqual(row.status, "PASS")
        self.assertIn("17071", row.detail)

    def test_devto_org_fails_when_id_mismatch(self):
        os.environ["DEV_TO_API_KEY"] = "dk"
        os.environ["DEV_TO_ORG_ID"] = "99999"
        with patch.object(
            smoke_test,
            "_http_get",
            return_value=_Resp(200, {"id": 17071, "username": "freshly-funded"}),
        ):
            row = smoke_test.check_devto_org()
        self.assertEqual(row.status, "FAIL")
        self.assertIn("99999", row.detail)

    def test_skipped_when_secret_missing(self):
        os.environ.pop("APOLLO_API_KEY", None)
        row = smoke_test._check_optional("APOLLO_API_KEY", "Apollo.io", smoke_test.check_apollo)
        self.assertEqual(row.status, "SKIPPED (not set)")

    def test_configured_failures_only_counts_fail(self):
        rows = [
            smoke_test.CheckResult("A", "PASS", ""),
            smoke_test.CheckResult("B", "SKIPPED (not set)", ""),
            smoke_test.CheckResult("C", "FAIL", "bad"),
        ]
        self.assertEqual(len(smoke_test.configured_failures(rows)), 1)


class SmokeDevtoPreviewTests(unittest.TestCase):
    def test_fixture_markdown_has_no_emails(self):
        markdown, ok = smoke_test.devto_markdown_preview()
        self.assertTrue(ok)
        self.assertNotIn(smoke_test.EMAIL_IN_FIXTURE, markdown)
        self.assertNotIn("| Emails |", markdown)


class SmokeExitCodeTests(unittest.TestCase):
    def test_main_fails_when_credential_fails(self):
        fail_row = smoke_test.CheckResult("GROQ", "FAIL", "nope")

        with patch.object(smoke_test, "run_credential_checks", return_value=[fail_row]):
            with patch.object(smoke_test, "run_unit_tests", return_value=True):
                with patch.object(smoke_test, "devto_markdown_preview", return_value=("", True)):
                    with patch("builtins.print"):
                        code = smoke_test.main()
        self.assertEqual(code, 1)


if __name__ == "__main__":
    unittest.main()