"""Links waiting on disk: a restart of the bot loses none of them."""
from __future__ import annotations

import asyncio
import json
import logging
import os
from pathlib import Path
from typing import Any


class LinkQueue:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.wake = asyncio.Event()
        self.jobs: list[dict[str, Any]] = self._load()

    def _load(self) -> list[dict[str, Any]]:
        try:
            jobs = json.loads(self.path.read_text(encoding="utf-8"))
            if isinstance(jobs, list) and all(isinstance(job, dict) and job.get("url") for job in jobs):
                return jobs
        except FileNotFoundError:
            return []
        except (OSError, ValueError):
            pass
        logging.error("queue file is unreadable, set aside: %s", self.path)
        try:
            os.replace(self.path, self.path.with_suffix(".bad"))
        except OSError:
            pass
        return []

    def save(self) -> None:
        """Write a temporary file and swap it in: an interrupted write keeps the old one."""
        tmp = self.path.with_suffix(".tmp")
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with tmp.open("w", encoding="utf-8") as out:
                json.dump(self.jobs, out, ensure_ascii=False, indent=1)
                out.flush()
                os.fsync(out.fileno())
            os.replace(tmp, self.path)
        except OSError as exc:  # go on from memory
            logging.error("queue save failed: %s", exc)

    def add(self, job_id: int, chat_id: int, url: str, mode: str) -> None:
        if any(job["id"] == job_id for job in self.jobs):
            return
        self.jobs.append({
            "id": job_id, "chat_id": chat_id, "url": url, "mode": mode,
            "attempts": 0, "status_id": None, "sent": [], "kept": [],
        })
        self.save()
        self.wake.set()

    def remove(self, job: dict[str, Any]) -> None:
        self.jobs.remove(job)
        self.save()

    async def next(self) -> dict[str, Any]:
        while not self.jobs:
            self.wake.clear()
            await self.wake.wait()
        return self.jobs[0]
