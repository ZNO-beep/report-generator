---
name: report-generator
description: "Define and generate recurring reports from multiple data sources with three-layer output (raw data, per-source analysis, final synthesis). Register reusable sources (files, commands, URLs, other skills) and create report definitions with per-source LLM prompts and a final synthesis prompt. Use this skill when the user wants to: create a report, set up a recurring brief or digest, combine data from multiple sources into one document, manage report templates, define how source data should be analyzed, or view past generated reports."
read_when:
  - "user wants to create, generate, or run a report"
  - "user wants to combine data from multiple sources into one document"
  - "user mentions 'report', 'brief', 'summary', 'digest', or 'newsletter'"
  - "user wants to manage report definitions, templates, or data sources"
  - "user asks to view past generated reports or report history"
  - "user wants to define how a data source should be analyzed or summarized"
  - "user wants to set up a new web scraping source or pipeline"
  - "user mentions 'source-setup', 'source-import', or 'scaffold a scraper'"
---

# Report Generator

Define, generate, and manage recurring reports from multiple data sources. Three-layer output: raw source data → per-source LLM analysis → final synthesized report.

**Base command** (all subcommands start with this):
```
/usr/bin/python3 /Users/thomasassist/.clawdbot/skills/report-generator/scripts/main.py
```

## Three-Layer Architecture

Each report generation run produces three layers of files:

| Layer | Files | Who Creates | Description |
|---|---|---|---|
| 1. Raw Data | `raw_{source-id}.md` | `fetch-sources` (automatic) | Unprocessed data from each source |
| 2. Source Analysis | `analysis_{source-id}.md` | Clawdbot (LLM + `save-source-analysis`) | Per-source analysis using source-specific prompts |
| 3. Final Report | `{Name}_final.md` | Clawdbot (LLM + `save-final-report`) | Synthesized report with links to Layers 1 & 2 |

All files for one run live in: `~/.clawdbot/data_store/reports/{report-name}/{YYYYMMDD_HHMM}/`

## Choosing the Right Command

| User Intent | Command | Key Flags |
|---|---|---|
| "Add a new data source" | `source-add` | `--type`, `--config` |
| "Set up a new web scraper" | `source-setup` | `--url`, `--schedule`, `--requires-auth` |
| "Import existing scraper pipeline" | `source-import` | `--output-dir`, `--scraper-path` |
| "Show me my data sources" | `source-list` | `--json`, `--type` |
| "Test if a source works" | `source-test` | source_id |
| "Create a new report" | `report-create` | `--sources`, `--source-prompt`, `--synthesis-prompt` |
| "Show me my reports" | `report-list` | `--json` |
| "Generate a report" | Use 3-step workflow below | — |
| "View past reports" | `report-history` | `--limit` |
| "What files were in that run?" | `show-run` | `--run-dir` |
| "Change a report's prompt" | `report-update` | `--synthesis-prompt`, `--source-prompt` |

## Workflow: How to Generate a Report

**Step 1 — Fetch sources (creates raw files automatically):**
```bash
/usr/bin/python3 /Users/thomasassist/.clawdbot/skills/report-generator/scripts/main.py fetch-sources <report-id>
```
This creates a timestamped run directory and saves `raw_{source-id}.md` for each source. It prints a manifest with file paths and prompts.

**Step 2 — For EACH source, apply the per-source prompt:**
1. Read the raw file path from the manifest
2. Read the raw file content
3. Apply the per-source prompt (shown in manifest) using LLM synthesis
4. Write the analysis to a temp file
5. Save it:
```bash
/usr/bin/python3 /Users/thomasassist/.clawdbot/skills/report-generator/scripts/main.py save-source-analysis <report-id> \
    --source-id <source-id> \
    --run-dir <path-from-manifest> \
    --content /tmp/analysis_output.md
```

**Step 3 — Apply the synthesis prompt to produce the final report:**
1. Read ALL `analysis_{source-id}.md` files from the run directory
2. Apply the synthesis prompt (shown in manifest) using LLM synthesis
3. Include source reference links in the final report (see Final Report Template below)
4. Write to temp file and save:
```bash
/usr/bin/python3 /Users/thomasassist/.clawdbot/skills/report-generator/scripts/main.py save-final-report <report-id> \
    --run-dir <path-from-manifest> \
    --content /tmp/final_report.md
```

## Source Management

### source-add — Register a new data source
```bash
/usr/bin/python3 /Users/thomasassist/.clawdbot/skills/report-generator/scripts/main.py source-add "Source Name" \
    --type file|command|url|skill \
    --config '{"key": "value"}' \
    --description "What this source provides" \
    --refresh-policy always|if_older_than|manual \
    --refresh-minutes 60
```

### source-list — List all sources
```bash
/usr/bin/python3 /Users/thomasassist/.clawdbot/skills/report-generator/scripts/main.py source-list [--json] [--type file]
```

### source-show / source-update / source-remove / source-test
```bash
/usr/bin/python3 /Users/thomasassist/.clawdbot/skills/report-generator/scripts/main.py source-show <source-id>
/usr/bin/python3 /Users/thomasassist/.clawdbot/skills/report-generator/scripts/main.py source-update <source-id> --config '...'
/usr/bin/python3 /Users/thomasassist/.clawdbot/skills/report-generator/scripts/main.py source-remove <source-id> [--force]
/usr/bin/python3 /Users/thomasassist/.clawdbot/skills/report-generator/scripts/main.py source-test <source-id>
```

## Source Types

| Type | Config JSON | Example |
|---|---|---|
| `file` | `{"path": "/absolute/or/~/glob*.md", "pick": "latest"}` | Read newest SpotGamma note |
| `command` | `{"command": "/usr/bin/python3", "args": ["/path/to/script.py", "--flag"], "timeout": 30}` | Run reddit scraper |
| `url` | `{"url": "https://api.example.com/data", "headers": {"Authorization": "Bearer ..."}}` | Fetch API data |
| `skill` | `{"skill_name": "reddit-scraper", "args": ["--subreddit", "stocks", "--limit", "10"]}` | Run another clawdbot skill |

## Report Management

### report-create
```bash
/usr/bin/python3 /Users/thomasassist/.clawdbot/skills/report-generator/scripts/main.py report-create "Report Name" \
    --sources "source-id-1,source-id-2" \
    --source-prompt 'source-id-1:Extract key levels and sentiment.' \
    --source-prompt 'source-id-2:Summarize top themes.' \
    --synthesis-prompt "Produce a concise morning brief." \
    --description "Daily market overview"
```

**Per-source prompts** are passed as `--source-prompt 'id:prompt'` (repeatable). Sources without explicit prompts get a default: "Summarize the key information from this source."

### report-show / report-update / report-delete / report-history
```bash
/usr/bin/python3 /Users/thomasassist/.clawdbot/skills/report-generator/scripts/main.py report-show <report-id> [--json]
/usr/bin/python3 /Users/thomasassist/.clawdbot/skills/report-generator/scripts/main.py report-update <report-id> --synthesis-prompt "New prompt"
/usr/bin/python3 /Users/thomasassist/.clawdbot/skills/report-generator/scripts/main.py report-update <report-id> --source-prompt 'source-id:New per-source prompt'
/usr/bin/python3 /Users/thomasassist/.clawdbot/skills/report-generator/scripts/main.py report-delete <report-id>
/usr/bin/python3 /Users/thomasassist/.clawdbot/skills/report-generator/scripts/main.py report-history <report-id> --limit 5
```

## Final Report Template

When generating the final report (Step 3), include source reference links at the bottom:

```markdown
# Report Title — Date

[Synthesized content here...]

---
## Source References

### Raw Data
- [Source Name 1 (raw)](./raw_source-id-1.md)
- [Source Name 2 (raw)](./raw_source-id-2.md)

### Source Analyses
- [Source Name 1 Analysis](./analysis_source-id-1.md)
- [Source Name 2 Analysis](./analysis_source-id-2.md)
```

## Setting Up a New Source Pipeline

Use `source-setup` to scaffold a complete pipeline (Playwright scraper, shell wrapper, cron job, credentials):

```bash
/usr/bin/python3 /Users/thomasassist/.clawdbot/skills/report-generator/scripts/main.py source-setup "Source Name" \
    --url "https://site.com/login" \
    --requires-auth \
    --schedule "daily at 9:00 AM" \
    --notify \
    --env-prefix SOURCENAME
```

**What it creates:**
1. `~/.clawdbot/data_store/website_scrapes/{source-name}/scripts/scraper.py` — Playwright scraper with `# TODO: CUSTOMIZE` markers
2. `~/.clawdbot/data_store/website_scrapes/{source-name}/scripts/run_scrape.sh` — Shell wrapper
3. `~/.clawdbot/data_store/website_scrapes/{source-name}/config.json` — Pipeline config
4. Credential placeholders in `~/.clawdbot/.env`
5. Cron job via cron-job-manager
6. Source registered in `sources.json` (file type, picks latest `*.md`)

**Non-auth sources** (omit `--requires-auth`): Generates a simpler `urllib`-based fetcher instead of Playwright.

**After setup:** Customize the scraper's `# TODO: CUSTOMIZE` sections for navigation, content extraction, and text cleanup.

### Source Pipeline Directory Structure

```
~/.clawdbot/data_store/website_scrapes/{source-name}/
├── scripts/
│   ├── scraper.py              # Playwright or urllib scraper
│   └── run_scrape.sh           # Shell wrapper
├── config.json                 # Pipeline config (reference)
└── *.md                        # Scraped output files
```

## Importing an Existing Source Pipeline

Use `source-import` to register an existing scraper (like SpotGamma) without moving files:

```bash
/usr/bin/python3 /Users/thomasassist/.clawdbot/skills/report-generator/scripts/main.py source-import "Source Name" \
    --scraper-path /path/to/scraper.py \
    --wrapper-path /path/to/wrapper.sh \
    --output-dir /path/to/output \
    --cron-job-id existing-job-id \
    --env-prefix ENVPREFIX
```

This creates `config.json` and registers the source — existing scripts are NOT moved or copied.

## Common Mistakes (WRONG Formats)

| Wrong | Why | Correct |
|---|---|---|
| `--config {"path": "file.md"}` | JSON must be quoted | `--config '{"path": "file.md"}'` |
| `--config '{"command": "script.py"}'` | Command must be absolute path | `--config '{"command": "/usr/bin/python3"}'` |
| `--source-prompt 'bad format'` | Missing colon separator | `--source-prompt 'source-id:prompt text'` |
| `--sources "id1 id2"` | Space-separated | `--sources "id1,id2"` |
| `--type File` | Case-sensitive | `--type file` |
| `source-add "Name" --config '{}'` | Missing --type | `source-add "Name" --type file --config '{}'` |

## Error Handling

| Error | Cause | Fix |
|---|---|---|
| "Source 'X' already exists" | Duplicate name | Choose a different name or use `source-update` |
| "Source 'X' not found" | Wrong ID | Run `source-list` to see available IDs |
| "Source 'X' is referenced by reports" | Can't delete | Use `--force` or remove from reports first |
| "Report 'X' not found" | Wrong ID | Run `report-list` to see available IDs |
| "No files matching glob" | File source path has no matches | Check the glob path with `ls` |
| "Content file not found" | Wrong --content path | Verify the temp file exists |
| "Run directory does not exist" | Wrong --run-dir | Use the path from fetch-sources output |

## Data Storage

- **Source registry**: `~/.clawdbot/skills/report-generator/sources.json`
- **Report registry**: `~/.clawdbot/skills/report-generator/reports.json`
- **Source cache**: `~/.clawdbot/skills/report-generator/.cache/`
- **Report output**: `~/.clawdbot/data_store/reports/{report-name}/{YYYYMMDD_HHMM}/`
- **Source pipelines**: `~/.clawdbot/data_store/website_scrapes/{source-name}/` (scripts + output)

## Interactive Report Setup (Spec-Based Flow)

When a user wants to create a new report with multiple sources, use the **spec-based conversational flow**. A report spec is a JSON file that declaratively captures the entire report definition — clawdbot builds it through guided conversation.

### Step 1: Report Name and Purpose
Ask: "What would you like to call this report? And briefly, what's its purpose?"

Use the answer to set `report.name` and `report.description`. The prompt engine auto-generates a synthesis prompt based on domain keywords.

### Step 2: Source Identification
Ask: "What data sources should this report include?"

Check if any existing sources are registered:
```bash
/usr/bin/python3 /Users/thomasassist/.clawdbot/skills/report-generator/scripts/main.py source-list
```

### Step 3: Source Details (per NEW source)
For each new source, collect:
- **Website URL**: Main URL of the data source
- **Auth method**: Does it need login? (email/password, Google OAuth, or none)
- **Content location**: What page/section has the target data after login?
- **Content description**: Brief description of what the content contains
- **Schedule**: How often to scrape (e.g. "daily at 7:15 AM")

### Step 4: Credentials (for authenticated sources)
- **email_password**: Generate `.env` entries with `env_prefix`. Ask user to provide email and password. Save to `~/.clawdbot/.env`. **NEVER echo credentials back.**
- **google_oauth / browser_session**: Explain the persistent context flow — user must run with `--headed` once to complete login manually. No credentials stored in `.env`.
- **No auth**: Skip this step.

### Step 5: Prompts
Generate smart defaults using the prompts engine (domain-aware heuristics). Present each prompt to the user and allow customization:
- Per-source analysis prompts (what to extract from each source)
- Synthesis prompt (how to combine all analyses into the final report)

### Step 6: Review Spec
Build the complete spec JSON, save to `specs/`, show preview:
```bash
/usr/bin/python3 /Users/thomasassist/.clawdbot/skills/report-generator/scripts/main.py spec-create --from-json '<JSON>'
/usr/bin/python3 /Users/thomasassist/.clawdbot/skills/report-generator/scripts/main.py spec-show <slug>
```

### Step 7: Apply
After user confirmation, apply the spec:
```bash
/usr/bin/python3 /Users/thomasassist/.clawdbot/skills/report-generator/scripts/main.py spec-apply <slug>
```
Report what was created and list manual next steps (customize scrapers, set credentials, test pipelines).

### Spec Commands Reference

| Command | Purpose |
|---|---|
| `spec-create "Name"` | Create skeleton spec |
| `spec-create --from-json '{...}'` | Create spec from full JSON |
| `spec-show <slug>` | Human-readable preview |
| `spec-show <slug> --json` | Raw JSON output |
| `spec-validate <slug>` | Check for issues |
| `spec-apply <slug>` | Create everything in the spec |
| `spec-apply <slug> --dry-run` | Preview without making changes |
| `spec-list` | List all saved specs |

### Auth Method Decision Tree

```
Does the site require login?
├── No → type: "simple_fetcher" (urllib, no auth)
├── Yes, email + password form?
│   └── type: "scraper", auth.method: "email_password"
│       → Playwright form-fill, credentials in .env
├── Yes, Google OAuth / SSO?
│   └── type: "scraper", auth.method: "google_oauth"
│       → Persistent browser context, manual first login with --headed
└── Yes, but login is complex / multi-step?
    └── type: "scraper", auth.method: "browser_session"
        → Same as google_oauth — persistent context
```

### Spec Source Types

| Spec `type` | What it creates | Auth |
|---|---|---|
| `scraper` | Playwright pipeline (scraper.py + wrapper + cron) | email_password or google_oauth |
| `simple_fetcher` | urllib pipeline (scraper.py + wrapper + cron) | none |
| `url` | Source registration (url type) | none |
| `existing_source` | References an already-registered source | n/a |
| `command` | Source registration (command type) | n/a |
| `file` | Source registration (file type) | n/a |

### Credential Security Rules

- **NEVER store credentials in spec files** — only `env_prefix` and `auth.method`
- **Credentials live only in `~/.clawdbot/.env`**
- **NEVER echo credentials back** to the user — only confirm "Credentials saved for {PREFIX}"
- **Google OAuth**: no credentials in `.env`; uses persistent browser session instead

## Limitations

- No external Python dependencies — stdlib only (`/usr/bin/python3`)
- URL source type does not support authentication (use `command` type with curl for authenticated APIs)
- Delivery channels (Telegram, email, WhatsApp) not yet implemented — file output only
- The skill fetches data and manages files; all LLM synthesis is done by clawdbot
- Source IDs are auto-generated slugs from the name (lowercase, hyphens)
