# Report Generator — Examples

All commands use the base path:
```
/usr/bin/python3 /Users/thomasassist/.clawdbot/skills/report-generator/scripts/main.py
```

---

## Example 1: Register a File Source (SpotGamma AM Note)

```bash
/usr/bin/python3 /Users/thomasassist/.clawdbot/skills/report-generator/scripts/main.py source-add "SpotGamma AM" \
    --type file \
    --config '{"path": "~/.clawdbot/data_store/website_scrapes/spotgamma/SpotGamma_Founders_Note_AM_*.md", "pick": "latest"}' \
    --description "Morning founder's note from SpotGamma"
```

Output:
```
Added source: spotgamma-am
  Name:    SpotGamma AM
  Type:    file
  Refresh: always
```

---

## Example 2: Register a Command Source (Reddit Scraper)

```bash
/usr/bin/python3 /Users/thomasassist/.clawdbot/skills/report-generator/scripts/main.py source-add "Reddit WSB" \
    --type command \
    --config '{"command": "/usr/bin/python3", "args": ["/Users/thomasassist/.clawdbot/skills/reddit-scraper/scripts/reddit_scraper.py", "--subreddit", "wallstreetbets", "--limit", "10", "--json"], "timeout": 30}' \
    --description "Top 10 posts from r/wallstreetbets" \
    --refresh-policy if_older_than \
    --refresh-minutes 60
```

---

## Example 3: Register a URL Source

```bash
/usr/bin/python3 /Users/thomasassist/.clawdbot/skills/report-generator/scripts/main.py source-add "Fear Greed Index" \
    --type url \
    --config '{"url": "https://production.dataviz.cnn.io/index/fearandgreed/graphdata"}' \
    --description "CNN Fear & Greed Index data" \
    --refresh-policy if_older_than \
    --refresh-minutes 120
```

---

## Example 4: Create a Report with Per-Source Prompts

```bash
/usr/bin/python3 /Users/thomasassist/.clawdbot/skills/report-generator/scripts/main.py report-create "Market Brief" \
    --sources "spotgamma-am,reddit-wsb" \
    --source-prompt 'spotgamma-am:Extract the key SPX levels (support, resistance, pivot) and the directional sentiment. Note any risk flags. Format as bullet points.' \
    --source-prompt 'reddit-wsb:Identify the top 5 most-discussed tickers and whether sentiment is bullish or bearish for each. Note any unusual options activity.' \
    --synthesis-prompt "You are a senior financial analyst. Using the per-source analyses below, produce a concise morning market brief. Include: (1) Key Levels, (2) Market Sentiment, (3) Notable Risks. Keep it under 500 words." \
    --description "Daily morning market overview"
```

Output:
```
Created report: market-brief
  Name:      Market Brief
  Sources:   spotgamma-am, reddit-wsb
  Output:    ~/.clawdbot/data_store/reports/market-brief
```

---

## Example 5: Full 3-Step Workflow (Fetch → Analyze → Synthesize)

### Step 1: Fetch sources
```bash
/usr/bin/python3 /Users/thomasassist/.clawdbot/skills/report-generator/scripts/main.py fetch-sources market-brief
```

Output (manifest):
```
=== REPORT: Market Brief ===
Run directory: /Users/thomasassist/.clawdbot/data_store/reports/market-brief/20260130_1015
Sources: 2
Fetched: 2026-01-30T10:15:00

=== SOURCE: SpotGamma AM (spotgamma-am) ===
Type: file | Status: ok | Fetched: 2026-01-30T10:15:00
Raw file: /Users/thomasassist/.clawdbot/data_store/reports/market-brief/20260130_1015/raw_spotgamma-am.md
Per-source prompt: Extract the key SPX levels...
=== END SOURCE ===

=== SOURCE: Reddit WSB (reddit-wsb) ===
Type: command | Status: ok | Fetched: 2026-01-30T10:15:01
Raw file: /Users/thomasassist/.clawdbot/data_store/reports/market-brief/20260130_1015/raw_reddit-wsb.md
Per-source prompt: Identify the top 5 most-discussed tickers...
=== END SOURCE ===

=== SYNTHESIS PROMPT ===
You are a senior financial analyst...
=== END SYNTHESIS PROMPT ===
```

### Step 2: Save per-source analyses (clawdbot writes these after LLM processing)
```bash
# For each source, clawdbot reads raw file, applies prompt, writes analysis:
/usr/bin/python3 /Users/thomasassist/.clawdbot/skills/report-generator/scripts/main.py save-source-analysis market-brief \
    --source-id spotgamma-am \
    --run-dir /Users/thomasassist/.clawdbot/data_store/reports/market-brief/20260130_1015 \
    --content /tmp/analysis_spotgamma.md

/usr/bin/python3 /Users/thomasassist/.clawdbot/skills/report-generator/scripts/main.py save-source-analysis market-brief \
    --source-id reddit-wsb \
    --run-dir /Users/thomasassist/.clawdbot/data_store/reports/market-brief/20260130_1015 \
    --content /tmp/analysis_reddit.md
```

### Step 3: Save final report
```bash
/usr/bin/python3 /Users/thomasassist/.clawdbot/skills/report-generator/scripts/main.py save-final-report market-brief \
    --run-dir /Users/thomasassist/.clawdbot/data_store/reports/market-brief/20260130_1015 \
    --content /tmp/final_market_brief.md
```

---

## Example 6: View Report History and a Specific Run

```bash
# List past runs
/usr/bin/python3 /Users/thomasassist/.clawdbot/skills/report-generator/scripts/main.py report-history market-brief

# View files in a specific run
/usr/bin/python3 /Users/thomasassist/.clawdbot/skills/report-generator/scripts/main.py show-run market-brief \
    --run-dir /Users/thomasassist/.clawdbot/data_store/reports/market-brief/20260130_1015
```

---

## Example 7: Update a Report's Synthesis Prompt

```bash
/usr/bin/python3 /Users/thomasassist/.clawdbot/skills/report-generator/scripts/main.py report-update market-brief \
    --synthesis-prompt "Produce a 3-paragraph executive summary focusing on risk factors and actionable trades."
```

---

## Example 8: Update a Per-Source Prompt

```bash
/usr/bin/python3 /Users/thomasassist/.clawdbot/skills/report-generator/scripts/main.py report-update market-brief \
    --source-prompt 'spotgamma-am:Focus on gamma exposure levels and the key delta strike. Note if dealers are net long or short gamma.'
```

---

## Example 9: Set Up a New Authenticated Source

```bash
/usr/bin/python3 /Users/thomasassist/.clawdbot/skills/report-generator/scripts/main.py source-setup "MarketWatch" \
    --url "https://www.marketwatch.com/login" \
    --requires-auth \
    --schedule "daily at 7:00 AM" \
    --notify \
    --env-prefix MARKETWATCH \
    --description "MarketWatch premium newsletter"
```

Output:
```
Created directory: ~/.clawdbot/data_store/website_scrapes/marketwatch/scripts
Generated scraper: ~/.clawdbot/data_store/website_scrapes/marketwatch/scripts/scraper.py
Generated wrapper: ~/.clawdbot/data_store/website_scrapes/marketwatch/scripts/run_scrape.sh
Added credential placeholders to ~/.clawdbot/.env
Cron job created: marketwatch-scrape
Source registered: marketwatch (file type, picks latest *.md)
Config saved: ~/.clawdbot/data_store/website_scrapes/marketwatch/config.json

Next steps:
  1. Update credentials in ~/.clawdbot/.env
  2. Customize the scraper: look for # TODO: CUSTOMIZE sections
  3. Test the scraper: /usr/bin/python3 ~/.clawdbot/.../scraper.py
  4. Test the full pipeline: /bin/bash ~/.clawdbot/.../run_scrape.sh
```

---

## Example 10: Set Up a Non-Auth URL Source

```bash
/usr/bin/python3 /Users/thomasassist/.clawdbot/skills/report-generator/scripts/main.py source-setup "Bloomberg Headlines" \
    --url "https://www.bloomberg.com/markets" \
    --schedule "every 2 hours" \
    --description "Bloomberg markets page headlines"
```

This generates a simpler `urllib`-based fetcher (no Playwright, no credentials).

---

## Example 11: Import Existing SpotGamma Pipeline

```bash
/usr/bin/python3 /Users/thomasassist/.clawdbot/skills/report-generator/scripts/main.py source-import "SpotGamma" \
    --scraper-path ~/.clawdbot/Python/login_spotgamma.py \
    --wrapper-path ~/.clawdbot/Python/run_spotgamma_scrape.sh \
    --output-dir ~/.clawdbot/data_store/website_scrapes/spotgamma \
    --cron-job-id spotgamma-scrape \
    --env-prefix SPOTGAMMA \
    --url "https://dashboard.spotgamma.com/login" \
    --schedule "daily at 7:15 AM and 5:45 PM"
```

Output:
```
Config saved: ~/.clawdbot/data_store/website_scrapes/spotgamma/config.json
Source registered: spotgamma (file type, picks latest *.md)

Imported source pipeline: spotgamma
  Config:      ~/.clawdbot/data_store/website_scrapes/spotgamma/config.json
  Scraper:     /Users/thomasassist/.clawdbot/Python/login_spotgamma.py
  Wrapper:     /Users/thomasassist/.clawdbot/Python/run_spotgamma_scrape.sh
  Output dir:  /Users/thomasassist/.clawdbot/data_store/website_scrapes/spotgamma
  Cron job ID: spotgamma-scrape
  Source ID:   spotgamma
```

---

## Example 12: Create a Report Spec from JSON (Spec-Based Setup)

```bash
# Create a full spec with multiple sources from JSON
/usr/bin/python3 /Users/thomasassist/.clawdbot/skills/report-generator/scripts/main.py spec-create --from-json '{
  "report": {
    "name": "AM Market Brief",
    "description": "Daily pre-market briefing combining options flow and social sentiment",
    "synthesis_prompt": "You are a senior financial analyst. Synthesize the per-source analyses into a concise AM market brief. Include: (1) Key Levels & Positioning, (2) Market Sentiment, (3) Notable Risks & Catalysts. Keep under 500 words.",
    "filename_template": "{name}_{MMDDYYYY}_final.md"
  },
  "sources": [
    {
      "name": "SpotGamma AM Note",
      "type": "scraper",
      "website_url": "https://dashboard.spotgamma.com",
      "login_url": "https://dashboard.spotgamma.com/login",
      "auth": {
        "method": "email_password",
        "env_prefix": "SPOTGAMMA"
      },
      "prompt": "Extract key SPX levels and directional sentiment. Format as bullet points.",
      "schedule": "daily at 7:15 AM",
      "notify": true
    },
    {
      "name": "CNN Fear Greed",
      "type": "url",
      "website_url": "https://production.dataviz.cnn.io/index/fearandgreed/graphdata",
      "prompt": "Parse the Fear & Greed index value and its component scores.",
      "refresh_policy": "if_older_than",
      "refresh_minutes": 120
    },
    {
      "name": "SpotGamma Existing",
      "type": "existing_source",
      "source_id": "spotgamma",
      "prompt": "Extract the key SPX levels from the latest founder note."
    }
  ]
}' --show
```

Output:
```
Spec saved: ~/.clawdbot/skills/report-generator/specs/am-market-brief.json
  Report: AM Market Brief
  Sources: 3

============================================================
REPORT SPEC PREVIEW
============================================================

Report: AM Market Brief
Description: Daily pre-market briefing combining options flow and social sentiment
Schedule: (manual)
Sources: 3

--- What will be created ---

  1. SpotGamma AM Note (type: scraper)
     URL: https://dashboard.spotgamma.com/login
     Auth: email_password
     Schedule: daily at 7:15 AM
     Creates: scraper.py, run_scrape.sh, cron job, source registration
     Env vars: SPOTGAMMA_URL, SPOTGAMMA_EMAIL, SPOTGAMMA_PASSWORD
     Prompt: Extract key SPX levels and directional sentiment. Format as bullet po...

  2. CNN Fear Greed (type: url)
     URL: https://production.dataviz.cnn.io/index/fearandgreed/graphdata
     Creates: source registration (url type)
     Prompt: Parse the Fear & Greed index value and its component scores.

  3. SpotGamma Existing (type: existing_source)
     References existing source: spotgamma
     Prompt: Extract the key SPX levels from the latest founder note.

--- Synthesis ---
  Prompt: You are a senior financial analyst. Synthesize the per-source analyses...
```

---

## Example 13: Validate and Apply a Spec

```bash
# Validate the spec (check for issues)
/usr/bin/python3 /Users/thomasassist/.clawdbot/skills/report-generator/scripts/main.py spec-validate am-market-brief

# Dry run — preview what would be created
/usr/bin/python3 /Users/thomasassist/.clawdbot/skills/report-generator/scripts/main.py spec-apply am-market-brief --dry-run

# Apply the spec (creates everything)
/usr/bin/python3 /Users/thomasassist/.clawdbot/skills/report-generator/scripts/main.py spec-apply am-market-brief
```

Output (apply):
```
Sources (3):
  - spotgamma-am-note: created
  - cnn-fear-greed: created
  - spotgamma: exists

Report: am-market-brief (created)

Spec applied successfully.
```

---

## Example 14: Create a Skeleton Spec and Add Sources

```bash
# Start with just a name
/usr/bin/python3 /Users/thomasassist/.clawdbot/skills/report-generator/scripts/main.py spec-create "Tech Daily Digest" \
    --description "Daily tech news roundup"

# View the skeleton
/usr/bin/python3 /Users/thomasassist/.clawdbot/skills/report-generator/scripts/main.py spec-show tech-daily-digest

# List all specs
/usr/bin/python3 /Users/thomasassist/.clawdbot/skills/report-generator/scripts/main.py spec-list
```

---

## Example 15: Google OAuth Source in a Spec

For sites that use Google OAuth or SSO, use `auth.method: "google_oauth"`:

```json
{
  "name": "Substack Premium",
  "type": "scraper",
  "website_url": "https://example.substack.com",
  "login_url": "https://example.substack.com/login",
  "auth": {
    "method": "google_oauth"
  },
  "prompt": "Extract the key insights from today's newsletter.",
  "schedule": "daily at 8:00 AM"
}
```

After `spec-apply`, the generated scraper requires a manual first run:
```bash
# First time: open browser, complete Google login manually
/usr/bin/python3 ~/.clawdbot/data_store/website_scrapes/substack-premium/scripts/scraper.py --headed

# Subsequent runs: headless (session reused automatically)
/usr/bin/python3 ~/.clawdbot/data_store/website_scrapes/substack-premium/scripts/scraper.py
```

---

## Example 16: Re-Apply After Editing a Spec

Specs are idempotent — re-applying updates existing sources/reports without duplicating:

```bash
# Edit the spec JSON (change a prompt, add a source, etc.)
# Then re-apply:
/usr/bin/python3 /Users/thomasassist/.clawdbot/skills/report-generator/scripts/main.py spec-apply am-market-brief
```

Output:
```
Sources (3):
  - spotgamma-am-note: updated
  - cnn-fear-greed: updated
  - spotgamma: exists

Report: am-market-brief (updated)

Spec applied successfully.
```

---

## Example 17: Full Flow — Setup Source, Customize, Add to Report

```bash
# 1. Scaffold the source pipeline
/usr/bin/python3 /Users/thomasassist/.clawdbot/skills/report-generator/scripts/main.py source-setup "Morning Brew" \
    --url "https://www.morningbrew.com/login" \
    --requires-auth \
    --schedule "daily at 6:30 AM" \
    --env-prefix MORNINGBREW

# 2. Update credentials in ~/.clawdbot/.env
# 3. Customize scraper.py (edit # TODO: CUSTOMIZE sections)
# 4. Test: /usr/bin/python3 ~/.clawdbot/data_store/website_scrapes/morning-brew/scripts/scraper.py

# 5. Add to an existing report
/usr/bin/python3 /Users/thomasassist/.clawdbot/skills/report-generator/scripts/main.py report-update market-brief \
    --sources "spotgamma-am,reddit-wsb,morning-brew" \
    --source-prompt 'morning-brew:Extract the top 3 market stories and key takeaways.'
```
