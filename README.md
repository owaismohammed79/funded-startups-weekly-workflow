# 🚀 Founder Sourcing Pipeline

An autonomous OSINT pipeline that runs weekly on GitHub Actions, identifies startups that just raised a Pre-Seed, Seed, or Series A round from a tracked list of top VCs, and resolves their founders' verified LinkedIn/X profiles — ready for cold outreach or lead lists.

It is not a single autonomous "agent" loop. It's a deterministic pipeline with narrow, bounded LLM calls at specific decision points — each one scoped so the model can't hallucinate a fact that isn't independently checkable.

---

## Why this exists

Most "AI sourcing" scripts ask an LLM to output a list of names and links directly, then trust it. That's exactly how you get plausible-looking but fabricated LinkedIn URLs. This pipeline is built around the opposite principle: **the LLM never gets to be the final source of truth for a fact — it only gets to filter, propose, or break a tie between things that were independently retrieved.**

Every extracted fact has to survive a verification step that doesn't depend on the model's word alone:

- A startup is only accepted if the model returns a **verbatim quote** proving the funding round, and that quote is checked against the original source text.
- A founder's social profile is only accepted if it clears a **deterministic point score** built from URL-slug fuzzy matching, snippet corroboration, and cross-query overlap — the LLM is only invoked as a tie-breaker over a fixed, pre-scored menu of candidates it cannot deviate from.
- YC-backed startups skip the LLM path entirely: founders are scraped straight from YC's own server-rendered company page.

## Architecture

![Founder sourcing pipeline architecture](assets/architecture.png)

The pipeline runs as five stages, triggered weekly by a GitHub Actions cron job:

1. **Trigger** — GitHub Actions cron (`30 4 * * 1`, every Monday ≈ **10:00 IST**) or manual `workflow_dispatch` with mode **`full`**.
2. **Startup discovery** — Tavily search across a tracked list of VCs (Y Combinator, a16z, Sequoia, Founders Fund, South Park Commons, Lightspeed, First Round), scoped to a dynamic 270-day funding window. Results are passed through an LLM cascade (Groq `gpt-oss-120b` → `gpt-oss-20b` → `qwen3.6-27b`) that must return a verbatim evidence quote for every startup it extracts — quotes that don't match the source text are discarded as hallucinations, and known unicorns/mature companies are explicitly excluded.
3. **Founder resolution** — two paths depending on the source:
   - **YC ground-truth path** — for YC companies, the pipeline resolves the company slug against a daily-refreshed YC index and scrapes the "Active Founders" block directly from YC's own page. Zero LLM tokens, zero search credits, zero hallucination surface.
   - **Adaptive search + LLM path** — for everyone else, founder names are extracted from the already-fetched article text first (free), then via up to three widening search queries (VC abbreviations, stripped corporate suffixes, and finally an LLM-generated refined query) if that comes up empty.
   - **Founder contact waterfall** (per founder, after names are known) — (1) scrape the startup homepage and common `/about`/`/team` paths for personal X handles (company handles are filtered out); (2) targeted `site:x.com` / `site:twitter.com` search, article text, and GitHub `twitter_username` hints; (3) **Hunter.io** email finder (`HUNTER_API_KEY`, free tier — domain + name or LinkedIn handle); (4) **Tomba** email finder (`TOMBA_API_KEY` + `TOMBA_SECRET_KEY`, free tier — respects 429/daily limits); (5) optional **Apollo.io** / **Lusha** only when those keys are explicitly set and earlier steps still miss X or email. Founder emails appear in the owner digest and sheet outputs but are **not** published to DEV.to.
4. **Deterministic scoring** — every candidate LinkedIn/X URL is scored on three independent signals: fuzzy match between the founder's name and the profile URL slug (`difflib.SequenceMatcher`), whether the startup's name appears in that specific search result's own snippet, and whether the URL was independently returned by two differently-phrased queries. Candidates ≥65 points are auto-accepted; candidates between 35–65 are handed to the LLM as a fixed, enumerated menu where it can only pick an index or reject — it cannot emit a new URL.
5. **State + delivery** — a cross-run ledger (`data/state/seen_startups.json`) is committed back to the repo so the same startup is never reported twice. Owais receives the full founder report by email (Brevo, one message per inbox). Everyone else who subscribed through the Google Form receives a company-only digest: fund or program, startup, and homepage when one was found. That same company table is cached in the sheet for people who subscribe mid-week. A separate markdown report is still auto-published to DEV.to with founder details.

## Tech stack

| Layer | Tool |
|---|---|
| Orchestration | GitHub Actions (cron + `workflow_dispatch`) |
| Search / retrieval | Tavily API |
| LLM inference | Groq (`openai/gpt-oss-120b`, `openai/gpt-oss-20b`, `qwen/qwen3.6-27b`), with automatic rate-limit and daily-quota cascading |
| Ground-truth scraping | Direct HTTP fetch of YC's server-rendered pages + the `yc-oss` community API mirror |
| State persistence | Git-committed JSON ledger |
| Delivery | Google Sheets (`gspread`), Brevo transactional email (full report to owner, company digest to subscribers), DEV.to API |
| Quote gate | `unlock/` on Cloudflare Pages. Public oEmbed plus `t.co` redirect checks, no X API key |
| Language | Python 3.12 |

## Setup

### 1. Fork the repository

Click **Fork** in the top right corner to create your own copy.

### 2. Enable GitHub Actions

Forks have automations paused by default. Go to the **Actions** tab and click **"I understand my workflows, go ahead and enable them."**

### 3. Add repository secrets

Go to **Settings → Secrets and variables → Actions** and add:

| Secret | Required | Notes |
|---|:---:|---|
| `GROQ_API_KEY` | ✅ | Free tier from Groq's console |
| `TAVILY_API_KEY` | ✅ | Free tier from Tavily's console |
| `SENDER_EMAIL` | ✅ | The address Brevo sends the report from |
| `SPREADSHEET_ID` | ✅ | Google Sheet used for subscriber list + report cache |
| `BREVO_API_KEY` | ✅ | Powers report email delivery |
| `GCP_SA_KEY` | ✅ | Google service-account JSON key (for Sheets access) |
| `RECEIVER_EMAIL` | Optional | Fallback recipient if the Sheet has no subscribers. Also treated as an owner inbox (full report). |
| `OWNER_EMAIL` | Optional | Extra owner inboxes, comma-separated. `mohammedowais.dev@gmail.com` is always an owner. |
| `DEV_TO_API_KEY` | Optional | Enables auto-publishing the weekly report to DEV.to |
| `DEV_TO_ORG_ID` | Optional | Publish under an organization instead of your personal account |
| `YC_OSS_URL` | Optional | Override for the YC directory mirror endpoint |
| `HUNTER_API_KEY` | Optional | Hunter.io email finder (50 free credits/mo) — work email and Twitter handle |
| `TOMBA_API_KEY` | Optional | Tomba email finder (25 free credits/mo); pair with `TOMBA_SECRET_KEY` |
| `TOMBA_SECRET_KEY` | Optional | Tomba API secret (`X-Tomba-Secret` header) |
| `APOLLO_API_KEY` | Optional | Apollo.io people match (paid plan) — only after Hunter/Tomba when key is set |
| `LUSHA_API_KEY` | Optional | Lusha person lookup (paid plan) — last-resort backup when key is set |

### 4. Run it

Go to the **Actions** tab → **Weekly Founder Sourcing Pipeline** → **Run workflow**. Leave **mode** on **`full`** for a normal scrape and email.

The Monday job is scheduled for **10:00 IST** (`30 4 * * 1` UTC). GitHub often **starts scheduled jobs late** (check the run’s timestamp in Actions). **`cache-only`** and **`smoke-test`** do not send the weekly founder/company mail — use **`full`** for the real Monday run. The `unlock/` repost page is separate (Cloudflare Pages) and does not affect this workflow.

To refresh the cached list for new subscribers without emailing anyone, use **mode** `cache-only`. The clicks are in [Refresh the cached list](#refresh-the-cached-list-no-email) below.

To validate API keys and run unit tests **without spending enrichment credits or emailing anyone**, use **mode** `smoke-test` (see [Smoke test (dry run)](#smoke-test-dry-run)).

### Running locally

```bash
git clone https://github.com/<your-username>/founder-sourcing-pipeline.git
cd founder-sourcing-pipeline
cp .env.sample .env   # fill in your keys
pip install groq tavily-python gspread requests python-dotenv
python script.py
```

You'll also need a `credentials.json` Google service-account key in the project root for Sheets access.

## Repo structure

```
.
├── .github/workflows/tracker.yml   # cron schedule + CI job
├── apps-script/onFormSubmit.gs     # welcome mail for a new form subscriber
├── data/state/seen_startups.json   # cross-run dedupe ledger (git-committed)
├── script.py                       # the entire pipeline
├── smoke_test.py                   # GitHub Actions smoke-test mode (secrets + unit tests)
├── founder_enrichment.py           # website X scrape + Apollo/Lusha waterfall
├── unlock/                         # repost-to-unlock page (Cloudflare Pages)
├── .env.sample                     # required environment variables
└── sourcing_report.json            # latest run's output (generated)
```

## Who gets which email

The Google Form [Startup Founders Newsletter](https://docs.google.com/forms/d/1KVjGPEpUQJllo36nhF7Vh8V9NnKh7P-koaO9H-u5QlM/viewform) asks for a name. Responses land in the first worksheet of `SPREADSHEET_ID`, and the form's "Collect email addresses" setting is what fills the email column the script reads (any header containing "email").

On Monday the pipeline emails each row once, through Brevo, as its own message (no BCC):

- **Owner inboxes** get the full table: source, startup, website, founders, LinkedIn, X, work emails (when enrichment APIs return them), and confidence. That is `mohammedowais.dev@gmail.com`, plus `RECEIVER_EMAIL`, plus any addresses in `OWNER_EMAIL`.
- **Everyone else** gets Source Context, Startup, and Website. No founder names, LinkedIn URLs, X handles, or confidence scores.

A homepage is included when it is already known for cheap: the YC directory payload (same fetch the pipeline uses for slugs), or a URL in the article text whose domain contains the company name. If both miss, one basic search runs, and the link is still omitted unless the domain matches. A news article is not used as the website.

After a run with new startups, the company table (only) is written to the `LatestReport` tab: date in `A1`, table in `A2`. A new subscriber gets that table in a short welcome. The sender is a spreadsheet-bound Apps Script, not this repo. Paste `apps-script/onFormSubmit.gs` over the old trigger. See the comment at the top of that file for the trigger and the optional Brevo script properties. Prefer Brevo there if a post might bring a lot of signups, so the welcome notes are not sent from a personal Gmail account.

If a Monday run finds nothing new, `LatestReport` is left as-is, which keeps the previous company digest available for new subscribers.

If `A2` still holds the old wide table, the welcome script skips it and sends the short note instead. `cache-only` rewrites `A2` from that stored table (fund and startup, plus a website when the cell already has one) and does not email the list.

### Smoke test (dry run)

Use this after you add or rotate secrets, or before your first real Monday run.

1. Open the repository on GitHub.
2. Click **Actions**.
3. Click **Weekly Founder Sourcing Pipeline** in the left sidebar.
4. Click **Run workflow**.
5. Choose branch **main**.
6. Set **mode** to **smoke-test**.
7. Click **Run workflow**.

The job uses your real GitHub Secrets but **does not** scrape startups, send Brevo mail, write Google Sheets, publish DEV.to, or commit `data/state/seen_startups.json`.

In the log you will see:

| Table line | Meaning |
|---|---|
| **PASS** | That secret is set and the provider’s free account/usage endpoint accepted it. Hunter also prints remaining credits when returned. |
| **FAIL** | The secret is set but rejected (wrong key, expired, bad org id, etc.). The workflow ends red so you notice. |
| **SKIPPED (not set)** | That secret is empty in GitHub — optional for your setup, so no error. |

After the table, the job runs `python -m unittest discover -s tests` and prints a **DEV.to markdown preview** built from fixture data (not live scraping). The preview must not contain founder email addresses.

Tomba is **not** part of the smoke test (optional backup enrichment only; leave `TOMBA_*` secrets unset if you do not use Tomba).

For **DEV.to org** publish: keep `DEV_TO_ORG_ID` as the numeric id (e.g. `17071` for freshly-funded). The smoke check loads `GET /api/organizations/freshly-funded` (override slug with optional `DEV_TO_ORG_SLUG`) and confirms the JSON `id` matches `DEV_TO_ORG_ID`.

Locally: `pip install requests groq tavily-python gspread python-dotenv` then `python smoke_test.py` with the same env vars as production.

### Refresh the cached list (no email)

After this workflow is on `main`:

1. Open the repository on GitHub.
2. Click **Actions**.
3. Click **Weekly Founder Sourcing Pipeline** in the left sidebar.
4. Click **Run workflow**.
5. Choose branch **main**.
6. Set **mode** to **cache-only** (not `full`. `full` scrapes and sends the weekly mail).
7. Click the green **Run workflow** button.

That reads the list already stored in `LatestReport` (or `sourcing_report.json` if the sheet cell is empty and the file is present), writes the company table back to `A1`/`A2`, and sends no email. People already on the list are not mailed. The next person who submits the form gets last week's startups in the welcome.

### Clear or replace LatestReport by hand

1. Open the form's response spreadsheet.
2. Open the **LatestReport** tab.
3. Select **A2** and delete it. **A1** is the report date; clear that too if you want the tab empty.
4. With `A2` empty, the next signup gets "Your first list lands Monday."

Do not paste the old wide table back into `A2`. The welcome script ignores a cell that still has LinkedIn profile links or a Confidence column. Use **cache-only** to put the company list back.

## Repost-to-unlock page

`unlock/` asks a visitor to copy the link of the post they came from and paste it. The page checks that it is the same post as `targetPostUrl`, then shows the Google Form and opens [the X profile](https://x.com/dumbdevowais). Following happens on that profile, if they want to. The page does not show the post URL.

### Config

Edit `unlock/config.json`:

| Field | Purpose |
|---|---|
| `targetPostUrl` | The post whose link visitors paste. `https://x.com/dumbdevowais/status/REPLACE_WITH_POST_ID` until you replace the status id. |
| `subscribeFormUrl` | Shown after a successful check. Already set to the Google Form. |
| `followUrl` | Profile opened after a match. Already set to `https://x.com/dumbdevowais`. |

`targetPostUrl` is the post visitors must paste. A share link is fine: `x.com`, `twitter.com`, or `mobile.twitter.com`, with `?s=20` or a trailing `/photo/1`. The page stores that URL and does not show it. No API key. The form appears as soon as the pasted link matches, and the profile opens in a new tab. They choose whether to follow there.

### How the check works

The page calls `/api/verify` on the same host. That function:

1. Normalizes the pasted link and `targetPostUrl`: `x.com`, `twitter.com`, or `mobile.*`, then drops the query string, hash, and any trailing path such as `/photo/1`.
2. Accepts the paste only when the status id matches `targetPostUrl`. A different post is rejected. Nothing is fetched from X. After a match, the form is shown and the profile opens in a new tab.

### Run it locally

From the repo root:

```bash
node unlock/server.js
# optional, to point the check at a real post without editing config.json:
# TARGET_POST_URL='https://x.com/<handle>/status/<id>' node unlock/server.js
```

Open `http://127.0.0.1:8787`. Live checks against public posts:

```bash
node --test unlock/verify.test.mjs
```

### Deploy (Cloudflare Pages)

GitHub Pages can host the HTML, but it cannot run `/api/verify`. Cloudflare Pages hosts both, on the free plan.

Dashboard:

1. [Cloudflare Pages](https://dash.cloudflare.com/) → Workers & Pages → Create → Pages → Connect to Git → this repository.
2. Set the project **root directory** to `unlock`. That folder holds both the static page and `functions/`. Pages only picks up Functions from the project root, so the root has to be `unlock`, not the git root.
3. Build command: empty. Build output directory: `.` (or `/`).
4. The live project rebuilds when `main` changes. Put the real post in `unlock/config.json` `targetPostUrl` (a share link with `?s=20` is fine) and merge.
5. Optional: Settings → Variables → `TARGET_POST_URL` if you would rather not commit the status id. It overrides `config.json`.

CLI, from a machine logged into Wrangler:

```bash
npx wrangler pages deploy unlock --project-name weekly-sourcing-unlock
```

The site will be `https://weekly-sourcing-unlock.pages.dev` (or a custom domain you attach). No X credentials to set.

## Notes

- `MAX_NEW_STARTUPS_PER_RUN` is capped at 10 by default to keep each run inside free-tier API limits — adjust in `script.py` if you have higher quotas.
- The model cascade automatically detects 429s vs. daily quota exhaustion vs. oversized payloads and reacts differently to each (short backoff, model blacklist for the run, or immediate cascade), rather than treating every failure the same way.
- This is a personal research/lead-gen tool, not a product — it plays nicely with API rate limits and doesn't hit any endpoint aggressively.
