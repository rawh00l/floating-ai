"""Zero-dependency GitHub Releases updater for Floating AI."""

from __future__ import annotations

import json
import os
from pathlib import Path
import re
import subprocess
import urllib.error
import urllib.request
from typing import Callable

from version import APP_VERSION, GITHUB_REPO, SETUP_ASSET_NAME


class UpdateError(Exception):
    """Raised when checking or downloading an update fails."""


def _parse_version(tag: str) -> tuple[int, ...]:
    nums = [int(x) for x in re.findall(r"\d+", tag)]
    return tuple(nums) if nums else (0,)


def check_for_update(timeout: int = 12) -> tuple[bool, str, str]:
    """Check GitHub Releases for a newer version.

    Returns (has_update, latest_version_str, download_url).
    """
    url = f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest"
    req = urllib.request.Request(
        url,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": f"FloatingAI/{APP_VERSION}",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="replace"))
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return False, APP_VERSION, ""
        raise UpdateError(f"Update check failed (HTTP {exc.code})") from exc
    except urllib.error.URLError as exc:
        raise UpdateError(f"Network error: {exc.reason}") from exc

    tag = str(data.get("tag_name", "")).strip()
    latest = tag.lstrip("vV") or APP_VERSION
    if _parse_version(latest) <= _parse_version(APP_VERSION):
        return False, latest, ""

    download_url = ""
    for asset in data.get("assets") or []:
        if str(asset.get("name", "")).strip() == SETUP_ASSET_NAME:
            download_url = str(asset.get("browser_download_url", "")).strip()
            break
    if not download_url:
        download_url = f"https://github.com/{GITHUB_REPO}/releases/latest/download/{SETUP_ASSET_NAME}"

    return True, latest, download_url


def download_and_install_update(
    download_url: str,
    on_progress: Callable[[int], None] | None = None,
    timeout: int = 120,
) -> Path:
    """Download the latest Setup.exe to %TEMP% and launch silent upgrade."""
    if not download_url.startswith("https://"):
        raise UpdateError("Invalid update URL.")

    temp_dir = Path(os.environ.get("TEMP", str(Path.home())))
    dest = temp_dir / SETUP_ASSET_NAME

    req = urllib.request.Request(
        download_url,
        headers={"User-Agent": f"FloatingAI/{APP_VERSION}"},
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            total = int(resp.headers.get("Content-Length") or 0)
            downloaded = 0
            with open(dest, "wb") as fh:
                while True:
                    chunk = resp.read(65536)
                    if not chunk:
                        break
                    fh.write(chunk)
                    downloaded += len(chunk)
                    if total > 0 and on_progress is not None:
                        pct = min(100, int((downloaded * 100) / total))
                        on_progress(pct)
    except (urllib.error.URLError, OSError) as exc:
        raise UpdateError(f"Download failed: {exc}") from exc

    subprocess.Popen(
        [str(dest), "--silent"],
        creationflags=getattr(subprocess, "DETACHED_PROCESS", 0),
    )
    return dest
