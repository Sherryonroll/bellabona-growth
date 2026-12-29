"""Read only Retell's live transcript. Audio stays in the browser SDK."""
import asyncio
import base64
import json
import math
import os
from pathlib import Path
import re
import subprocess

from ..core import ROOT
from .evidence import stop_reason


class Transcript:
    def __init__(self):
        self.items = {}
        self.status = "connecting"
        self.task = None
        self.stop = None

    def apply(self, event, creds):
        if event.get("type") == "call_ended":
            self.status = "ended"
            return
        if event.get("type") not in {"transcript_updated", "transcript_snapshot"}:
            return
        self.status = "listening"
        for item in event["transcripts"]:
            role = item.get("role")
            if role not in ("agent", "user"):
                continue
            key, text, at = item["id"], item["content"], item["time_sec"]
            if (not re.fullmatch(role+r"_\d{1,6}", key) or not isinstance(text, str) or len(text)>4000
                    or not math.isfinite(at) or creds.key in text or creds.agent in text):
                continue
            if role == "user":
                reason = stop_reason(text)
                if reason == "withdraw" or not self.stop:
                    self.stop = reason
            if (key in self.items and event["type"] == "transcript_snapshot") or len(self.items) >= 300:
                continue
            self.items[key] = {"role":role, "content":text, "time":at}

    async def stream(self, call_id, adapter):
        proc = None
        try:
            await adapter.wait_for_ongoing(call_id)
            creds = adapter.creds
            exe = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
            proc = await asyncio.create_subprocess_exec(str(exe), "-NoProfile", "-NonInteractive",
                "-ExecutionPolicy", "Bypass", "-File", str(ROOT.parent/"tools/voice_monitor.ps1"),
                stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, stderr=subprocess.DEVNULL,
                limit=400000, creationflags=subprocess.CREATE_NO_WINDOW)
            proc.stdin.write((call_id+"\n"+creds.key+"\n").encode("ascii"))
            await proc.stdin.drain()
            proc.stdin.close()
            async with asyncio.timeout(250):
                while packet := await proc.stdout.readline():
                    self.apply(json.loads(base64.b64decode(packet.strip(), validate=True)), creds)
                    if self.status == "ended":
                        return
        except Exception:
            pass
        finally:
            if self.status != "ended":
                self.status = "unavailable"
            if proc and proc.returncode is None:
                try:
                    proc.kill()
                except ProcessLookupError:
                    pass
                await proc.wait()

    def close(self):
        if self.task and not self.task.done():
            self.task.cancel()
