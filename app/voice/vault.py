"""Read the setup script's CurrentUser blob only on an explicit server operation."""
import ctypes as ct
import hashlib
import os
from pathlib import Path
import re
import subprocess
from dataclasses import dataclass

from ..core import ROOT

from .. import demo_paths
VAULT = demo_paths.resource("retell") if demo_paths.ATTENDED else ROOT.parent / "private" / "retell"
IDENTIFIER = re.compile(r"[A-Za-z0-9_-]{1,4096}")


@dataclass(frozen=True, repr=False)
class Credentials:
    agent: str
    key: str
    fingerprint: str
    development: bool = False


class VoiceError(Exception):
    """Only public error codes. No provider bodies, paths or exceptions."""


def parse(raw: bytes, fingerprint: str) -> Credentials:
    agent, _, key = raw.partition(b"\n")
    if (not re.fullmatch(rb"[A-Za-z0-9_-]{1,4096}", agent)
            or not re.fullmatch(rb"[!-~]{1,4096}", key) or agent == key):
        raise VoiceError("invalid_credentials")
    return Credentials(agent.decode("ascii"), key.decode("ascii"), fingerprint)


def ciphertext(directory: Path) -> bytes:
    path = directory / "credentials.dpapi"
    if any(p.is_symlink() or p.is_junction() for p in (directory.parent, directory, path)):
        raise VoiceError("unsafe_storage")
    if not path.is_file():
        raise VoiceError("missing_credentials")
    if not 16 <= path.stat().st_size <= 16384:
        raise VoiceError("invalid_credentials")
    return path.read_bytes()


class Blob(ct.Structure):
    _fields_ = [("size", ct.c_uint32), ("ptr", ct.c_void_p)]


def dpapi(data: bytes, *, encrypt=False) -> bytes:
    buf = ct.create_string_buffer(data)
    source, out = Blob(len(data), ct.addressof(buf)), Blob()
    crypt = ct.windll.crypt32.CryptProtectData if encrypt else ct.windll.crypt32.CryptUnprotectData
    if not crypt(ct.byref(source), None, None, None, None, 1, ct.byref(out)):
        raise VoiceError("protected_data_unavailable")
    try:
        return ct.string_at(out.ptr, out.size)
    finally:
        ct.memset(out.ptr, 0, out.size)
        ct.windll.kernel32.LocalFree(ct.c_void_p(out.ptr))


def unlock() -> Credentials:
    if os.name != "nt":
        raise VoiceError("windows_required")
    try:
        # Only the ACL check crosses the process boundary, never the plaintext.
        exe = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
        subprocess.run([str(exe), "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
                        "-Command", r". .\tools\setup_retell.ps1; Assert-RetellAccess private\retell; "
                        r"Assert-RetellAccess private\retell\credentials.dpapi"],
                       env={**os.environ, "PSModulePath": str(exe.parent / "Modules")},
                       cwd=VAULT.parent.parent, check=True, timeout=10, stdin=subprocess.DEVNULL,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW)
        data = ciphertext(VAULT)

        return parse(dpapi(data), hashlib.sha256(data).hexdigest())
    except VoiceError:
        raise
    except Exception:
        raise VoiceError("credential_access_failed") from None
