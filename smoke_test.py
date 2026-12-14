"""
Smoke test for the Weekly Founder Sourcing Pipeline (GitHub Actions mode: smoke-test).

Why this exists (plain English):
  Before a real Monday run spends search credits, sends subscriber email, or publishes
  to DEV.to, you can flip one workflow switch to answer: "Are my API keys still valid?"

What it does:
  1. Calls each provider's *account* or *usage* endpoint (no founder lookups, no email send).
  2. Runs the repo's unit tests.
  3. Builds a DEV.to markdown table from a tiny fake startup row and checks that
     founder emails stay out of that markdown (same rule as production).

What it deliberately does NOT do:
  - Tavily search, Hunter email-finder, Tomba email-finder, Groq chat, Brevo send
  - Google Sheets writes, ledger commits, DEV.to publish

Exit code 1 if any *configured* secret fails validation (missing secrets are SKIPPED).
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from dataclasses import dataclass
from typing import Callable

import requests

# -----------------------------------------------------------------------------
# Minimal fixture: includes an email on purpose — production markdown must hide it.
# -----------------------------------------------------------------------------
SMOKE_DEVTO_FIXTURE = [
    {
        "fund": "Smoke Test Fund",
        "startup": "Fixture Labs",
        "website": "https://fixture.example",
        "founder_names": ["Ada Smoke"],
        "linkedin": ["https://www.linkedin.com/in/ada-smoke"],
        "x_handle": ["https://x.com/adasmoke"],
        "founder_emails": ["ada.smoke@fixture.example"],
        "confidence": ["smoke"],
    },
]

EMAIL_IN_FIXTURE = "ada.smoke@fixture.example"


@dataclass
class CheckResult:
    """One row in the smoke-test report table."""

    service: str
    status: str  # PASS | FAIL | SKIPPED (not set)
    detail: str


def _secret(name: str) -> str | None:
    raw = os.environ.get(name)
    if raw is None:
        return None
    stripped = str(raw).strip()
    return stripped or None


def _http_get(url: str, *, headers: dict | None = None, params: dict | None = None) -> requests.Response:
    return requests.get(url, headers=headers or {}, params=params or {}, timeout=25)


def _check_optional(
    env_name: str,
    label: str,
    runner: Callable[[str], CheckResult],
) -> CheckResult:
    """If the env var is empty → SKIPPED; otherwise run the provider-specific check."""
    key = _secret(env_name)
    if not key:
        return CheckResult(label, "SKIPPED (not set)", f"{env_name} not configured")
    try:
        result = runner(key)
        result.service = label
        return result
    except requests.RequestException as exc:
        return CheckResult(label, "FAIL", f"network error: {exc}")


def check_groq(_key: str) -> CheckResult:
    key = _secret("GROQ_API_KEY")
    resp = _http_get(
        "https://api.groq.com/openai/v1/models",
        headers={"Authorization": f"Bearer {key}"},
    )
    if resp.status_code == 401:
        return CheckResult("GROQ", "FAIL", "models endpoint rejected key (401)")
    resp.raise_for_status()
    count = len(resp.json().get("data", []))
    return CheckResult("GROQ", "PASS", f"models endpoint OK ({count} models listed)")


def check_tavily(_key: str) -> CheckResult:
    key = _secret("TAVILY_API_KEY")
    resp = _http_get(
        "https://api.tavily.com/usage",
        headers={"Authorization": f"Bearer {key}"},
    )
    if resp.status_code == 401:
        return CheckResult("Tavily", "FAIL", "usage endpoint rejected key (401)")
    resp.raise_for_status()
    payload = resp.json()
    key_usage = payload.get("key", {})
    used = key_usage.get("usage", "?")
    limit = key_usage.get("limit", "?")
    return CheckResult("Tavily", "PASS", f"usage OK (key credits used {used} / limit {limit})")


def check_brevo(_key: str) -> CheckResult:
    key = _secret("BREVO_API_KEY")
    resp = _http_get("https://api.brevo.com/v3/account", headers={"api-key": key})
    if resp.status_code in (401, 403):
        return CheckResult("Brevo", "FAIL", f"account endpoint HTTP {resp.status_code}")
    resp.raise_for_status()
    email = resp.json().get("email", "account")
    return CheckResult("Brevo", "PASS", f"account OK ({email})")


def check_hunter(_key: str) -> CheckResult:
    key = _secret("HUNTER_API_KEY")
    resp = _http_get("https://api.hunter.io/v2/account", params={"api_key": key})
    if resp.status_code in (401, 403):
        return CheckResult("Hunter.io", "FAIL", f"account HTTP {resp.status_code}")
    resp.raise_for_status()
    requests_block = (resp.json().get("data") or {}).get("requests") or {}
    credits = requests_block.get("credits") or {}
    remaining = credits.get("remaining", requests_block.get("searches", {}).get("remaining", "?"))
    return CheckResult("Hunter.io", "PASS", f"account OK (credits remaining {remaining})")


def check_tomba_pair() -> CheckResult:
    api_key = _secret("TOMBA_API_KEY")
    secret = _secret("TOMBA_SECRET_KEY")
    if not api_key:
        return CheckResult("Tomba", "SKIPPED (not set)", "TOMBA_API_KEY not configured")
    if not secret:
        return CheckResult("Tomba", "SKIPPED (not set)", "TOMBA_SECRET_KEY not configured")
    resp = _http_get(
        "https://api.tomba.io/v1/me",
        headers={"X-Tomba-Key": api_key, "X-Tomba-Secret": secret},
    )
    if resp.status_code == 429:
        return CheckResult("Tomba", "FAIL", "rate limited (429) — try again later")
    if resp.status_code in (401, 403):
        return CheckResult("Tomba", "FAIL", f"/me HTTP {resp.status_code}")
    resp.raise_for_status()
    payload = resp.json()
    remaining = (
        payload.get("remaining")
        or payload.get("data", {}).get("remaining")
        or payload.get("data", {}).get("searches", {}).get("remaining")
    )
    detail = f"/me OK (remaining requests {remaining})" if remaining is not None else "/me OK"
    return CheckResult("Tomba", "PASS", detail)


def check_apollo(_key: str) -> CheckResult:
    key = _secret("APOLLO_API_KEY")
    resp = _http_get(
        "https://api.apollo.io/api/v1/auth/health",
        headers={"Content-Type": "application/json", "x-api-key": key or ""},
    )
    if resp.status_code in (401, 403):
        return CheckResult("Apollo.io", "FAIL", f"auth/health HTTP {resp.status_code}")
    resp.raise_for_status()
    body = resp.json()
    if body.get("healthy") and body.get("is_logged_in"):
        return CheckResult("Apollo.io", "PASS", "auth/health OK (0 credits)")
    return CheckResult("Apollo.io", "FAIL", f"unexpected body: {json.dumps(body)[:120]}")


def check_lusha(_key: str) -> CheckResult:
    key = _secret("LUSHA_API_KEY")
    resp = _http_get("https://api.lusha.com/v3/account/usage", headers={"api_key": key or ""})
    if resp.status_code == 401:
        return CheckResult("Lusha", "FAIL", "account/usage rejected key (401)")
    if resp.status_code == 403:
        return CheckResult("Lusha", "FAIL", "403 — V3 API may not be enabled on this plan")
    resp.raise_for_status()
    credits = (resp.json().get("credits") or {}).get("remaining", "?")
    return CheckResult("Lusha", "PASS", f"account/usage OK (credits remaining {credits})")


def check_devto_user(_key: str) -> CheckResult:
    key = _secret("DEV_TO_API_KEY")
    resp = _http_get("https://dev.to/api/users/me", headers={"api-key": key or ""})
    if resp.status_code in (401, 403):
        return CheckResult("DEV.to user", "FAIL", f"users/me HTTP {resp.status_code}")
    resp.raise_for_status()
    username = resp.json().get("username", "user")
    return CheckResult("DEV.to user", "PASS", f"users/me OK (@{username})")


def check_devto_org() -> CheckResult:
    api_key = _secret("DEV_TO_API_KEY")
    org_raw = _secret("DEV_TO_ORG_ID")
    if not api_key:
        return CheckResult("DEV.to org", "SKIPPED (not set)", "DEV_TO_API_KEY required to validate org")
    if not org_raw:
        return CheckResult("DEV.to org", "SKIPPED (not set)", "DEV_TO_ORG_ID not configured (personal publish OK)")
    if not re.fullmatch(r"\d+", org_raw):
        return CheckResult("DEV.to org", "FAIL", "DEV_TO_ORG_ID must be a numeric organization id")
    resp = _http_get(
        f"https://dev.to/api/organizations/{org_raw}",
        headers={"api-key": api_key},
    )
    if resp.status_code == 404:
        return CheckResult("DEV.to org", "FAIL", f"organization {org_raw} not found")
    if resp.status_code in (401, 403):
        return CheckResult("DEV.to org", "FAIL", f"organizations/{org_raw} HTTP {resp.status_code}")
    resp.raise_for_status()
    name = resp.json().get("name") or resp.json().get("username") or org_raw
    return CheckResult("DEV.to org", "PASS", f"org {org_raw} OK ({name})")


def run_credential_checks() -> list[CheckResult]:
    """Hit free account endpoints only — never founder lookup endpoints."""
    results: list[CheckResult] = []

    # Required for the weekly pipeline (same as script.py).
    for env_name, label, fn in (
        ("GROQ_API_KEY", "GROQ", check_groq),
        ("TAVILY_API_KEY", "Tavily", check_tavily),
        ("BREVO_API_KEY", "Brevo", check_brevo),
    ):
        results.append(_check_optional(env_name, label, fn))

    # Optional enrichment / publish keys.
    results.append(_check_optional("HUNTER_API_KEY", "Hunter.io", check_hunter))
    results.append(check_tomba_pair())

    results.append(_check_optional("APOLLO_API_KEY", "Apollo.io", check_apollo))
    results.append(_check_optional("LUSHA_API_KEY", "Lusha", check_lusha))
    results.append(_check_optional("DEV_TO_API_KEY", "DEV.to user", check_devto_user))
    results.append(check_devto_org())
    return results


def print_results_table(results: list[CheckResult]) -> None:
    col_service = max(len(r.service) for r in results) + 2
    col_status = max(len(r.status) for r in results) + 2
    print("\n=== Smoke test: API credentials (no lookup credits used) ===\n")
    header = f"{'Service'.ljust(col_service)} | {'Status'.ljust(col_status)} | Details"
    print(header)
    print("-" * len(header))
    for row in results:
        print(f"{row.service.ljust(col_service)} | {row.status.ljust(col_status)} | {row.detail}")
    print()


def configured_failures(results: list[CheckResult]) -> list[CheckResult]:
    """FAIL only counts when the secret was present but the check failed."""
    return [r for r in results if r.status == "FAIL"]


def run_unit_tests() -> bool:
    print("=== Smoke test: unit tests ===\n")
    proc = subprocess.run(
        [sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"],
        cwd=os.path.dirname(os.path.abspath(__file__)) or ".",
    )
    ok = proc.returncode == 0
    print("\nUnit tests:", "PASS" if ok else "FAIL", f"(exit {proc.returncode})\n")
    return ok


def devto_markdown_preview() -> tuple[str, bool]:
    """
    Use the same markdown builder as production, with fixture data.
    Returns (markdown, ok) where ok means no fixture emails leaked into markdown.
    """
    # script.py validates required env at import; Actions passes real secrets in smoke-test.
    os.environ.setdefault("TAVILY_API_KEY", "smoke")
    os.environ.setdefault("GROQ_API_KEY", "smoke")
    os.environ.setdefault("BREVO_API_KEY", "smoke")
    os.environ.setdefault("SENDER_EMAIL", "smoke@example.com")
    os.environ.setdefault("SPREADSHEET_ID", "smoke")

    import script  # noqa: WPS433 — intentional late import after env defaults

    markdown = script.generate_markdown_report(SMOKE_DEVTO_FIXTURE)
    leaked = EMAIL_IN_FIXTURE in markdown or "| Emails |" in markdown
    print("=== Smoke test: DEV.to markdown preview (fixture only, not published) ===\n")
    print(markdown)
    print()
    if leaked:
        print("DEV.to markdown check: FAIL — fixture email or Emails column appeared in markdown\n")
        return markdown, False
    print("DEV.to markdown check: PASS — no founder emails in preview\n")
    return markdown, True


def main() -> int:
    print(
        "[smoke-test] Dry run: validating secrets, running tests, previewing DEV.to markdown. "
        "No email, no Sheets write, no DEV.to publish, no ledger commit.\n"
    )

    results = run_credential_checks()
    print_results_table(results)
    cred_fail = configured_failures(results)

    tests_ok = run_unit_tests()
    _, markdown_ok = devto_markdown_preview()

    if cred_fail:
        print("Credential failures:")
        for row in cred_fail:
            print(f"  - {row.service}: {row.detail}")
    if not tests_ok:
        print("Unit tests failed (see log above).")
    if not markdown_ok:
        print("DEV.to markdown preview included founder emails.")

    if cred_fail or not tests_ok or not markdown_ok:
        print("\n[smoke-test] RESULT: FAIL\n")
        return 1
    print("\n[smoke-test] RESULT: PASS\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())