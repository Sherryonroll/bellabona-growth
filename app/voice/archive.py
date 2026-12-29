"""Operator-local evidence. No signed links or temporary join details on disk."""
import hashlib
import json
import os
from pathlib import Path
import tempfile

from .vault import VAULT, dpapi, VoiceError


def write_private(path: Path, payload: bytes):
    if path.parent.is_symlink() or path.parent.is_junction() or path.is_symlink():
        raise VoiceError("unsafe_storage")
    protected = dpapi(payload, encrypt=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        tmp.write(protected)
        tmp.flush()
        os.fsync(tmp.fileno())
    try:
        if dpapi(Path(tmp.name).read_bytes()) != payload:
            raise VoiceError("storage_check_failed")
        os.replace(tmp.name, path)
    finally:
        Path(tmp.name).unlink(missing_ok=True)


class Archive:
    def __init__(self, workspace, campaign, key, folder=VAULT):
        self.scope = dict(workspace=workspace, campaign=campaign, request=key)
        self.code = hashlib.sha256(json.dumps(self.scope, sort_keys=True).encode()).hexdigest()
        self.folder = folder
        self.recording = folder / (self.code + ".wav.dpapi")
        self.notes = folder / (self.code + ".json.dpapi")
        self.ticket = folder / (self.scope["request"] + ".ticket.dpapi")

    def require_consent(self):
        if self.ticket.is_symlink() or json.loads(dpapi(self.ticket.read_bytes())) != self.scope:
            raise VoiceError("consent_unavailable")

    def checkpoint(self):
        if self.ticket.exists():
            self.require_consent()
            return
        write_private(self.ticket, json.dumps(self.scope).encode())

    def save(self, outcome, result):
        self.require_consent()
        body = {"scope":self.scope, "outcome":outcome, "result":result.model_dump()}
        write_private(self.notes, json.dumps(body, ensure_ascii=False).encode("utf-8"))

    def read_audio(self):
        self.require_consent()
        if self.recording.is_symlink() or self.recording.stat().st_size > 51_000_000:
            raise VoiceError("unsafe_recording")
        data = dpapi(self.recording.read_bytes())
        if not data.startswith(self.code.encode()):
            raise VoiceError("wrong_recording")
        return data[64:]

    def store_audio(self, data):
        self.require_consent()
        write_private(self.recording, self.code.encode() + data)

    def discard(self):
        write_private(self.ticket, json.dumps({**self.scope, "withdrawn": True}).encode())
        self.recording.unlink(missing_ok=True)
        self.notes.unlink(missing_ok=True)
