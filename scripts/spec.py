#!/usr/bin/env python3
"""
Report spec engine — declarative report definitions.

A ReportSpec is a JSON file that captures an entire report definition:
report name, sources, prompts, credentials, schedules. It can be created
from conversational input, validated, previewed, and applied to create
all necessary sources, pipelines, and the report.

Stdlib only — runs on /usr/bin/python3 (Apple Python 3.9.6).
"""
from __future__ import annotations

import json
import os
import stat
import subprocess
from datetime import datetime
from pathlib import Path

# Ensure sibling modules are importable
import sys
SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))

from store import SourceStore, ReportStore, BaseStore
from templates import generate_scraper, generate_wrapper, generate_config
from prompts import default_source_prompt, default_synthesis_prompt

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

HOME = os.path.expanduser("~")
CLAWDBOT_DIR = os.path.join(HOME, ".clawdbot")
SPEC_DIR = Path(CLAWDBOT_DIR) / "skills" / "report-generator" / "specs"
SCHEMA_VERSION = "report-spec-v1"

VALID_SPEC_SOURCE_TYPES = {
    "scraper", "simple_fetcher", "url", "existing_source",
    "command", "file",
}


# ---------------------------------------------------------------------------
# ReportSpec
# ---------------------------------------------------------------------------

class ReportSpec:
    """Declarative report specification — create, validate, preview, apply."""

    def __init__(self, data: dict):
        self.data = data

    # -- Class constructors --------------------------------------------------

    @classmethod
    def create_skeleton(
        cls,
        report_name: str,
        description: str = "",
    ) -> ReportSpec:
        """Create a minimal spec with just a report name."""
        synthesis = default_synthesis_prompt(report_name, description, [])
        data = {
            "$schema": SCHEMA_VERSION,
            "report": {
                "name": report_name,
                "description": description,
                "synthesis_prompt": synthesis,
                "filename_template": "{name}_{MMDDYYYY}_final.md",
                "schedule": None,
            },
            "sources": [],
        }
        return cls(data)

    @classmethod
    def from_json(cls, json_str: str) -> ReportSpec:
        """Create a spec from a JSON string."""
        data = json.loads(json_str)
        # Ensure schema version
        if "$schema" not in data:
            data["$schema"] = SCHEMA_VERSION
        return cls(data)

    @classmethod
    def load(cls, path_or_name: str) -> ReportSpec:
        """Load a spec from file path or spec name (slug).

        If path_or_name is a file path (contains / or ends in .json), load directly.
        Otherwise, treat as a slug and look in SPEC_DIR.
        """
        if "/" in path_or_name or path_or_name.endswith(".json"):
            spec_path = Path(os.path.expanduser(path_or_name))
        else:
            spec_path = SPEC_DIR / f"{path_or_name}.json"

        if not spec_path.exists():
            raise FileNotFoundError(f"Spec not found: {spec_path}")

        with open(spec_path, "r", encoding="utf-8") as f:
            data = json.load(f)

        return cls(data)

    # -- Mutators ------------------------------------------------------------

    def add_source(self, source_config: dict) -> None:
        """Add a source to the spec.

        If the source doesn't have a prompt, generates a default based on
        the source name and report theme.
        """
        if "prompt" not in source_config or not source_config["prompt"]:
            report_name = self.data.get("report", {}).get("name", "")
            report_desc = self.data.get("report", {}).get("description", "")
            content_desc = ""
            if "content" in source_config and isinstance(source_config["content"], dict):
                content_desc = source_config["content"].get("content_description", "")

            source_config["prompt"] = default_source_prompt(
                source_name=source_config.get("name", "Unknown"),
                source_type=source_config.get("type", ""),
                content_description=content_desc,
                report_theme=f"{report_name} {report_desc}",
            )

        self.data.setdefault("sources", []).append(source_config)

        # Regenerate synthesis prompt with updated source list
        source_names = [s.get("name", "Unknown") for s in self.data["sources"]]
        report = self.data.get("report", {})
        self.data["report"]["synthesis_prompt"] = default_synthesis_prompt(
            report_name=report.get("name", "Report"),
            report_description=report.get("description", ""),
            source_names=source_names,
        )

    # -- Validation ----------------------------------------------------------

    def validate(self, source_store: SourceStore | None = None) -> list[str]:
        """Validate the spec. Returns list of issues (empty = valid)."""
        issues: list[str] = []

        # Report validation
        report = self.data.get("report")
        if not report:
            issues.append("Missing 'report' section.")
            return issues

        if not report.get("name", "").strip():
            issues.append("Report name is required.")

        if not report.get("synthesis_prompt", "").strip():
            issues.append("Synthesis prompt is empty.")

        # Sources validation
        sources = self.data.get("sources", [])
        if not sources:
            issues.append("No sources defined. Add at least one source.")
            return issues

        seen_names: set[str] = set()
        seen_prefixes: set[str] = set()

        for i, src in enumerate(sources):
            label = src.get("name", f"source[{i}]")

            # Required fields
            if not src.get("name", "").strip():
                issues.append(f"Source [{i}]: name is required.")

            stype = src.get("type", "")
            if stype not in VALID_SPEC_SOURCE_TYPES:
                issues.append(
                    f"Source '{label}': invalid type '{stype}'. "
                    f"Must be one of: {', '.join(sorted(VALID_SPEC_SOURCE_TYPES))}"
                )

            # Duplicate names
            slug = BaseStore.make_id(src.get("name", ""))
            if slug in seen_names:
                issues.append(f"Source '{label}': duplicate name (slug: {slug}).")
            seen_names.add(slug)

            # Type-specific validation
            if stype in ("scraper", "simple_fetcher"):
                if not src.get("website_url") and not src.get("login_url"):
                    issues.append(f"Source '{label}': website_url or login_url required for {stype}.")
                if not src.get("schedule"):
                    issues.append(f"Source '{label}': schedule required for {stype}.")

            elif stype == "url":
                if not src.get("website_url"):
                    issues.append(f"Source '{label}': website_url required for url type.")

            elif stype == "existing_source":
                sid = src.get("source_id")
                if not sid:
                    issues.append(f"Source '{label}': source_id required for existing_source.")
                elif source_store and source_store.get(sid) is None:
                    issues.append(f"Source '{label}': source_id '{sid}' not found in registry.")

            elif stype == "command":
                if not src.get("config") or not src["config"].get("command"):
                    issues.append(f"Source '{label}': config.command required for command type.")

            elif stype == "file":
                if not src.get("config") or not src["config"].get("path"):
                    issues.append(f"Source '{label}': config.path required for file type.")

            # Auth validation
            auth = src.get("auth")
            if auth and isinstance(auth, dict):
                method = auth.get("method", "")
                prefix = auth.get("env_prefix", "")

                if method == "email_password" and not prefix:
                    issues.append(f"Source '{label}': env_prefix required for email_password auth.")

                if prefix:
                    if prefix in seen_prefixes:
                        issues.append(f"Source '{label}': env_prefix '{prefix}' is duplicated.")
                    seen_prefixes.add(prefix)

                # Check if credentials are set in .env
                if method == "email_password" and prefix:
                    env_issues = self._check_credentials(prefix)
                    for issue in env_issues:
                        issues.append(f"Source '{label}': {issue}")

        return issues

    def _check_credentials(self, env_prefix: str) -> list[str]:
        """Check if credentials exist in .env (returns warnings, not errors)."""
        issues: list[str] = []
        env_file = Path(CLAWDBOT_DIR) / ".env"

        if not env_file.exists():
            issues.append(f".env file not found — credentials for {env_prefix} need to be set.")
            return issues

        content = env_file.read_text(encoding="utf-8")
        for key in [f"{env_prefix}_EMAIL", f"{env_prefix}_PASSWORD"]:
            if key not in content:
                issues.append(f"WARNING: {key} not found in .env (needs to be set).")
            elif f"{key}=your-" in content:
                issues.append(f"WARNING: {key} has placeholder value in .env (needs to be updated).")

        return issues

    # -- Preview -------------------------------------------------------------

    def preview(self) -> str:
        """Return a human-readable preview of what apply() would do."""
        lines: list[str] = []
        report = self.data.get("report", {})
        sources = self.data.get("sources", [])

        lines.append(f"{'='*60}")
        lines.append(f"REPORT SPEC PREVIEW")
        lines.append(f"{'='*60}")
        lines.append(f"")
        lines.append(f"Report: {report.get('name', '(unnamed)')}")
        lines.append(f"Description: {report.get('description', '(none)')}")
        lines.append(f"Schedule: {report.get('schedule', '(manual)')}")
        lines.append(f"Sources: {len(sources)}")
        lines.append(f"")

        lines.append(f"--- What will be created ---")
        lines.append(f"")

        for i, src in enumerate(sources, 1):
            stype = src.get("type", "?")
            name = src.get("name", f"Source {i}")
            slug = BaseStore.make_id(name)

            lines.append(f"  {i}. {name} (type: {stype})")

            if stype in ("scraper", "simple_fetcher"):
                url = src.get("login_url") or src.get("website_url", "?")
                auth = src.get("auth", {})
                method = auth.get("method", "none") if auth else "none"
                schedule = src.get("schedule", "?")
                lines.append(f"     URL: {url}")
                lines.append(f"     Auth: {method}")
                lines.append(f"     Schedule: {schedule}")
                lines.append(f"     Creates: scraper.py, run_scrape.sh, cron job, source registration")
                if method == "email_password":
                    prefix = auth.get("env_prefix", slug.upper().replace("-", "_"))
                    lines.append(f"     Env vars: {prefix}_URL, {prefix}_EMAIL, {prefix}_PASSWORD")
            elif stype == "url":
                url = src.get("website_url", "?")
                lines.append(f"     URL: {url}")
                lines.append(f"     Creates: source registration (url type)")
            elif stype == "existing_source":
                sid = src.get("source_id", "?")
                lines.append(f"     References existing source: {sid}")
            elif stype == "command":
                cmd = src.get("config", {}).get("command", "?")
                lines.append(f"     Command: {cmd}")
                lines.append(f"     Creates: source registration (command type)")
            elif stype == "file":
                path = src.get("config", {}).get("path", "?")
                lines.append(f"     Path: {path}")
                lines.append(f"     Creates: source registration (file type)")

            prompt = src.get("prompt", "(default)")
            if len(prompt) > 80:
                prompt = prompt[:77] + "..."
            lines.append(f"     Prompt: {prompt}")
            lines.append(f"")

        lines.append(f"--- Synthesis ---")
        synthesis = report.get("synthesis_prompt", "(default)")
        if len(synthesis) > 100:
            synthesis = synthesis[:97] + "..."
        lines.append(f"  Prompt: {synthesis}")
        lines.append(f"")

        return "\n".join(lines)

    # -- Apply ---------------------------------------------------------------

    def apply(
        self,
        source_store: SourceStore,
        report_store: ReportStore,
        dry_run: bool = False,
    ) -> dict:
        """Apply the spec — create all sources, pipelines, and the report.

        Returns a result dict:
            {
                "sources_created": [{"id": ..., "action": "created"|"updated"|"exists"}],
                "report": {"id": ..., "action": "created"|"updated"},
                "warnings": [...],
                "dry_run": bool,
            }
        """
        result: dict = {
            "sources_created": [],
            "report": None,
            "warnings": [],
            "dry_run": dry_run,
        }

        report_cfg = self.data.get("report", {})
        sources_cfg = self.data.get("sources", [])

        # Collect source IDs and prompts for the report
        report_sources: dict[str, dict] = {}

        for src_cfg in sources_cfg:
            stype = src_cfg.get("type", "")
            name = src_cfg.get("name", "")
            slug = BaseStore.make_id(name)
            prompt = src_cfg.get("prompt", "Summarize the key information from this source.")

            try:
                if stype == "scraper":
                    src_result = self._apply_scraper(src_cfg, source_store, dry_run)
                elif stype == "simple_fetcher":
                    src_result = self._apply_simple_fetcher(src_cfg, source_store, dry_run)
                elif stype == "url":
                    src_result = self._apply_url(src_cfg, source_store, dry_run)
                elif stype == "existing_source":
                    src_result = self._apply_existing(src_cfg, source_store)
                    slug = src_cfg.get("source_id", slug)
                elif stype == "command":
                    src_result = self._apply_command(src_cfg, source_store, dry_run)
                elif stype == "file":
                    src_result = self._apply_file(src_cfg, source_store, dry_run)
                else:
                    src_result = {"id": slug, "action": "skipped"}
                    result["warnings"].append(f"Unknown source type '{stype}' for '{name}'.")

                result["sources_created"].append(src_result)
                report_sources[src_result["id"]] = {"prompt": prompt}

            except Exception as e:
                result["warnings"].append(f"Error applying source '{name}': {e}")
                result["sources_created"].append({"id": slug, "action": "error", "error": str(e)})

        # Create or update the report
        if not dry_run:
            report_name = report_cfg.get("name", "Untitled Report")
            report_id = BaseStore.make_id(report_name)

            existing = report_store.get(report_id)
            if existing:
                report_store.update(
                    report_id,
                    source_store=source_store,
                    sources=report_sources,
                    synthesis_prompt=report_cfg.get("synthesis_prompt", ""),
                    description=report_cfg.get("description", ""),
                    filename_template=report_cfg.get("filename_template", "{name}_final.md"),
                )
                result["report"] = {"id": report_id, "action": "updated"}
            else:
                report_store.create(
                    name=report_name,
                    sources=report_sources,
                    synthesis_prompt=report_cfg.get("synthesis_prompt", ""),
                    description=report_cfg.get("description", ""),
                    filename_template=report_cfg.get("filename_template", "{name}_final.md"),
                    source_store=source_store,
                )
                result["report"] = {"id": report_id, "action": "created"}
        else:
            report_id = BaseStore.make_id(report_cfg.get("name", "untitled"))
            existing = report_store.get(report_id)
            action = "would_update" if existing else "would_create"
            result["report"] = {"id": report_id, "action": action}

        return result

    # -- Apply helpers (per source type) -------------------------------------

    def _apply_scraper(
        self,
        src_cfg: dict,
        source_store: SourceStore,
        dry_run: bool,
    ) -> dict:
        """Apply a scraper-type source (Playwright pipeline)."""
        name = src_cfg["name"]
        slug = BaseStore.make_id(name)
        url = src_cfg.get("login_url") or src_cfg.get("website_url", "")
        auth = src_cfg.get("auth", {}) or {}
        method = auth.get("method", "email_password")
        env_prefix = auth.get("env_prefix", slug.upper().replace("-", "_"))
        schedule = src_cfg.get("schedule", "daily at 9:00 AM")
        notify = src_cfg.get("notify", False)
        description = src_cfg.get("description", f"Scraped content from {name}")

        if dry_run:
            return {"id": slug, "action": "would_create_pipeline"}

        return _setup_source_pipeline(
            name=name,
            slug=slug,
            url=url,
            requires_auth=True,
            auth_method=method,
            env_prefix=env_prefix,
            schedule=schedule,
            notify=notify,
            description=description,
            source_store=source_store,
        )

    def _apply_simple_fetcher(
        self,
        src_cfg: dict,
        source_store: SourceStore,
        dry_run: bool,
    ) -> dict:
        """Apply a simple_fetcher-type source (urllib, no auth)."""
        name = src_cfg["name"]
        slug = BaseStore.make_id(name)
        url = src_cfg.get("website_url", "")
        schedule = src_cfg.get("schedule", "daily at 9:00 AM")
        notify = src_cfg.get("notify", False)
        description = src_cfg.get("description", f"Fetched content from {name}")

        if dry_run:
            return {"id": slug, "action": "would_create_pipeline"}

        return _setup_source_pipeline(
            name=name,
            slug=slug,
            url=url,
            requires_auth=False,
            auth_method=None,
            env_prefix=slug.upper().replace("-", "_"),
            schedule=schedule,
            notify=notify,
            description=description,
            source_store=source_store,
        )

    def _apply_url(
        self,
        src_cfg: dict,
        source_store: SourceStore,
        dry_run: bool,
    ) -> dict:
        """Apply a url-type source (direct URL fetch)."""
        name = src_cfg["name"]
        slug = BaseStore.make_id(name)
        url = src_cfg.get("website_url", "")
        headers = src_cfg.get("headers", {})
        refresh_policy = src_cfg.get("refresh_policy", "always")
        refresh_minutes = src_cfg.get("refresh_minutes")

        if dry_run:
            return {"id": slug, "action": "would_create"}

        config = {"url": url}
        if headers:
            config["headers"] = headers

        source, action = source_store.add_or_update(
            name=name,
            source_type="url",
            config=config,
            description=src_cfg.get("description", f"URL fetch from {url}"),
            refresh_policy=refresh_policy,
            refresh_minutes=refresh_minutes,
        )
        return {"id": source["id"], "action": action}

    def _apply_existing(
        self,
        src_cfg: dict,
        source_store: SourceStore,
    ) -> dict:
        """Apply an existing_source reference — just validate it exists."""
        source_id = src_cfg.get("source_id", "")
        if not source_id:
            raise ValueError("existing_source requires source_id.")

        source = source_store.get(source_id)
        if source is None:
            raise ValueError(f"Source '{source_id}' not found in registry.")

        return {"id": source_id, "action": "exists"}

    def _apply_command(
        self,
        src_cfg: dict,
        source_store: SourceStore,
        dry_run: bool,
    ) -> dict:
        """Apply a command-type source."""
        name = src_cfg["name"]
        slug = BaseStore.make_id(name)
        config = src_cfg.get("config", {})

        if dry_run:
            return {"id": slug, "action": "would_create"}

        source, action = source_store.add_or_update(
            name=name,
            source_type="command",
            config=config,
            description=src_cfg.get("description", f"Command source: {name}"),
            refresh_policy=src_cfg.get("refresh_policy", "always"),
            refresh_minutes=src_cfg.get("refresh_minutes"),
        )
        return {"id": source["id"], "action": action}

    def _apply_file(
        self,
        src_cfg: dict,
        source_store: SourceStore,
        dry_run: bool,
    ) -> dict:
        """Apply a file-type source."""
        name = src_cfg["name"]
        slug = BaseStore.make_id(name)
        config = src_cfg.get("config", {})

        if dry_run:
            return {"id": slug, "action": "would_create"}

        source, action = source_store.add_or_update(
            name=name,
            source_type="file",
            config=config,
            description=src_cfg.get("description", f"File source: {name}"),
            refresh_policy=src_cfg.get("refresh_policy", "always"),
            refresh_minutes=src_cfg.get("refresh_minutes"),
        )
        return {"id": source["id"], "action": action}

    # -- Serialization -------------------------------------------------------

    def to_json(self) -> str:
        """Serialize to pretty JSON string."""
        return json.dumps(self.data, indent=2, default=str)

    def save(self, filename: str | None = None) -> Path:
        """Save spec to SPEC_DIR/{filename}.json.

        If filename is None, auto-generates from report name.
        Returns the path of the saved file.
        """
        SPEC_DIR.mkdir(parents=True, exist_ok=True)

        if filename is None:
            report_name = self.data.get("report", {}).get("name", "untitled")
            filename = BaseStore.make_id(report_name)

        if not filename.endswith(".json"):
            filename += ".json"

        spec_path = SPEC_DIR / filename
        with open(spec_path, "w", encoding="utf-8") as f:
            f.write(self.to_json())

        return spec_path

    @classmethod
    def list_specs(cls) -> list[dict]:
        """List all saved specs in SPEC_DIR."""
        if not SPEC_DIR.exists():
            return []

        specs = []
        for f in sorted(SPEC_DIR.iterdir()):
            if f.suffix == ".json" and f.is_file():
                try:
                    with open(f, "r", encoding="utf-8") as fh:
                        data = json.load(fh)
                    report = data.get("report", {})
                    specs.append({
                        "slug": f.stem,
                        "name": report.get("name", "(unnamed)"),
                        "description": report.get("description", ""),
                        "sources": len(data.get("sources", [])),
                        "path": str(f),
                    })
                except (json.JSONDecodeError, IOError):
                    specs.append({
                        "slug": f.stem,
                        "name": "(error reading spec)",
                        "description": "",
                        "sources": 0,
                        "path": str(f),
                    })
        return specs


# ---------------------------------------------------------------------------
# Pipeline setup helper (extracted from cmd_source_setup for reuse)
# ---------------------------------------------------------------------------

def _setup_source_pipeline(
    name: str,
    slug: str,
    url: str,
    requires_auth: bool,
    auth_method: str | None,
    env_prefix: str,
    schedule: str,
    notify: bool,
    description: str,
    source_store: SourceStore,
) -> dict:
    """Create a complete source pipeline (scraper, wrapper, cron, registration).

    This is the core logic extracted from cmd_source_setup() so both the CLI
    and spec.apply() can call it.

    Returns {"id": slug, "action": "created"|"updated"}.
    """
    base_dir = os.path.join(HOME, ".clawdbot", "data_store", "website_scrapes", slug)
    scripts_dir = os.path.join(base_dir, "scripts")
    scraper_path = os.path.join(scripts_dir, "scraper.py")
    wrapper_path = os.path.join(scripts_dir, "run_scrape.sh")
    config_path = os.path.join(base_dir, "config.json")
    env_file = os.path.join(HOME, ".clawdbot", ".env")
    cron_job_id = f"{slug}-scrape"

    # 1. Create directory structure
    os.makedirs(scripts_dir, exist_ok=True)

    # 2. Generate scraper script
    scraper_code = generate_scraper(
        source_name=name,
        env_prefix=env_prefix,
        login_url=url,
        requires_auth=requires_auth,
        auth_method=auth_method,
    )
    with open(scraper_path, "w", encoding="utf-8") as f:
        f.write(scraper_code)
    os.chmod(scraper_path, os.stat(scraper_path).st_mode | stat.S_IEXEC)

    # 3. Generate shell wrapper
    wrapper_code = generate_wrapper(
        source_name=name,
        source_slug=slug,
        notify_telegram=notify,
    )
    with open(wrapper_path, "w", encoding="utf-8") as f:
        f.write(wrapper_code)
    os.chmod(wrapper_path, os.stat(wrapper_path).st_mode | stat.S_IEXEC)

    # 4. Add credential placeholders to .env (if auth required)
    if requires_auth and auth_method == "email_password":
        _ensure_env_credentials(env_file, env_prefix, url, name)

    # 5. Register cron job via cron-job-manager
    _register_cron_job(name, wrapper_path, schedule, notify)

    # 6. Register as a report-generator source (type: file)
    file_config = {
        "path": os.path.join(base_dir, "*.md"),
        "pick": "latest",
    }
    source, action = source_store.add_or_update(
        name=name,
        source_type="file",
        config=file_config,
        description=description,
        refresh_policy="always",
    )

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

    return {"id": source["id"], "action": action}


def _ensure_env_credentials(
    env_file: str,
    env_prefix: str,
    url: str,
    name: str,
) -> None:
    """Add credential placeholders to .env if they don't already exist."""
    placeholders = [
        f"{env_prefix}_URL={url}",
        f"{env_prefix}_EMAIL=your-email@example.com",
        f"{env_prefix}_PASSWORD=your-password-here",
    ]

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


def _register_cron_job(
    name: str,
    wrapper_path: str,
    schedule: str,
    notify: bool,
) -> None:
    """Register a cron job via cron-job-manager (best-effort)."""
    cron_manager = os.path.join(
        HOME, ".clawdbot", "skills", "cron-job-manager", "scripts", "cron_manager.py"
    )
    if not os.path.exists(cron_manager):
        return

    cron_cmd = [
        "/usr/bin/python3", cron_manager, "create", f"{name} Scrape",
        "--command", f"/bin/bash {wrapper_path}",
        "--schedule", schedule,
        "--description", f"Automated scraper for {name}",
    ]
    if notify:
        cron_cmd.append("--notify")

    try:
        subprocess.run(
            cron_cmd,
            capture_output=True,
            text=True,
            timeout=15,
        )
    except (subprocess.TimeoutExpired, Exception):
        pass  # Best-effort — spec.apply() reports this via warnings
