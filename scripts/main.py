#!/usr/bin/env python3
"""
Report Generator CLI — entry point for all subcommands.

Usage:
    /usr/bin/python3 /Users/thomasassist/.clawdbot/skills/report-generator/scripts/main.py <subcommand>

Stdlib only — runs on /usr/bin/python3 (Apple Python 3.9.6).
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime
from pathlib import Path

# Ensure sibling modules are importable
SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))

from store import SourceStore, ReportStore, DEFAULT_SOURCE_PROMPT, DEFAULT_SYNTHESIS_PROMPT
from fetcher import fetch_source, fetch_all_for_report
from templates import generate_scraper, generate_wrapper, generate_config
from spec import ReportSpec

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------
HOME = os.path.expanduser("~")
CLAWDBOT_DIR = os.path.join(HOME, ".clawdbot")
SKILL_DIR = os.path.join(CLAWDBOT_DIR, "skills", "report-generator")


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _json_out(obj):
    """Print JSON with indentation."""
    print(json.dumps(obj, indent=2, default=str))


def _parse_source_prompt(value: str) -> tuple[str, str]:
    """Parse 'source-id:prompt text' into (source_id, prompt)."""
    idx = value.find(":")
    if idx == -1:
        raise argparse.ArgumentTypeError(
            f"Invalid --source-prompt format: '{value}'. Expected 'source-id:prompt text'."
        )
    return value[:idx].strip(), value[idx + 1:].strip()


# ---------------------------------------------------------------------------
# Source subcommands
# ---------------------------------------------------------------------------

def cmd_source_add(args, source_store: SourceStore):
    try:
        config = json.loads(args.config)
    except json.JSONDecodeError as e:
        print(f"ERROR: Invalid JSON in --config: {e}", file=sys.stderr)
        sys.exit(1)

    try:
        source = source_store.add(
            name=args.name,
            source_type=args.type,
            config=config,
            description=args.description or "",
            refresh_policy=args.refresh_policy or "always",
            refresh_minutes=args.refresh_minutes,
        )
        print(f"Added source: {source['id']}")
        print(f"  Name:    {source['name']}")
        print(f"  Type:    {source['type']}")
        print(f"  Refresh: {source['refresh_policy']}")
    except ValueError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        sys.exit(1)


def cmd_source_list(args, source_store: SourceStore):
    sources = source_store.list_sources(type_filter=args.type)
    if args.json:
        _json_out(sources)
        return

    if not sources:
        print("No sources registered. Use 'source-add' to register one.")
        return

    print(f"\n{'ID':<25} {'Type':<10} {'Refresh':<15} {'Name'}")
    print("-" * 75)
    for s in sources:
        print(f"{s['id']:<25} {s['type']:<10} {s['refresh_policy']:<15} {s['name']}")
    print()


def cmd_source_show(args, source_store: SourceStore):
    source = source_store.get(args.source_id)
    if source is None:
        print(f"ERROR: Source '{args.source_id}' not found.", file=sys.stderr)
        sys.exit(1)
    _json_out(source)


def cmd_source_update(args, source_store: SourceStore):
    kwargs = {}
    if args.name:
        kwargs["name"] = args.name
    if args.description is not None:
        kwargs["description"] = args.description
    if args.config:
        try:
            kwargs["config"] = json.loads(args.config)
        except json.JSONDecodeError as e:
            print(f"ERROR: Invalid JSON in --config: {e}", file=sys.stderr)
            sys.exit(1)
    if args.refresh_policy:
        kwargs["refresh_policy"] = args.refresh_policy
    if args.refresh_minutes is not None:
        kwargs["refresh_minutes"] = args.refresh_minutes

    if not kwargs:
        print("ERROR: No fields to update. Provide at least one flag.", file=sys.stderr)
        sys.exit(1)

    try:
        source = source_store.update(args.source_id, **kwargs)
        print(f"Updated source: {source['id']}")
    except ValueError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        sys.exit(1)


def cmd_source_remove(args, source_store: SourceStore):
    try:
        source_store.remove(args.source_id, force=args.force)
        print(f"Removed source: {args.source_id}")
    except ValueError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        sys.exit(1)


def cmd_source_test(args, source_store: SourceStore):
    source = source_store.get(args.source_id)
    if source is None:
        print(f"ERROR: Source '{args.source_id}' not found.", file=sys.stderr)
        sys.exit(1)

    print(f"Testing source '{source['name']}' ({source['type']})...")
    result = fetch_source(source, force_refresh=True)

    print(f"Status: {result['status']}")
    print(f"From cache: {result['from_cache']}")
    print(f"Data length: {len(result['data'])} chars")
    print(f"\n--- Preview (first 500 chars) ---")
    print(result["data"][:500])
    if len(result["data"]) > 500:
        print(f"\n... ({len(result['data']) - 500} more chars)")


# ---------------------------------------------------------------------------
# Report subcommands
# ---------------------------------------------------------------------------

def cmd_report_create(args, source_store: SourceStore, report_store: ReportStore):
    # Parse source IDs
    source_ids = [s.strip() for s in args.sources.split(",") if s.strip()]

    # Build sources dict with per-source prompts
    sources = {}
    source_prompts = {}
    if args.source_prompt:
        for sp in args.source_prompt:
            sid, prompt = _parse_source_prompt(sp)
            source_prompts[sid] = prompt

    for sid in source_ids:
        prompt = source_prompts.get(sid, DEFAULT_SOURCE_PROMPT)
        sources[sid] = {"prompt": prompt}

    try:
        report = report_store.create(
            name=args.name,
            sources=sources,
            synthesis_prompt=args.synthesis_prompt or DEFAULT_SYNTHESIS_PROMPT,
            description=args.description or "",
            filename_template=args.filename_template or "{name}_final.md",
            source_store=source_store,
        )
        print(f"Created report: {report['id']}")
        print(f"  Name:      {report['name']}")
        print(f"  Sources:   {', '.join(report['sources'].keys())}")
        print(f"  Output:    {report['output_dir']}")
    except ValueError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        sys.exit(1)


def cmd_report_list(args, report_store: ReportStore):
    reports = report_store.list_reports()
    if args.json:
        _json_out(reports)
        return

    if not reports:
        print("No reports defined. Use 'report-create' to create one.")
        return

    print(f"\n{'ID':<25} {'Sources':<8} {'Generated':<6} {'Name'}")
    print("-" * 65)
    for r in reports:
        src_count = len(r.get("sources", {}))
        gen_count = r.get("stats", {}).get("generation_count", 0)
        print(f"{r['id']:<25} {src_count:<8} {gen_count:<6} {r['name']}")
    print()


def cmd_report_show(args, report_store: ReportStore):
    report = report_store.get(args.report_id)
    if report is None:
        print(f"ERROR: Report '{args.report_id}' not found.", file=sys.stderr)
        sys.exit(1)

    if args.json:
        _json_out(report)
        return

    print(f"\n{'='*60}")
    print(f"REPORT: {report['name']}")
    print(f"ID: {report['id']}")
    print(f"Description: {report.get('description', '(none)')}")
    print(f"{'='*60}")
    print(f"\nSources ({len(report['sources'])}):")
    for sid, conf in report["sources"].items():
        print(f"  - {sid}")
        prompt = conf.get("prompt", "(none)")
        if len(prompt) > 80:
            prompt = prompt[:77] + "..."
        print(f"    Prompt: {prompt}")
    print(f"\nSynthesis Prompt:")
    print(f"  {report['synthesis_prompt']}")
    print(f"\nOutput:    {report['output_dir']}")
    print(f"Template:  {report['filename_template']}")
    print(f"Created:   {report['created_at'][:19]}")
    print(f"Updated:   {report['updated_at'][:19]}")
    stats = report.get("stats", {})
    print(f"\nStats:")
    print(f"  Generated: {stats.get('generation_count', 0)} times")
    print(f"  Last run:  {stats.get('last_generated', 'never')}")
    print(f"  Last dir:  {stats.get('last_run_dir', 'n/a')}")
    print()


def cmd_report_update(args, source_store: SourceStore, report_store: ReportStore):
    kwargs = {}
    if args.name:
        kwargs["name"] = args.name
    if args.description is not None:
        kwargs["description"] = args.description
    if args.synthesis_prompt:
        kwargs["synthesis_prompt"] = args.synthesis_prompt

    if args.filename_template:
        kwargs["filename_template"] = args.filename_template

    # Handle sources update
    if args.sources:
        source_ids = [s.strip() for s in args.sources.split(",") if s.strip()]
        # Get existing report to preserve prompts
        report = report_store.get(args.report_id)
        if report is None:
            print(f"ERROR: Report '{args.report_id}' not found.", file=sys.stderr)
            sys.exit(1)
        existing_sources = report.get("sources", {})

        sources = {}
        for sid in source_ids:
            if sid in existing_sources:
                sources[sid] = existing_sources[sid]
            else:
                sources[sid] = {"prompt": DEFAULT_SOURCE_PROMPT}
        kwargs["sources"] = sources

    # Handle per-source prompt updates (can be used without --sources)
    if args.source_prompt:
        if "sources" not in kwargs:
            report = report_store.get(args.report_id)
            if report is None:
                print(f"ERROR: Report '{args.report_id}' not found.", file=sys.stderr)
                sys.exit(1)
            kwargs["sources"] = dict(report.get("sources", {}))

        for sp in args.source_prompt:
            sid, prompt = _parse_source_prompt(sp)
            if sid in kwargs["sources"]:
                kwargs["sources"][sid]["prompt"] = prompt
            else:
                print(f"WARNING: Source '{sid}' not in report, skipping prompt update.", file=sys.stderr)

    if not kwargs:
        print("ERROR: No fields to update. Provide at least one flag.", file=sys.stderr)
        sys.exit(1)

    try:
        report = report_store.update(args.report_id, source_store=source_store, **kwargs)
        print(f"Updated report: {report['id']}")
    except ValueError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        sys.exit(1)


def cmd_report_delete(args, report_store: ReportStore):
    try:
        report_store.delete(args.report_id)
        print(f"Deleted report: {args.report_id}")
    except ValueError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        sys.exit(1)


def cmd_report_history(args, report_store: ReportStore):
    try:
        runs = report_store.get_history(args.report_id, limit=args.limit)
    except ValueError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        sys.exit(1)

    if args.json:
        _json_out(runs)
        return

    if not runs:
        print(f"No generation history for report '{args.report_id}'.")
        return

    print(f"\nGeneration History: {args.report_id}")
    print(f"{'Timestamp':<18} {'Files':<8} {'Run Directory'}")
    print("-" * 80)
    for run in runs:
        print(f"{run['timestamp']:<18} {run['file_count']:<8} {run['run_dir']}")
    print()


# ---------------------------------------------------------------------------
# Execution subcommands
# ---------------------------------------------------------------------------

def cmd_fetch_sources(args, source_store: SourceStore, report_store: ReportStore):
    report = report_store.get(args.report_id)
    if report is None:
        print(f"ERROR: Report '{args.report_id}' not found.", file=sys.stderr)
        sys.exit(1)

    # Create timestamped run directory
    run_dir = report_store.create_run_dir(args.report_id)

    # Fetch all sources
    manifest = fetch_all_for_report(
        report=report,
        source_store=source_store,
        run_dir=run_dir,
        force_refresh=args.force_refresh,
    )

    # Print manifest
    print(f"=== REPORT: {manifest['report_name']} ===")
    print(f"Run directory: {manifest['run_dir']}")
    print(f"Sources: {manifest['source_count']}")
    print(f"Fetched: {manifest['fetched_at']}")
    print()

    for src in manifest["sources"]:
        print(f"=== SOURCE: {src['source_name']} ({src['source_id']}) ===")
        print(f"Type: {src['type']} | Status: {src['status']} | Fetched: {src['fetched_at']}")
        if src.get("from_cache"):
            print("(from cache)")
        print(f"Raw file: {src['raw_file']}")
        print(f"Per-source prompt: {src['prompt']}")
        print(f"=== END SOURCE ===")
        print()

    print(f"=== SYNTHESIS PROMPT ===")
    print(manifest["synthesis_prompt"])
    print(f"=== END SYNTHESIS PROMPT ===")


def cmd_save_source_analysis(args, report_store: ReportStore):
    report = report_store.get(args.report_id)
    if report is None:
        print(f"ERROR: Report '{args.report_id}' not found.", file=sys.stderr)
        sys.exit(1)

    # Validate source ID belongs to the report
    if args.source_id not in report.get("sources", {}):
        print(
            f"ERROR: Source '{args.source_id}' is not part of report '{args.report_id}'.",
            file=sys.stderr,
        )
        sys.exit(1)

    # Validate run directory exists
    run_dir = os.path.expanduser(args.run_dir)
    if not os.path.isdir(run_dir):
        print(f"ERROR: Run directory does not exist: {run_dir}", file=sys.stderr)
        sys.exit(1)

    # Read content from file
    content_path = os.path.expanduser(args.content)
    if not os.path.exists(content_path):
        print(f"ERROR: Content file not found: {content_path}", file=sys.stderr)
        sys.exit(1)

    with open(content_path, "r", encoding="utf-8") as f:
        content = f.read()

    # Save analysis file
    analysis_filename = f"analysis_{args.source_id}.md"
    analysis_path = os.path.join(run_dir, analysis_filename)
    with open(analysis_path, "w", encoding="utf-8") as f:
        f.write(content)

    print(f"Saved source analysis: {analysis_path}")


def cmd_save_final_report(args, report_store: ReportStore):
    report = report_store.get(args.report_id)
    if report is None:
        print(f"ERROR: Report '{args.report_id}' not found.", file=sys.stderr)
        sys.exit(1)

    # Validate run directory exists
    run_dir = os.path.expanduser(args.run_dir)
    if not os.path.isdir(run_dir):
        print(f"ERROR: Run directory does not exist: {run_dir}", file=sys.stderr)
        sys.exit(1)

    # Read content from file
    content_path = os.path.expanduser(args.content)
    if not os.path.exists(content_path):
        print(f"ERROR: Content file not found: {content_path}", file=sys.stderr)
        sys.exit(1)

    with open(content_path, "r", encoding="utf-8") as f:
        content = f.read()

    # Generate filename from template
    template = report.get("filename_template", "{name}_final.md")
    now = datetime.now()
    name_slug = report["name"].replace(" ", "_")
    filename = template.format(
        name=name_slug,
        MMDDYYYY=now.strftime("%m%d%Y"),
        HHMM=now.strftime("%H%M"),
        YYYYMMDD=now.strftime("%Y%m%d"),
        timestamp=now.strftime("%Y%m%d_%H%M"),
    )

    final_path = os.path.join(run_dir, filename)
    with open(final_path, "w", encoding="utf-8") as f:
        f.write(content)

    # Update stats
    report_store.record_generation(args.report_id, run_dir)

    print(f"Saved final report: {final_path}")
    print(f"Generation #{report['stats']['generation_count'] + 1} recorded.")


def cmd_show_run(args, report_store: ReportStore):
    report = report_store.get(args.report_id)
    if report is None:
        print(f"ERROR: Report '{args.report_id}' not found.", file=sys.stderr)
        sys.exit(1)

    run_dir = os.path.expanduser(args.run_dir)
    if not os.path.isdir(run_dir):
        print(f"ERROR: Run directory does not exist: {run_dir}", file=sys.stderr)
        sys.exit(1)

    files = sorted(Path(run_dir).iterdir())
    print(f"\nRun: {run_dir}")
    print(f"Report: {report['name']}")
    print(f"Files: {len(files)}")
    print(f"\n{'Type':<12} {'Size':>10} {'File'}")
    print("-" * 60)

    for f in files:
        if not f.is_file():
            continue
        size = f.stat().st_size
        if f.name.startswith("raw_"):
            ftype = "Layer 1"
        elif f.name.startswith("analysis_"):
            ftype = "Layer 2"
        elif "final" in f.name:
            ftype = "Layer 3"
        else:
            ftype = "Other"

        if size >= 1024:
            size_str = f"{size / 1024:.1f} KB"
        else:
            size_str = f"{size} B"

        print(f"{ftype:<12} {size_str:>10} {f.name}")

    print()


# ---------------------------------------------------------------------------
# Source pipeline scaffolding subcommands
# ---------------------------------------------------------------------------

def cmd_source_setup(args, source_store: SourceStore):
    import stat
    import subprocess

    name = args.name
    slug = SourceStore.make_id(name)
    url = args.url
    requires_auth = args.requires_auth
    schedule = args.schedule
    notify = args.notify
    env_prefix = args.env_prefix or slug.upper().replace("-", "_")
    description = args.description or f"Scraped content from {name}"

    # Paths
    base_dir = os.path.join(HOME, ".clawdbot", "data_store", "website_scrapes", slug)
    scripts_dir = os.path.join(base_dir, "scripts")
    scraper_path = os.path.join(scripts_dir, "scraper.py")
    wrapper_path = os.path.join(scripts_dir, "run_scrape.sh")
    config_path = os.path.join(base_dir, "config.json")
    env_file = os.path.join(HOME, ".clawdbot", ".env")
    cron_job_id = f"{slug}-scrape"

    # 1. Create directory structure
    os.makedirs(scripts_dir, exist_ok=True)
    print(f"Created directory: {scripts_dir}")

    # 2. Generate scraper script
    scraper_code = generate_scraper(
        source_name=name,
        env_prefix=env_prefix,
        login_url=url,
        requires_auth=requires_auth,
    )
    with open(scraper_path, "w", encoding="utf-8") as f:
        f.write(scraper_code)
    os.chmod(scraper_path, os.stat(scraper_path).st_mode | stat.S_IEXEC)
    print(f"Generated scraper: {scraper_path}")

    # 3. Generate shell wrapper
    wrapper_code = generate_wrapper(
        source_name=name,
        source_slug=slug,
        notify_telegram=notify,
    )
    with open(wrapper_path, "w", encoding="utf-8") as f:
        f.write(wrapper_code)
    os.chmod(wrapper_path, os.stat(wrapper_path).st_mode | stat.S_IEXEC)
    print(f"Generated wrapper: {wrapper_path}")

    # 4. Add credential placeholders to .env (if auth required)
    if requires_auth:
        placeholders = [
            f"{env_prefix}_URL={url}",
            f"{env_prefix}_EMAIL=your-email@example.com",
            f"{env_prefix}_PASSWORD=your-password-here",
        ]

        # Check which keys already exist
        existing_env = ""
        if os.path.exists(env_file):
            with open(env_file, "r", encoding="utf-8") as f:
                existing_env = f.read()

        new_entries = []
        for entry in placeholders:
            key = entry.split("=", 1)[0]
            if key not in existing_env:
                new_entries.append(entry)

        if new_entries:
            with open(env_file, "a", encoding="utf-8") as f:
                f.write(f"\n# {name} credentials (added by source-setup)\n")
                for entry in new_entries:
                    f.write(f"{entry}\n")
            print(f"Added credential placeholders to {env_file}")
        else:
            print(f"Credential keys already exist in {env_file} — skipped.")

    # 5. Register cron job via cron-job-manager
    cron_manager = os.path.join(
        HOME, ".clawdbot", "skills", "cron-job-manager", "scripts", "cron_manager.py"
    )
    if os.path.exists(cron_manager):
        cron_cmd = [
            "/usr/bin/python3", cron_manager, "create", f"{name} Scrape",
            "--command", f"/bin/bash {wrapper_path}",
            "--schedule", schedule,
            "--description", f"Automated scraper for {name}",
        ]
        if notify:
            cron_cmd.append("--notify")

        try:
            result = subprocess.run(
                cron_cmd,
                capture_output=True,
                text=True,
                timeout=15,
            )
            if result.returncode == 0:
                print(f"Cron job created: {cron_job_id}")
                if result.stdout.strip():
                    print(f"  {result.stdout.strip()}")
            else:
                print(f"WARNING: Cron job creation returned code {result.returncode}")
                if result.stderr.strip():
                    print(f"  {result.stderr.strip()}")
        except subprocess.TimeoutExpired:
            print(f"WARNING: Cron job creation timed out. Create manually:")
            print(f"  /usr/bin/python3 {cron_manager} create \"{name} Scrape\" \\")
            print(f"    --command \"/bin/bash {wrapper_path}\" \\")
            print(f"    --schedule \"{schedule}\"")
        except Exception as e:
            print(f"WARNING: Could not create cron job: {e}")
    else:
        print(f"WARNING: cron-job-manager not found at {cron_manager}")
        print(f"  Create the cron job manually when ready.")

    # 6. Register as a report-generator source (type: file)
    file_config = {
        "path": os.path.join(base_dir, "*.md"),
        "pick": "latest",
    }
    try:
        source = source_store.add(
            name=name,
            source_type="file",
            config=file_config,
            description=description,
            refresh_policy="always",
        )
        print(f"Source registered: {source['id']} (file type, picks latest *.md)")
    except ValueError as e:
        # May already exist
        print(f"Source registration: {e}")

    # 7. Save config.json
    pipeline_config = generate_config(
        source_id=slug,
        source_name=name,
        description=description,
        url=url,
        requires_auth=requires_auth,
        env_prefix=env_prefix,
        schedule=schedule,
        output_dir=base_dir,
        scraper_path=scraper_path,
        wrapper_path=wrapper_path,
        cron_job_id=cron_job_id,
        notify_telegram=notify,
    )
    with open(config_path, "w", encoding="utf-8") as f:
        json.dump(pipeline_config, f, indent=2)
    print(f"Config saved: {config_path}")

    # 8. Print summary
    print(f"\n{'='*60}")
    print(f"Source pipeline created: {slug}")
    print(f"{'='*60}")
    print(f"\nFiles generated:")
    print(f"  Scraper:  {scraper_path}")
    print(f"  Wrapper:  {wrapper_path}")
    print(f"  Config:   {config_path}")

    if requires_auth:
        print(f"\nCredentials (update these in {env_file}):")
        print(f"  {env_prefix}_URL={url}")
        print(f"  {env_prefix}_EMAIL=your-email@example.com")
        print(f"  {env_prefix}_PASSWORD=your-password-here")

    print(f"\nCron job: {cron_job_id} ({schedule})")
    print(f"Source registered: {slug} (file type, picks latest *.md)")

    print(f"\nNext steps:")
    print(f"  1. {'Update credentials in ' + env_file if requires_auth else '(no auth required)'}")
    print(f"  2. Customize the scraper: {scraper_path}")
    print(f"     - Look for # TODO: CUSTOMIZE sections")
    print(f"     - Update navigation steps, content selectors, cleanup logic")
    print(f"  3. Test the scraper: /usr/bin/python3 {scraper_path}")
    print(f"  4. Test the full pipeline: /bin/bash {wrapper_path}")


def cmd_source_import(args, source_store: SourceStore):
    name = args.name
    slug = SourceStore.make_id(name)
    scraper_path = os.path.expanduser(args.scraper_path) if args.scraper_path else None
    wrapper_path = os.path.expanduser(args.wrapper_path) if args.wrapper_path else None
    output_dir = os.path.expanduser(args.output_dir)
    cron_job_id = args.cron_job_id or f"{slug}-scrape"
    env_prefix = args.env_prefix or slug.upper().replace("-", "_")
    file_pattern = args.file_pattern or "*.md"
    description = args.description or f"Imported pipeline for {name}"

    # Validate output directory exists
    if not os.path.isdir(output_dir):
        print(f"ERROR: Output directory does not exist: {output_dir}", file=sys.stderr)
        sys.exit(1)

    # Validate scraper/wrapper exist (if provided)
    if scraper_path and not os.path.exists(scraper_path):
        print(f"WARNING: Scraper not found at: {scraper_path}")
    if wrapper_path and not os.path.exists(wrapper_path):
        print(f"WARNING: Wrapper not found at: {wrapper_path}")

    # 1. Create config.json in the output directory
    config_path = os.path.join(output_dir, "config.json")
    pipeline_config = generate_config(
        source_id=slug,
        source_name=name,
        description=description,
        url=args.url or "",
        requires_auth=bool(args.env_prefix),
        env_prefix=env_prefix,
        schedule=args.schedule or "(imported — check existing cron job)",
        output_dir=output_dir,
        scraper_path=scraper_path or "",
        wrapper_path=wrapper_path or "",
        cron_job_id=cron_job_id,
        notify_telegram=args.notify or False,
        file_pattern=file_pattern,
    )
    with open(config_path, "w", encoding="utf-8") as f:
        json.dump(pipeline_config, f, indent=2)
    print(f"Config saved: {config_path}")

    # 2. Register as a report-generator source (type: file, if not already)
    file_config = {
        "path": os.path.join(output_dir, file_pattern),
        "pick": "latest",
    }
    try:
        source = source_store.add(
            name=name,
            source_type="file",
            config=file_config,
            description=description,
            refresh_policy="always",
        )
        print(f"Source registered: {source['id']} (file type, picks latest {file_pattern})")
    except ValueError as e:
        print(f"Source registration: {e}")

    # 3. Print summary
    print(f"\n{'='*60}")
    print(f"Imported source pipeline: {slug}")
    print(f"{'='*60}")
    print(f"\n  Config:      {config_path}")
    if scraper_path:
        print(f"  Scraper:     {scraper_path}")
    if wrapper_path:
        print(f"  Wrapper:     {wrapper_path}")
    print(f"  Output dir:  {output_dir}")
    print(f"  Cron job ID: {cron_job_id}")
    print(f"  Source ID:   {slug}")
    print(f"\nNote: Existing scripts were NOT moved or copied — paths are recorded in config.json.")


# ---------------------------------------------------------------------------
# Spec subcommands
# ---------------------------------------------------------------------------

def cmd_spec_create(args):
    if args.from_json:
        try:
            spec = ReportSpec.from_json(args.from_json)
        except json.JSONDecodeError as e:
            print(f"ERROR: Invalid JSON: {e}", file=sys.stderr)
            sys.exit(1)
    elif args.name:
        spec = ReportSpec.create_skeleton(
            report_name=args.name,
            description=args.description or "",
        )
    else:
        print("ERROR: Provide either a report name or --from-json.", file=sys.stderr)
        sys.exit(1)

    spec_path = spec.save()
    print(f"Spec saved: {spec_path}")
    print(f"  Report: {spec.data['report']['name']}")
    print(f"  Sources: {len(spec.data.get('sources', []))}")

    if args.show:
        print()
        print(spec.preview())


def cmd_spec_show(args):
    try:
        spec = ReportSpec.load(args.spec_name)
    except FileNotFoundError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        sys.exit(1)

    if args.json:
        print(spec.to_json())
    else:
        print(spec.preview())


def cmd_spec_validate(args, source_store: SourceStore):
    try:
        spec = ReportSpec.load(args.spec_name)
    except FileNotFoundError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        sys.exit(1)

    issues = spec.validate(source_store)
    errors = [i for i in issues if "WARNING:" not in i]
    warnings = [i for i in issues if "WARNING:" in i]

    if not issues:
        print(f"Spec '{args.spec_name}' is valid. No issues found.")
    else:
        if errors:
            print(f"Spec '{args.spec_name}' has {len(errors)} error(s):")
            for i, err in enumerate(errors, 1):
                print(f"  {i}. {err}")
        if warnings:
            print(f"Warnings ({len(warnings)}):")
            for w in warnings:
                print(f"  - {w}")
        if not errors:
            print(f"\nSpec '{args.spec_name}' is valid (with {len(warnings)} warning(s)).")
        else:
            sys.exit(1)


def cmd_spec_apply(args, source_store: SourceStore, report_store: ReportStore):
    try:
        spec = ReportSpec.load(args.spec_name)
    except FileNotFoundError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        sys.exit(1)

    # Validate first
    issues = spec.validate(source_store)
    # Filter out warnings (they don't block apply)
    errors = [i for i in issues if not i.startswith("WARNING:") and "WARNING:" not in i]
    if errors:
        print(f"Spec has {len(errors)} error(s) — fix before applying:")
        for i, err in enumerate(errors, 1):
            print(f"  {i}. {err}")
        sys.exit(1)

    # Show warnings
    warnings = [i for i in issues if "WARNING:" in i]
    if warnings:
        print(f"Warnings ({len(warnings)}):")
        for w in warnings:
            print(f"  - {w}")
        print()

    # Apply
    result = spec.apply(source_store, report_store, dry_run=args.dry_run)

    if args.dry_run:
        print("=== DRY RUN (no changes made) ===\n")

    # Print results
    print(f"Sources ({len(result['sources_created'])}):")
    for src in result["sources_created"]:
        print(f"  - {src['id']}: {src['action']}")

    if result["report"]:
        print(f"\nReport: {result['report']['id']} ({result['report']['action']})")

    if result["warnings"]:
        print(f"\nWarnings:")
        for w in result["warnings"]:
            print(f"  - {w}")

    if not args.dry_run:
        print(f"\nSpec applied successfully.")


def cmd_spec_list(args):
    specs = ReportSpec.list_specs()

    if args.json:
        _json_out(specs)
        return

    if not specs:
        print("No saved specs. Use 'spec-create' to create one.")
        return

    print(f"\n{'Slug':<25} {'Sources':<8} {'Name'}")
    print("-" * 60)
    for s in specs:
        print(f"{s['slug']:<25} {s['sources']:<8} {s['name']}")
    print()


# ---------------------------------------------------------------------------
# Main / argparse
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(
        description="Report Generator — define, generate, and manage recurring reports.",
        prog="report-generator",
    )
    subparsers = parser.add_subparsers(dest="subcommand", help="Available commands")

    # ── Source subcommands ──────────────────────────────────────────────────

    # source-add
    p = subparsers.add_parser("source-add", help="Register a new data source")
    p.add_argument("name", help="Human-readable source name")
    p.add_argument("--type", "-t", required=True, choices=["file", "command", "url", "skill"],
                   help="Source type")
    p.add_argument("--config", required=True, help="JSON config string for the source type")
    p.add_argument("--description", "-d", help="Description of what this source provides")
    p.add_argument("--refresh-policy", choices=["always", "if_older_than", "manual"],
                   default="always", help="Cache refresh policy (default: always)")
    p.add_argument("--refresh-minutes", type=int, help="Minutes before cache expires (for if_older_than)")

    # source-list
    p = subparsers.add_parser("source-list", help="List all registered sources")
    p.add_argument("--json", action="store_true", help="Output as JSON")
    p.add_argument("--type", help="Filter by source type")

    # source-show
    p = subparsers.add_parser("source-show", help="Show details of a source")
    p.add_argument("source_id", help="Source ID (slug)")

    # source-update
    p = subparsers.add_parser("source-update", help="Update a source definition")
    p.add_argument("source_id", help="Source ID (slug)")
    p.add_argument("--name", help="New name")
    p.add_argument("--description", "-d", help="New description")
    p.add_argument("--config", help="New JSON config string")
    p.add_argument("--refresh-policy", choices=["always", "if_older_than", "manual"],
                   help="New refresh policy")
    p.add_argument("--refresh-minutes", type=int, help="New refresh minutes")

    # source-remove
    p = subparsers.add_parser("source-remove", help="Remove a source from the registry")
    p.add_argument("source_id", help="Source ID (slug)")
    p.add_argument("--force", action="store_true", help="Remove even if referenced by reports")

    # source-test
    p = subparsers.add_parser("source-test", help="Fetch a source and preview the output")
    p.add_argument("source_id", help="Source ID (slug)")

    # source-setup
    p = subparsers.add_parser("source-setup",
                              help="Scaffold a complete source pipeline (scraper, wrapper, cron job)")
    p.add_argument("name", help="Human-readable source name")
    p.add_argument("--url", required=True, help="Login or target URL")
    p.add_argument("--requires-auth", action="store_true",
                   help="Whether the site requires login credentials")
    p.add_argument("--schedule", required=True,
                   help="Cron schedule (e.g. 'daily at 9:00 AM')")
    p.add_argument("--notify", action="store_true",
                   help="Send Telegram notification after scrape")
    p.add_argument("--env-prefix",
                   help="Environment variable prefix (default: auto from name)")
    p.add_argument("--description", "-d", help="Source description")

    # source-import
    p = subparsers.add_parser("source-import",
                              help="Import an existing scraper pipeline into the registry")
    p.add_argument("name", help="Human-readable source name")
    p.add_argument("--scraper-path", help="Path to existing scraper script")
    p.add_argument("--wrapper-path", help="Path to existing wrapper script")
    p.add_argument("--output-dir", required=True,
                   help="Path to existing output directory")
    p.add_argument("--cron-job-id", help="Existing cron job ID")
    p.add_argument("--env-prefix", help="Environment variable prefix")
    p.add_argument("--file-pattern", default="*.md",
                   help="Glob pattern for output files (default: *.md)")
    p.add_argument("--url", help="Original URL (for reference)")
    p.add_argument("--schedule", help="Schedule description (for reference)")
    p.add_argument("--notify", action="store_true", help="Whether Telegram is used")
    p.add_argument("--description", "-d", help="Source description")

    # ── Report subcommands ─────────────────────────────────────────────────

    # report-create
    p = subparsers.add_parser("report-create", help="Create a new report definition")
    p.add_argument("name", help="Human-readable report name")
    p.add_argument("--sources", "-s", required=True,
                   help="Comma-separated source IDs")
    p.add_argument("--source-prompt", action="append",
                   help="Per-source prompt as 'source-id:prompt text' (repeatable)")
    p.add_argument("--synthesis-prompt", help="Final synthesis/aggregation prompt")
    p.add_argument("--description", "-d", help="Report description")
    p.add_argument("--filename-template", help="Filename template (default: {name}_final.md)")

    # report-list
    p = subparsers.add_parser("report-list", help="List all report definitions")
    p.add_argument("--json", action="store_true", help="Output as JSON")

    # report-show
    p = subparsers.add_parser("report-show", help="Show details of a report")
    p.add_argument("report_id", help="Report ID (slug)")
    p.add_argument("--json", action="store_true", help="Output as JSON")

    # report-update
    p = subparsers.add_parser("report-update", help="Update a report definition")
    p.add_argument("report_id", help="Report ID (slug)")
    p.add_argument("--name", help="New name")
    p.add_argument("--description", "-d", help="New description")
    p.add_argument("--sources", "-s", help="New comma-separated source IDs")
    p.add_argument("--source-prompt", action="append",
                   help="Update per-source prompt as 'source-id:prompt text' (repeatable)")
    p.add_argument("--synthesis-prompt", help="New synthesis prompt")
    p.add_argument("--filename-template", help="New filename template")

    # report-delete
    p = subparsers.add_parser("report-delete", help="Delete a report definition")
    p.add_argument("report_id", help="Report ID (slug)")

    # report-history
    p = subparsers.add_parser("report-history", help="List past generation runs")
    p.add_argument("report_id", help="Report ID (slug)")
    p.add_argument("--limit", "-n", type=int, default=10, help="Max runs to show (default: 10)")
    p.add_argument("--json", action="store_true", help="Output as JSON")

    # ── Execution subcommands ──────────────────────────────────────────────

    # fetch-sources
    p = subparsers.add_parser("fetch-sources", help="Fetch all sources for a report, save raw files")
    p.add_argument("report_id", help="Report ID (slug)")
    p.add_argument("--force-refresh", action="store_true", help="Ignore cache, re-fetch all sources")

    # save-source-analysis
    p = subparsers.add_parser("save-source-analysis",
                              help="Save per-source LLM analysis (Layer 2)")
    p.add_argument("report_id", help="Report ID (slug)")
    p.add_argument("--source-id", required=True, help="Source ID being analyzed")
    p.add_argument("--run-dir", required=True, help="Path to the generation run directory")
    p.add_argument("--content", required=True, help="Path to file containing the analysis content")

    # save-final-report
    p = subparsers.add_parser("save-final-report",
                              help="Save the final synthesized report (Layer 3)")
    p.add_argument("report_id", help="Report ID (slug)")
    p.add_argument("--run-dir", required=True, help="Path to the generation run directory")
    p.add_argument("--content", required=True, help="Path to file containing the final report content")

    # show-run
    p = subparsers.add_parser("show-run", help="Show all files in a generation run")
    p.add_argument("report_id", help="Report ID (slug)")
    p.add_argument("--run-dir", required=True, help="Path to the generation run directory")

    # ── Spec subcommands ────────────────────────────────────────────────────

    # spec-create
    p = subparsers.add_parser("spec-create",
                              help="Create a report spec file (JSON)")
    p.add_argument("name", nargs="?", help="Report name (for skeleton spec)")
    p.add_argument("--from-json", help="Full spec as a JSON string")
    p.add_argument("--description", "-d", help="Report description")
    p.add_argument("--show", action="store_true", help="Show preview after creating")

    # spec-show
    p = subparsers.add_parser("spec-show", help="Show a report spec")
    p.add_argument("spec_name", help="Spec slug or file path")
    p.add_argument("--json", action="store_true", help="Output raw JSON")

    # spec-validate
    p = subparsers.add_parser("spec-validate", help="Validate a report spec")
    p.add_argument("spec_name", help="Spec slug or file path")

    # spec-apply
    p = subparsers.add_parser("spec-apply", help="Apply a spec to create everything")
    p.add_argument("spec_name", help="Spec slug or file path")
    p.add_argument("--dry-run", action="store_true",
                   help="Preview what would be created without making changes")

    # spec-list
    p = subparsers.add_parser("spec-list", help="List all saved report specs")
    p.add_argument("--json", action="store_true", help="Output as JSON")

    # ── Parse and dispatch ─────────────────────────────────────────────────

    args = parser.parse_args()

    if not args.subcommand:
        parser.print_help()
        sys.exit(1)

    # Instantiate stores
    source_store = SourceStore()
    report_store = ReportStore()

    try:
        if args.subcommand == "source-add":
            cmd_source_add(args, source_store)
        elif args.subcommand == "source-list":
            cmd_source_list(args, source_store)
        elif args.subcommand == "source-show":
            cmd_source_show(args, source_store)
        elif args.subcommand == "source-update":
            cmd_source_update(args, source_store)
        elif args.subcommand == "source-remove":
            cmd_source_remove(args, source_store)
        elif args.subcommand == "source-test":
            cmd_source_test(args, source_store)
        elif args.subcommand == "source-setup":
            cmd_source_setup(args, source_store)
        elif args.subcommand == "source-import":
            cmd_source_import(args, source_store)
        elif args.subcommand == "report-create":
            cmd_report_create(args, source_store, report_store)
        elif args.subcommand == "report-list":
            cmd_report_list(args, report_store)
        elif args.subcommand == "report-show":
            cmd_report_show(args, report_store)
        elif args.subcommand == "report-update":
            cmd_report_update(args, source_store, report_store)
        elif args.subcommand == "report-delete":
            cmd_report_delete(args, report_store)
        elif args.subcommand == "report-history":
            cmd_report_history(args, report_store)
        elif args.subcommand == "fetch-sources":
            cmd_fetch_sources(args, source_store, report_store)
        elif args.subcommand == "save-source-analysis":
            cmd_save_source_analysis(args, report_store)
        elif args.subcommand == "save-final-report":
            cmd_save_final_report(args, report_store)
        elif args.subcommand == "show-run":
            cmd_show_run(args, report_store)
        elif args.subcommand == "spec-create":
            cmd_spec_create(args)
        elif args.subcommand == "spec-show":
            cmd_spec_show(args)
        elif args.subcommand == "spec-validate":
            cmd_spec_validate(args, source_store)
        elif args.subcommand == "spec-apply":
            cmd_spec_apply(args, source_store, report_store)
        elif args.subcommand == "spec-list":
            cmd_spec_list(args)
        else:
            parser.print_help()
            sys.exit(1)
    except Exception as e:
        print(f"ERROR: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
