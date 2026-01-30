#!/usr/bin/env python3
"""
Persistence layer for the report-generator skill.

Provides BaseStore (atomic JSON), SourceStore, and ReportStore classes
following the PortfolioStore pattern from stock-analysis/portfolio.py.

Stdlib only — runs on /usr/bin/python3 (Apple Python 3.9.6).
"""
from __future__ import annotations

import glob
import json
import os
import re
import sys
from datetime import datetime
from pathlib import Path


# ---------------------------------------------------------------------------
# Base store with atomic JSON read/write
# ---------------------------------------------------------------------------

class BaseStore:
    """Lazy-loading JSON store with atomic writes (temp file + rename)."""

    def __init__(self, path: Path, default_data: dict | None = None):
        self.path = path
        self._data: dict | None = None
        self._default = default_data or {}

    def _load(self) -> dict:
        if self._data is not None:
            return self._data

        if not self.path.exists():
            self._data = json.loads(json.dumps(self._default))  # deep copy
            return self._data

        try:
            with open(self.path, "r", encoding="utf-8") as f:
                self._data = json.load(f)
                return self._data
        except (json.JSONDecodeError, IOError):
            self._data = json.loads(json.dumps(self._default))
            return self._data

    def _save(self) -> None:
        if self._data is None:
            return

        self.path.parent.mkdir(parents=True, exist_ok=True)

        tmp_path = self.path.with_suffix(".tmp")
        try:
            with open(tmp_path, "w", encoding="utf-8") as f:
                json.dump(self._data, f, indent=2)
            tmp_path.replace(self.path)
        except Exception:
            if tmp_path.exists():
                tmp_path.unlink()
            raise

    @staticmethod
    def make_id(name: str) -> str:
        """Convert a human name to a slug ID."""
        slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
        return slug


# ---------------------------------------------------------------------------
# Source store
# ---------------------------------------------------------------------------

VALID_SOURCE_TYPES = {"file", "command", "url", "skill"}
VALID_REFRESH_POLICIES = {"always", "if_older_than", "manual"}


class SourceStore(BaseStore):
    """Manages the source definitions registry (sources.json)."""

    def __init__(self, path: Path | None = None):
        if path is None:
            skill_dir = Path(__file__).resolve().parent.parent
            path = skill_dir / "sources.json"
        super().__init__(path, default_data={"version": 1, "sources": {}})

    # -- helpers -------------------------------------------------------------

    def _sources(self) -> dict:
        return self._load()["sources"]

    # -- CRUD ----------------------------------------------------------------

    def add(
        self,
        name: str,
        source_type: str,
        config: dict,
        description: str = "",
        refresh_policy: str = "always",
        refresh_minutes: int | None = None,
    ) -> dict:
        if source_type not in VALID_SOURCE_TYPES:
            raise ValueError(
                f"Invalid type '{source_type}'. Must be one of: {', '.join(sorted(VALID_SOURCE_TYPES))}"
            )
        if refresh_policy not in VALID_REFRESH_POLICIES:
            raise ValueError(
                f"Invalid refresh_policy '{refresh_policy}'. Must be one of: {', '.join(sorted(VALID_REFRESH_POLICIES))}"
            )
        if not isinstance(config, dict):
            raise ValueError("Config must be a JSON object (dict).")

        sid = self.make_id(name)
        if sid in self._sources():
            raise ValueError(f"Source '{sid}' already exists.")

        now = datetime.now().isoformat()
        source = {
            "id": sid,
            "name": name,
            "description": description,
            "type": source_type,
            "config": config,
            "refresh_policy": refresh_policy,
            "refresh_minutes": refresh_minutes,
            "cache_path": None,
            "created_at": now,
            "updated_at": now,
        }

        # Auto-set cache path for cacheable sources
        if refresh_policy in ("if_older_than", "manual"):
            cache_dir = Path(__file__).resolve().parent.parent / ".cache"
            source["cache_path"] = str(cache_dir / f"{sid}.txt")

        self._sources()[sid] = source
        self._save()
        return source

    def get(self, source_id: str) -> dict | None:
        return self._sources().get(source_id)

    def list_sources(self, type_filter: str | None = None) -> list[dict]:
        sources = list(self._sources().values())
        if type_filter:
            sources = [s for s in sources if s["type"] == type_filter]
        return sources

    def update(self, source_id: str, **kwargs) -> dict:
        source = self.get(source_id)
        if source is None:
            raise ValueError(f"Source '{source_id}' not found.")

        allowed = {"name", "description", "config", "refresh_policy", "refresh_minutes"}
        for key, value in kwargs.items():
            if key not in allowed:
                raise ValueError(f"Cannot update field '{key}'.")
            if key == "config" and not isinstance(value, dict):
                raise ValueError("Config must be a JSON object (dict).")
            if key == "refresh_policy" and value not in VALID_REFRESH_POLICIES:
                raise ValueError(
                    f"Invalid refresh_policy '{value}'. Must be one of: {', '.join(sorted(VALID_REFRESH_POLICIES))}"
                )
            source[key] = value

        # Update cache path if refresh policy changed
        if source["refresh_policy"] in ("if_older_than", "manual") and not source.get("cache_path"):
            cache_dir = Path(__file__).resolve().parent.parent / ".cache"
            source["cache_path"] = str(cache_dir / f"{source_id}.txt")
        elif source["refresh_policy"] == "always":
            source["cache_path"] = None

        source["updated_at"] = datetime.now().isoformat()
        self._save()
        return source

    def remove(self, source_id: str, force: bool = False) -> bool:
        if source_id not in self._sources():
            raise ValueError(f"Source '{source_id}' not found.")

        if not force:
            refs = self.referenced_by(source_id)
            if refs:
                raise ValueError(
                    f"Source '{source_id}' is referenced by reports: {', '.join(refs)}. "
                    f"Use --force to remove anyway."
                )

        del self._sources()[source_id]
        self._save()
        return True

    def referenced_by(self, source_id: str) -> list[str]:
        """Return list of report IDs that reference this source."""
        # We need to peek at reports.json
        reports_path = self.path.parent / "reports.json"
        if not reports_path.exists():
            return []
        try:
            with open(reports_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            refs = []
            for rid, report in data.get("reports", {}).items():
                if source_id in report.get("sources", {}):
                    refs.append(rid)
            return refs
        except (json.JSONDecodeError, IOError):
            return []

    def add_or_update(
        self,
        name: str,
        source_type: str,
        config: dict,
        description: str = "",
        refresh_policy: str = "always",
        refresh_minutes: int | None = None,
    ) -> tuple[dict, str]:
        """Create or update a source. Returns (source_dict, 'created'|'updated')."""
        sid = self.make_id(name)
        if sid in self._sources():
            source = self.update(
                sid,
                config=config,
                description=description,
                refresh_policy=refresh_policy,
                refresh_minutes=refresh_minutes,
            )
            return source, "updated"
        else:
            source = self.add(
                name=name,
                source_type=source_type,
                config=config,
                description=description,
                refresh_policy=refresh_policy,
                refresh_minutes=refresh_minutes,
            )
            return source, "created"


# ---------------------------------------------------------------------------
# Report store
# ---------------------------------------------------------------------------

DEFAULT_SOURCE_PROMPT = "Summarize the key information from this source."
DEFAULT_SYNTHESIS_PROMPT = "Synthesize the source analyses below into a cohesive report."
DEFAULT_FILENAME_TEMPLATE = "{name}_final.md"


class ReportStore(BaseStore):
    """Manages report definitions (reports.json)."""

    def __init__(self, path: Path | None = None):
        if path is None:
            skill_dir = Path(__file__).resolve().parent.parent
            path = skill_dir / "reports.json"
        super().__init__(path, default_data={"version": 1, "reports": {}})

    # -- helpers -------------------------------------------------------------

    def _reports(self) -> dict:
        return self._load()["reports"]

    @staticmethod
    def _expand(p: str) -> str:
        return os.path.expanduser(p)

    # -- CRUD ----------------------------------------------------------------

    def create(
        self,
        name: str,
        sources: dict[str, dict],
        synthesis_prompt: str = DEFAULT_SYNTHESIS_PROMPT,
        description: str = "",
        filename_template: str = DEFAULT_FILENAME_TEMPLATE,
        source_store: SourceStore | None = None,
    ) -> dict:
        rid = self.make_id(name)
        if rid in self._reports():
            raise ValueError(f"Report '{rid}' already exists.")

        # Validate source IDs exist
        if source_store:
            for sid in sources:
                if source_store.get(sid) is None:
                    raise ValueError(f"Source '{sid}' not found in source registry.")

        # Ensure every source entry has a prompt
        for sid, entry in sources.items():
            if not isinstance(entry, dict):
                sources[sid] = {"prompt": DEFAULT_SOURCE_PROMPT}
            elif "prompt" not in entry or not entry["prompt"]:
                entry["prompt"] = DEFAULT_SOURCE_PROMPT

        now = datetime.now().isoformat()
        output_dir = f"~/.clawdbot/data_store/reports/{rid}"

        report = {
            "id": rid,
            "name": name,
            "description": description,
            "sources": sources,
            "synthesis_prompt": synthesis_prompt,
            "output_dir": output_dir,
            "filename_template": filename_template,
            "schedule": None,
            "delivery_channels": [],
            "created_at": now,
            "updated_at": now,
            "stats": {
                "last_generated": None,
                "generation_count": 0,
                "last_run_dir": None,
            },
        }

        self._reports()[rid] = report
        self._save()
        return report

    def get(self, report_id: str) -> dict | None:
        return self._reports().get(report_id)

    def list_reports(self) -> list[dict]:
        return list(self._reports().values())

    def update(self, report_id: str, source_store: SourceStore | None = None, **kwargs) -> dict:
        report = self.get(report_id)
        if report is None:
            raise ValueError(f"Report '{report_id}' not found.")

        allowed = {
            "name", "description", "sources", "synthesis_prompt",
            "filename_template", "schedule",
        }
        for key, value in kwargs.items():
            if key not in allowed:
                raise ValueError(f"Cannot update field '{key}'.")
            if key == "sources":
                # Validate source IDs exist
                if source_store:
                    for sid in value:
                        if source_store.get(sid) is None:
                            raise ValueError(f"Source '{sid}' not found in source registry.")
                # Ensure prompts
                for sid, entry in value.items():
                    if not isinstance(entry, dict):
                        value[sid] = {"prompt": DEFAULT_SOURCE_PROMPT}
                    elif "prompt" not in entry or not entry["prompt"]:
                        entry["prompt"] = DEFAULT_SOURCE_PROMPT
            report[key] = value

        report["updated_at"] = datetime.now().isoformat()
        self._save()
        return report

    def delete(self, report_id: str) -> bool:
        if report_id not in self._reports():
            raise ValueError(f"Report '{report_id}' not found.")
        del self._reports()[report_id]
        self._save()
        return True

    def record_generation(self, report_id: str, run_dir: str) -> None:
        report = self.get(report_id)
        if report is None:
            raise ValueError(f"Report '{report_id}' not found.")
        report["stats"]["last_generated"] = datetime.now().isoformat()
        report["stats"]["generation_count"] += 1
        report["stats"]["last_run_dir"] = run_dir
        report["updated_at"] = datetime.now().isoformat()
        self._save()

    def create_run_dir(self, report_id: str) -> str:
        """Create a timestamped run directory and return its absolute path."""
        report = self.get(report_id)
        if report is None:
            raise ValueError(f"Report '{report_id}' not found.")

        output_dir = Path(self._expand(report["output_dir"]))
        timestamp = datetime.now().strftime("%Y%m%d_%H%M")
        run_dir = output_dir / timestamp
        run_dir.mkdir(parents=True, exist_ok=True)
        return str(run_dir)

    def get_history(self, report_id: str, limit: int = 10) -> list[dict]:
        """List past generation runs sorted by timestamp descending."""
        report = self.get(report_id)
        if report is None:
            raise ValueError(f"Report '{report_id}' not found.")

        output_dir = Path(self._expand(report["output_dir"]))
        if not output_dir.exists():
            return []

        runs = []
        for entry in sorted(output_dir.iterdir(), reverse=True):
            if entry.is_dir() and re.match(r"\d{8}_\d{4}$", entry.name):
                files = sorted(f.name for f in entry.iterdir() if f.is_file())
                runs.append({
                    "run_dir": str(entry),
                    "timestamp": entry.name,
                    "files": files,
                    "file_count": len(files),
                })
                if len(runs) >= limit:
                    break
        return runs
