#!/usr/bin/env python3
"""
Source fetching engine for the report-generator skill.

Handles four source types: file, command, url, skill.
Includes caching support with refresh policies.

Stdlib only — runs on /usr/bin/python3 (Apple Python 3.9.6).
"""
from __future__ import annotations

import glob as glob_mod
import json
import os
import subprocess
import time
import urllib.request
import urllib.error
from datetime import datetime
from pathlib import Path


# ---------------------------------------------------------------------------
# Cache helpers
# ---------------------------------------------------------------------------

def _check_cache(source: dict, force_refresh: bool) -> str | None:
    """Return cached content if still fresh, else None."""
    policy = source.get("refresh_policy", "always")
    cache_path = source.get("cache_path")

    if force_refresh or policy == "always" or not cache_path:
        return None

    expanded = os.path.expanduser(cache_path)
    if not os.path.exists(expanded):
        return None

    if policy == "manual":
        # Always use cache for manual policy (unless force_refresh)
        with open(expanded, "r", encoding="utf-8") as f:
            return f.read()

    if policy == "if_older_than":
        refresh_minutes = source.get("refresh_minutes") or 60
        age_seconds = time.time() - os.path.getmtime(expanded)
        if age_seconds < refresh_minutes * 60:
            with open(expanded, "r", encoding="utf-8") as f:
                return f.read()

    return None


def _write_cache(source: dict, data: str) -> None:
    """Write fetched data to the cache file."""
    cache_path = source.get("cache_path")
    if not cache_path:
        return
    expanded = os.path.expanduser(cache_path)
    Path(expanded).parent.mkdir(parents=True, exist_ok=True)
    with open(expanded, "w", encoding="utf-8") as f:
        f.write(data)


# ---------------------------------------------------------------------------
# Type-specific fetchers
# ---------------------------------------------------------------------------

def _fetch_file(config: dict) -> str:
    """Read a local file. Supports glob patterns with pick=latest|all."""
    raw_path = config.get("path", "")
    expanded = os.path.expanduser(raw_path)
    pick = config.get("pick", "latest")

    if "*" in expanded or "?" in expanded:
        matches = glob_mod.glob(expanded)
        if not matches:
            raise FileNotFoundError(f"No files matching glob: {raw_path}")

        if pick == "latest":
            matches.sort(key=os.path.getmtime)
            target = matches[-1]
            with open(target, "r", encoding="utf-8") as f:
                return f.read()
        else:  # all
            parts = []
            matches.sort(key=os.path.getmtime)
            for m in matches:
                with open(m, "r", encoding="utf-8") as f:
                    parts.append(f"--- {os.path.basename(m)} ---\n{f.read()}")
            return "\n\n".join(parts)
    else:
        if not os.path.exists(expanded):
            raise FileNotFoundError(f"File not found: {raw_path}")
        with open(expanded, "r", encoding="utf-8") as f:
            return f.read()


def _fetch_command(config: dict) -> str:
    """Run a subprocess and capture stdout."""
    command = config.get("command", "")
    args = config.get("args", [])
    timeout = config.get("timeout", 30)

    if not command:
        raise ValueError("Command config missing 'command' field.")

    cmd = [command] + list(args)

    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        if result.returncode != 0:
            error_msg = result.stderr.strip() or f"Command exited with code {result.returncode}"
            return f"[ERROR] {error_msg}\n\n{result.stdout}"
        return result.stdout
    except subprocess.TimeoutExpired:
        raise TimeoutError(f"Command timed out after {timeout}s: {' '.join(cmd)}")


def _fetch_url(config: dict) -> str:
    """HTTP GET a URL via urllib."""
    url = config.get("url", "")
    headers = config.get("headers", {})

    if not url:
        raise ValueError("URL config missing 'url' field.")

    req = urllib.request.Request(url)
    req.add_header("User-Agent", "Clawdbot/1.0 (Report Generator)")
    for key, value in headers.items():
        req.add_header(key, value)

    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as e:
        raise ConnectionError(f"HTTP {e.code} fetching {url}: {e.reason}")
    except urllib.error.URLError as e:
        raise ConnectionError(f"URL error fetching {url}: {e.reason}")


def _fetch_skill(config: dict) -> str:
    """Run another clawdbot skill's main.py."""
    skill_name = config.get("skill_name", "")
    args = config.get("args", [])

    if not skill_name:
        raise ValueError("Skill config missing 'skill_name' field.")

    skill_dir = os.path.expanduser(f"~/.clawdbot/skills/{skill_name}")
    main_py = os.path.join(skill_dir, "scripts", "main.py")

    if not os.path.exists(main_py):
        raise FileNotFoundError(f"Skill script not found: {main_py}")

    return _fetch_command({
        "command": "/usr/bin/python3",
        "args": [main_py] + list(args),
        "timeout": config.get("timeout", 60),
    })


# ---------------------------------------------------------------------------
# Dispatcher
# ---------------------------------------------------------------------------

_FETCHERS = {
    "file": _fetch_file,
    "command": _fetch_command,
    "url": _fetch_url,
    "skill": _fetch_skill,
}


def fetch_source(source: dict, force_refresh: bool = False) -> dict:
    """
    Fetch data for a single source. Returns a result dict:
    {source_id, source_name, type, status, data, fetched_at, from_cache}
    """
    sid = source["id"]
    sname = source["name"]
    stype = source["type"]
    config = source["config"]

    # Check cache first
    cached = _check_cache(source, force_refresh)
    if cached is not None:
        return {
            "source_id": sid,
            "source_name": sname,
            "type": stype,
            "status": "ok",
            "data": cached,
            "fetched_at": datetime.now().isoformat(),
            "from_cache": True,
        }

    fetcher = _FETCHERS.get(stype)
    if fetcher is None:
        return {
            "source_id": sid,
            "source_name": sname,
            "type": stype,
            "status": "error",
            "data": f"Unknown source type: {stype}",
            "fetched_at": datetime.now().isoformat(),
            "from_cache": False,
        }

    try:
        data = fetcher(config)
        _write_cache(source, data)
        return {
            "source_id": sid,
            "source_name": sname,
            "type": stype,
            "status": "ok",
            "data": data,
            "fetched_at": datetime.now().isoformat(),
            "from_cache": False,
        }
    except Exception as e:
        return {
            "source_id": sid,
            "source_name": sname,
            "type": stype,
            "status": "error",
            "data": f"Fetch error: {e}",
            "fetched_at": datetime.now().isoformat(),
            "from_cache": False,
        }


def fetch_all_for_report(
    report: dict,
    source_store,
    run_dir: str,
    force_refresh: bool = False,
) -> dict:
    """
    Fetch all sources for a report, save raw files to run_dir.
    Returns a manifest dict with file paths, prompts, and statuses.
    """
    results = []

    for sid, source_config in report["sources"].items():
        source_def = source_store.get(sid)
        if source_def is None:
            results.append({
                "source_id": sid,
                "source_name": sid,
                "type": "unknown",
                "status": "error",
                "data": f"Source '{sid}' not found in registry.",
                "raw_file": None,
                "prompt": source_config.get("prompt", ""),
                "fetched_at": datetime.now().isoformat(),
            })
            continue

        result = fetch_source(source_def, force_refresh)

        # Save raw file
        raw_filename = f"raw_{sid}.md"
        raw_path = os.path.join(run_dir, raw_filename)
        with open(raw_path, "w", encoding="utf-8") as f:
            f.write(result["data"])

        results.append({
            "source_id": sid,
            "source_name": result["source_name"],
            "type": result["type"],
            "status": result["status"],
            "raw_file": raw_path,
            "prompt": source_config.get("prompt", ""),
            "fetched_at": result["fetched_at"],
            "from_cache": result.get("from_cache", False),
        })

    return {
        "report_id": report["id"],
        "report_name": report["name"],
        "run_dir": run_dir,
        "fetched_at": datetime.now().isoformat(),
        "source_count": len(results),
        "sources": results,
        "synthesis_prompt": report.get("synthesis_prompt", ""),
    }
