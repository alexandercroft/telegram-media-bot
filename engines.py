"""The bot's two workers: The TET downloads, SCRIBE transcribes and translates."""
from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

import requests

MAX_FILE_BYTES = 50 * 1024 * 1024  # Bot API upload limit
os.environ["TET_MAX_BYTES"] = str(MAX_FILE_BYTES)  # The TET skips a larger version of a video

DOWNLOAD_TIMEOUT = 3600
TRANSCRIBE_TIMEOUT = 1800
TRANSLATE_TIMEOUT = 600


class EngineError(RuntimeError):
    """An error to show to the user."""


def download(config: dict, url: str, audio: bool = False) -> tuple[Path, list[Path]]:
    """Download into a temporary folder. The caller deletes the folder afterwards."""
    tet = Path(config["tet_dir"]).expanduser()
    folder = Path(tempfile.mkdtemp(prefix="media-bot-"))
    command = [str(tet / "venv/bin/python"), str(tet / "cli.py"), url, "-o", str(folder)]
    if audio:
        command.append("--audio")
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=DOWNLOAD_TIMEOUT)
        files = sorted(path for path in folder.iterdir() if path.is_file())
        if result.returncode or not files:
            raise EngineError((result.stderr.strip() or "The TET saved nothing")[-500:])
        return folder, files
    except (OSError, subprocess.TimeoutExpired) as exc:
        shutil.rmtree(folder, ignore_errors=True)
        raise EngineError(f"The TET: {exc}") from exc
    except EngineError:
        shutil.rmtree(folder, ignore_errors=True)
        raise


def transcribe(config: dict, path: Path) -> tuple[str, str, str]:
    """Return (file id, text, language code)."""
    job = _scribe(config, "post", "/api/transcribe_local", params={"path": str(path.resolve())})
    deadline = time.monotonic() + TRANSCRIBE_TIMEOUT
    while time.monotonic() < deadline:
        files = _scribe(config, "get", f"/api/status/{job['job_id']}").get("files") or [{}]
        status = files[0].get("status")
        if status == "done":
            data = _scribe(config, "get", f"/api/text/{files[0]['id']}")
            if data.get("output"):  # SCRIBE also saves a .md file; the chat already has the text
                Path(data["output"]).unlink(missing_ok=True)
            return data["id"], data.get("body") or "", data.get("language") or "unknown"
        if status == "error":
            raise EngineError(f"SCRIBE: {files[0].get('error')}")
        time.sleep(2)
    raise EngineError("SCRIBE: timeout")


def translate(config: dict, file_id: str, target: str) -> str:
    data = _scribe(config, "post", f"/api/translate/{file_id}", params={"to": target}, timeout=TRANSLATE_TIMEOUT)
    return data["translation"]


def _scribe(config: dict, method: str, path: str, params: dict | None = None, timeout: int = 30) -> dict:
    try:
        response = requests.request(method, config["scribe_url"] + path, params=params, timeout=timeout)
        data = response.json()
    except (requests.RequestException, ValueError) as exc:
        raise EngineError(f"SCRIBE is not responding: {exc}") from exc
    if not response.ok:
        raise EngineError(f"SCRIBE: {data.get('error')}")
    return data
