"""One private S9A.4 profile. No provisioning or automatic fallback in the app."""
import hashlib
import json
from .vault import Credentials, IDENTIFIER, VAULT, VoiceError, dpapi, unlock
from .verify import Report, EMMA_DEVELOPMENT

REVISION="f2e0281d1ab978207f2f9d7998ba3428683cd58f31f760fb32a6ba38942cd732"
PROFILE="emma-94.dpapi"


def validate_revision(agent,llm):
    prompt=llm.get("general_prompt")
    if (not isinstance(prompt,str) or hashlib.sha256(prompt.encode()).hexdigest()!=REVISION
            or "{{berlin_calendar}}" not in prompt or llm.get("is_published") is not False
            or agent.get("is_published") is not False or agent.get("agent_name")!=EMMA_DEVELOPMENT
            or agent.get("timezone")!="Europe/Berlin" or agent.get("max_call_duration_ms")!=238000):
        raise VoiceError("development_mismatch")


def credentials(original,agent):
    if (not isinstance(agent,str) or not IDENTIFIER.fullmatch(agent)
            or agent in (original.agent,original.key) or original.development):
        raise VoiceError("profile_mismatch")
    fingerprint=hashlib.sha256((original.fingerprint+"|S9A.4|"+agent).encode()).hexdigest()
    return Credentials(agent,original.key,fingerprint,development=True)


def profile():
    original=unlock()
    path=VAULT/PROFILE
    try:
        if path.is_symlink() or path.stat().st_size>32768:
            raise VoiceError("profile_mismatch")
        data=json.loads(dpapi(path.read_bytes()))
        creds=credentials(original,data["agent"])
        report=Report.model_validate(data["report"])
        if (data["revision"]!=REVISION or data["source"]!=original.fingerprint
                or report.credential!=creds.fingerprint or report.published or report.version!=0
                or report.engine_version!=0 or report.duration_ms!=238000):
            raise VoiceError("profile_mismatch")
        return creds,report
    except (OSError,ValueError,TypeError,KeyError):
        raise VoiceError("profile_unavailable") from None

