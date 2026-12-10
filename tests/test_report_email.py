"""Subscriber mail is company-only. Owais still gets founder names and profiles."""

import os
import unittest

os.environ.setdefault("TAVILY_API_KEY", "test")
os.environ.setdefault("GROQ_API_KEY", "test")
os.environ.setdefault("BREVO_API_KEY", "test")
os.environ.setdefault("SENDER_EMAIL", "noreply@dev-owais.me")
os.environ.setdefault("SPREADSHEET_ID", "test-sheet")
os.environ.setdefault("RECEIVER_EMAIL", "mohammedowais.dev@gmail.com")

import script


SAMPLE = [
    {
        "fund": "South Park Commons",
        "startup": "Northwind Labs",
        "website": "https://northwindlabs.example/about?utm_source=news",
        "founder_names": ["Ada Example", "Bea Example"],
        "linkedin": ["https://www.linkedin.com/in/ada-example"],
        "x_handle": ["https://x.com/adaexample"],
        "confidence": ["high"],
    },
    {
        "fund": "Y Combinator",
        "startup": "Paper Kite",
        "website": None,
        "founder_names": ["Cy Example"],
        "linkedin": ["https://www.linkedin.com/in/cy-example"],
        "x_handle": [],
        "confidence": ["verified"],
    },
    {
        "fund": "Sequoia Capital",
        "startup": "<img src=x onerror=alert(1)>",
        "website": "javascript:alert(1)",
        "founder_names": ["Dee Example"],
        "linkedin": [],
        "x_handle": [],
        "confidence": ["medium"],
    },
]


class ReportEmailTests(unittest.TestCase):
    def test_website_from_text_prefers_company_domain(self):
        text = (
            "Title: Northwind raises\n"
            "URL: https://techcrunch.com/2026/01/01/northwind-labs\n"
            "Also https://www.linkedin.com/company/northwind-labs and "
            "https://northwindlabs.example/blog/seed-round."
        )
        self.assertEqual(
            script.website_from_text("Northwind Labs", text),
            "https://northwindlabs.example",
        )

    def test_website_from_text_ignores_news_only(self):
        text = "URL: https://techcrunch.com/2026/01/01/northwind-labs"
        self.assertIsNone(script.website_from_text("Northwind Labs", text))

    def test_subscriber_mail_is_company_only(self):
        subscribers = [
            {"email": "mohammedowais.dev@gmail.com", "name": "Owais"},
            {"email": "reader@example.com", "name": "Rae"},
            {"email": "MohammedOwais.dev@gmail.com", "name": "Owais again"},
        ]
        messages, company_table = script.render_emails(SAMPLE, subscribers, add_missing_owners=True)
        variants = {(m["email"].lower(), m["variant"]) for m in messages}
        self.assertEqual(
            variants,
            {
                ("mohammedowais.dev@gmail.com", "full"),
                ("reader@example.com", "company"),
            },
        )
        company = next(m for m in messages if m["variant"] == "company")
        owner = next(m for m in messages if m["variant"] == "full")

        self.assertEqual(company["subject"], script.COMPANY_REPORT_SUBJECT)
        self.assertEqual(owner["subject"], script.FULL_REPORT_SUBJECT)
        self.assertIn("Hi Rae", company["html"])
        self.assertIn("South Park Commons", company["html"])
        self.assertIn("Northwind Labs", company["html"])
        self.assertIn("https://northwindlabs.example", company["html"])
        self.assertIn("Paper Kite", company["html"])
        self.assertIn(">—</td>", company["html"])

        for secret in (
            "Ada Example",
            "Bea Example",
            "Cy Example",
            "Dee Example",
            "linkedin.com/in/ada-example",
            "linkedin.com/in/cy-example",
            "x.com/adaexample",
            "LinkedIn Profiles",
            "X Handles",
            ">Confidence<",
            "high",
            "verified",
            "medium",
        ):
            self.assertNotIn(secret, company["html"])
            self.assertNotIn(secret, company_table)

        self.assertIn("Ada Example", owner["html"])
        self.assertIn("linkedin.com/in/ada-example", owner["html"])
        self.assertIn("x.com/adaexample", owner["html"])
        self.assertIn("Confidence", owner["html"])
        self.assertIn("high", owner["html"])
        self.assertIn("https://northwindlabs.example", owner["html"])

    def test_missing_owner_still_receives_full_report_when_others_subscribed(self):
        messages, _ = script.render_emails(
            SAMPLE,
            [{"email": "reader@example.com", "name": "Rae"}],
            add_missing_owners=True,
        )
        owners = [m for m in messages if m["variant"] == "full"]
        self.assertEqual(len(owners), 1)
        self.assertEqual(owners[0]["email"], "mohammedowais.dev@gmail.com")
        self.assertIn("Ada Example", owners[0]["html"])

    def test_startup_name_is_escaped(self):
        _, company_table = script.render_emails(
            SAMPLE,
            [{"email": "reader@example.com", "name": "Rae"}],
        )
        self.assertIn("&lt;img src=x onerror=alert(1)&gt;", company_table)
        self.assertNotIn("<img", company_table)
        self.assertNotIn("javascript:", company_table)


if __name__ == "__main__":
    unittest.main()
