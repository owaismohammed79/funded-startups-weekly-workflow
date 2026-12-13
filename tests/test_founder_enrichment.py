"""Unit tests for founder X-handle / email enrichment waterfall."""

import os
import unittest
from unittest.mock import MagicMock

os.environ.setdefault("TAVILY_API_KEY", "test")
os.environ.setdefault("GROQ_API_KEY", "test")

import founder_enrichment as fe


class WebsiteExtractionTests(unittest.TestCase):
    def setUp(self):
        fe.clear_enrichment_cache()

    def test_extracts_personal_x_from_team_section_not_company_handle(self):
        html = """
        <html><body>
        <a href="https://x.com/northwindlabs">Company</a>
        <div class="founder"><h3>Ada Example</h3>
        <p>CEO at Northwind Labs</p>
        <a href="https://twitter.com/adaexample">Twitter</a></div>
        </body></html>
        """
        hits = fe.extract_founder_x_from_html(html, "Ada Example", "Northwind Labs")
        self.assertTrue(hits)
        self.assertEqual(hits[0]["handle"], "adaexample")

    def test_rejects_common_name_collision_without_startup_context(self):
        html = '<a href="https://x.com/johnsmith">Follow</a>'
        hits = fe.extract_founder_x_from_html(html, "John Smith", "Northwind Labs", company_handles=set())
        self.assertEqual(hits, [])

    def test_json_ld_same_as_company_handle_marked(self):
        html = """
        <script type="application/ld+json">
        {"@type":"Organization","sameAs":["https://x.com/acmecorp"]}
        </script>
        <p>Jane Doe founder <a href="https://x.com/janedoe">X</a></p>
        """
        company = fe.extract_company_x_handles(html)
        self.assertIn("acmecorp", company)
        hits = fe.extract_founder_x_from_html(html, "Jane Doe", "Acme Corp", company)
        handles = [h["handle"] for h in hits]
        self.assertIn("janedoe", handles)
        self.assertNotIn("acmecorp", handles)

    def test_discover_x_from_website_uses_http_get(self):
        pages = {
            "https://northwind.example/about": (
                '<div>Bea Example, CTO of Northwind Labs '
                '<a href="https://x.com/beaexample">X</a></div>'
            ),
        }

        def fake_get2(url, timeout=8):
            if url.endswith("/about"):
                return 200, pages["https://northwind.example/about"]
            if "northwind.example" in url:
                return 200, "<html></html>"
            return 404, ""

        urls = fe.discover_x_from_website(
            "https://northwind.example",
            "Bea Example",
            "Northwind",
            http_get=fake_get2,
        )
        self.assertEqual(urls, ["https://x.com/beaexample"])


class WaterfallOrderTests(unittest.TestCase):
    def setUp(self):
        fe.clear_enrichment_cache()

    def test_waterfall_skips_all_apis_when_website_and_email_satisfied(self):
        apollo_mock = MagicMock(return_value={"email": "apollo@example.com"})
        hunter_mock = MagicMock(return_value={"email": "hunter@example.com"})

        def fake_website(website, founder_name, startup, http_get=fe.default_http_get):
            return ["https://x.com/fromsite"]

        orig_w, orig_a, orig_h = fe.discover_x_from_website, fe.apollo_enrich_person, fe.hunter_enrich_person
        fe.discover_x_from_website = fake_website
        fe.apollo_enrich_person = apollo_mock
        fe.hunter_enrich_person = hunter_mock
        try:
            result = fe.run_founder_contact_waterfall(
                startup="Northwind Labs",
                founder_name="Ada Example",
                website="https://northwind.example",
                raw_news=None,
                existing_x=[],
                existing_linkedin=[],
                existing_email="ada@northwind.example",
                search_structured=MagicMock(return_value=[]),
                search_general=MagicMock(return_value=""),
                hunter_key="hk",
                apollo_key="test-apollo",
                use_cache=False,
            )
        finally:
            fe.discover_x_from_website = orig_w
            fe.apollo_enrich_person = orig_a
            fe.hunter_enrich_person = orig_h

        self.assertEqual(result["x_handle"], ["https://x.com/fromsite"])
        self.assertIn("website", result["contact_sources"])
        hunter_mock.assert_not_called()
        apollo_mock.assert_not_called()

    def test_hunter_then_tomba_before_apollo_lusha(self):
        fe.clear_enrichment_cache()
        order = []

        def hunter(*_a, **_k):
            order.append("hunter")
            return {}

        def tomba(*_a, **_k):
            order.append("tomba")
            return {}

        def apollo(*_a, **_k):
            order.append("apollo")
            return {}

        def lusha(*_a, **_k):
            order.append("lusha")
            return {"email": "lusha@work.com", "x_url": "https://x.com/cyexample"}

        orig = (
            fe.hunter_enrich_person,
            fe.tomba_enrich_person,
            fe.apollo_enrich_person,
            fe.lusha_enrich_person,
        )
        fe.hunter_enrich_person = hunter
        fe.tomba_enrich_person = tomba
        fe.apollo_enrich_person = apollo
        fe.lusha_enrich_person = lusha
        try:
            result = fe.run_founder_contact_waterfall(
                startup="Paper Kite",
                founder_name="Cy Example",
                website="https://paperkite.example",
                raw_news=None,
                existing_x=[],
                existing_linkedin=["https://www.linkedin.com/in/cy-example"],
                search_structured=MagicMock(return_value=[]),
                search_general=MagicMock(return_value=""),
                hunter_key="hk",
                tomba_key="tk",
                tomba_secret="ts",
                apollo_key="ak",
                lusha_key="lk",
                use_cache=False,
            )
        finally:
            (
                fe.hunter_enrich_person,
                fe.tomba_enrich_person,
                fe.apollo_enrich_person,
                fe.lusha_enrich_person,
            ) = orig

        self.assertEqual(order, ["hunter", "tomba", "apollo", "lusha"])
        self.assertEqual(result["email"], "lusha@work.com")
        self.assertIn("https://x.com/cyexample", result["x_handle"])

    def test_missing_api_keys_skips_providers(self):
        orig = (
            fe.HUNTER_API_KEY,
            fe.TOMBA_API_KEY,
            fe.TOMBA_SECRET_KEY,
            fe.APOLLO_API_KEY,
            fe.LUSHA_API_KEY,
        )
        fe.HUNTER_API_KEY = None
        fe.TOMBA_API_KEY = None
        fe.TOMBA_SECRET_KEY = None
        fe.APOLLO_API_KEY = None
        fe.LUSHA_API_KEY = None
        try:
            result = fe.run_founder_contact_waterfall(
                startup="X",
                founder_name="No Keys",
                website=None,
                raw_news=None,
                existing_x=[],
                existing_linkedin=[],
                search_structured=MagicMock(return_value=[]),
                search_general=MagicMock(return_value=""),
                use_cache=False,
            )
        finally:
            (
                fe.HUNTER_API_KEY,
                fe.TOMBA_API_KEY,
                fe.TOMBA_SECRET_KEY,
                fe.APOLLO_API_KEY,
                fe.LUSHA_API_KEY,
            ) = orig
        self.assertEqual(result["x_handle"], [])
        self.assertIsNone(result["email"])


class HunterTombaParsingTests(unittest.TestCase):
    def test_hunter_parses_email_and_twitter(self):
        class Resp:
            status_code = 200

            @staticmethod
            def json():
                return {
                    "data": {
                        "email": "ada@northwind.example",
                        "first_name": "Ada",
                        "last_name": "Example",
                        "twitter": "adaexample",
                    }
                }

            def raise_for_status(self):
                return None

        out = fe.hunter_enrich_person(
            "Ada Example",
            "Northwind Labs",
            "https://northwind.example",
            [],
            api_key="key",
            http_get=lambda *a, **k: Resp(),
        )
        self.assertEqual(out.get("email"), "ada@northwind.example")
        self.assertEqual(out.get("x_url"), "https://x.com/adaexample")

    def test_hunter_uses_linkedin_handle_when_no_domain(self):
        captured = {}

        class Resp:
            status_code = 200

            @staticmethod
            def json():
                return {"data": {"email": "cy@paperkite.example", "twitter": "cyexample"}}

            def raise_for_status(self):
                return None

        def grab(url, **kwargs):
            captured.update(kwargs.get("params", {}))
            return Resp()

        fe.hunter_enrich_person(
            "Cy Example",
            "Paper Kite",
            None,
            ["https://www.linkedin.com/in/cy-example"],
            api_key="key",
            http_get=grab,
        )
        self.assertEqual(captured.get("linkedin_handle"), "cy-example")

    def test_tomba_handles_429_gracefully(self):
        class Resp:
            status_code = 429

            @staticmethod
            def json():
                return {}

            def raise_for_status(self):
                raise AssertionError("should not raise on 429")

        out = fe.tomba_enrich_person(
            "Ada Example",
            "Northwind Labs",
            "https://northwind.example",
            api_key="k",
            secret_key="s",
            http_get=lambda *a, **k: Resp(),
        )
        self.assertEqual(out, {})

    def test_tomba_parses_email_and_twitter(self):
        class Resp:
            status_code = 200

            @staticmethod
            def json():
                return {
                    "data": {
                        "email": "bea@northwind.example",
                        "full_name": "Bea Example",
                        "company": "Northwind Labs",
                        "twitter": "beaexample",
                    }
                }

            def raise_for_status(self):
                return None

        captured = {}

        def grab(url, **kwargs):
            captured["headers"] = kwargs.get("headers")
            return Resp()

        out = fe.tomba_enrich_person(
            "Bea Example",
            "Northwind",
            "https://northwind.example",
            api_key="tomba-key",
            secret_key="tomba-secret",
            http_get=grab,
        )
        self.assertEqual(out.get("email"), "bea@northwind.example")
        self.assertEqual(out.get("x_url"), "https://x.com/beaexample")
        self.assertEqual(captured["headers"]["X-Tomba-Key"], "tomba-key")


class ApolloParsingTests(unittest.TestCase):
    def test_apollo_parses_twitter_and_email(self):
        class Resp:
            status_code = 200

            @staticmethod
            def json():
                return {
                    "person": {
                        "email": "ada@northwind.example",
                        "twitter_url": "https://twitter.com/adaexample",
                        "name": "Ada Example",
                        "organization": {"name": "Northwind Labs"},
                    }
                }

            def raise_for_status(self):
                return None

        out = fe.apollo_enrich_person(
            "Ada Example",
            "Northwind Labs",
            "https://northwind.example",
            [],
            api_key="key",
            http_post=lambda *a, **k: Resp(),
        )
        self.assertEqual(out.get("email"), "ada@northwind.example")
        self.assertEqual(out.get("x_url"), "https://x.com/adaexample")


if __name__ == "__main__":
    unittest.main()