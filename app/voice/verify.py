"""Explicit operator command only. GET metadata, never start calls or simulations."""
import asyncio
from datetime import datetime, timezone
import hmac
import json
import logging
import os
import re
import tempfile

import httpx
from pydantic import BaseModel, ConfigDict, Field

from .vault import Credentials, IDENTIFIER, VAULT, VoiceError, unlock

EMMA = "Emma | Bella&Bona AI Sales Assistant"
EMMA_DEVELOPMENT = "Emma | Growth OS S9A.4 Development"
API = "https://api.retellai.com"


class Report(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    checked: int
    credential: str = Field(pattern=r"^[a-f0-9]{64}$")
    configuration: str = Field(pattern=r"^[a-f0-9]{64}$")
    version: int = Field(ge=0)
    published: bool
    language: str
    voice: str
    provider: str
    engine: str
    model: str
    storage: str
    retention_days: int | None
    signed_urls: bool | None
    duration_ms: int | None
    input_guards: int
    output_guards: int
    jailbreak_filter: bool = False
    advice_filter: bool = False
    end_call_tool: bool = False
    signed_ttl_ms: int | None = None
    has_welcome: bool = False
    has_prompt: bool = False
    scenario_inputs: bool = False
    extra_charges: bool = True
    memory_reported: bool = False
    reads_memory: bool | None = None
    updates_memory: bool | None = None
    extraction_fields: int
    webhook: bool
    memory: bool
    external_tools: bool | None
    engine_version: int | None
    detail_errors: list[str]


async def request_json(transport, request, size=1_000_000):
    # Use the transport directly. httpx.Client logs URLs containing private IDs.
    try:
        async with asyncio.timeout(12):
            response = await transport.handle_async_request(request)
            try:
                # Retell web-call creation returns 201. Metadata reads require 200.
                create = request.method == "POST" and request.url.path == "/v3/create-web-call"
                if response.status_code != (201 if create else 200):
                    raise VoiceError(f"http_{response.status_code}")
                data = bytearray()
                async for part in response.aiter_bytes():
                    if len(data) + len(part) > size:
                        raise VoiceError("response_too_large")
                    data.extend(part)
                body = json.loads(data)
                if not isinstance(body, dict):
                    raise VoiceError("invalid_response")
                return body
            finally:
                await response.aclose()
    except VoiceError:
        raise
    except (TimeoutError, httpx.TimeoutException):
        raise VoiceError("timeout") from None
    except httpx.TransportError:
        raise VoiceError("unavailable") from None
    except Exception:
        raise VoiceError("invalid_response") from None


async def inspect_agent(creds: Credentials, transport) -> Report:
    async def get(endpoint, resource, version=None):
        if not isinstance(resource, str) or not IDENTIFIER.fullmatch(resource):
            raise VoiceError("invalid_reference")
        request = httpx.Request("GET", f"{API}/{endpoint}/{resource}",
                                params={"version": version} if version is not None else None,
                                headers={"Authorization": "Bearer " + creds.key, "Accept-Encoding": "identity"},
                                extensions={"timeout": dict.fromkeys(("read", "write", "connect", "pool"), 8.0)})
        return await request_json(transport, request)

    agent = await get("get-agent", creds.agent)
    expected_name = EMMA_DEVELOPMENT if getattr(creds,"development",False) else EMMA
    if agent.get("agent_id") != creds.agent or agent.get("agent_name") != expected_name:
        raise VoiceError("wrong_agent")
    engine = agent.get("response_engine") or {}
    guards = agent.get("guardrail_config") or {}
    errors = []
    voice, llm = {}, {}
    try:
        voice = await get("get-voice", agent.get("voice_id"))
        if voice.get("voice_id") != agent["voice_id"]:
            raise VoiceError("wrong_voice")
    except VoiceError as exc:
        voice = {}
        errors.append("voice_" + str(exc))
    version = engine.get("version")
    tools = None
    configured = []
    if engine.get("type") == "retell-llm" and type(version) is int and version >= 0 and not errors:
        try:
            llm = await get("get-retell-llm", engine.get("llm_id"), version)
            if llm.get("llm_id") != engine["llm_id"] or llm.get("version") != version:
                raise VoiceError("wrong_version")
            if getattr(creds,"development",False):
                from .development import validate_revision
                validate_revision(agent,llm)
            configured = list(llm.get("general_tools") or [])
            for state in llm.get("states") or []:
                configured.extend(state.get("tools") or [])
            tools = bool(llm.get("mcps") or llm.get("knowledge_base_ids") or llm.get("pre_session_tools") or
                         agent.get("pre_session_tools") or llm.get("tool_ids") or
                         any(tool.get("type") != "end_call" for tool in configured))
        except VoiceError as exc:
            llm = {}
            errors.append("engine_" + str(exc))
    else:
        errors.append("engine_unverified")

    def label(value):
        if (isinstance(value, str) and re.fullmatch(r"[a-zA-Z0-9 ._()-]{1,48}", value)
                and creds.agent not in value and creds.key not in value):
            return value
        return "Unknown"

    primary = (llm.get("model_config") or {}).get("primary") or {}
    # Voice preview URLs may rotate. Bind only the voice identity, never a playback URL.
    config = json.dumps([agent, llm, [voice.get(k) for k in ("voice_id", "provider", "voice_name")]],
                        sort_keys=True, separators=(",", ":")).encode()
    return Report(checked=int(datetime.now(timezone.utc).timestamp()), credential=creds.fingerprint,
                  configuration=hmac.digest(creds.key.encode(), config, "sha256").hex(),
                  version=agent["version"], published=agent["is_published"],
                  language=label(agent.get("language")), voice=label(voice.get("voice_name")),
                  provider=label(voice.get("provider")), engine=label(engine.get("type")),
                  model=label(primary.get("model") or llm.get("model")),
                  storage=label(agent.get("data_storage_setting")),
                  retention_days=agent.get("data_storage_retention_days"), signed_urls=agent.get("opt_in_signed_url"),
                  duration_ms=agent.get("max_call_duration_ms"), input_guards=len(guards.get("input_topics") or []),
                  output_guards=len(guards.get("output_topics") or []),
                  jailbreak_filter="platform_integrity_jailbreaking" in (guards.get("input_topics") or []),
                  advice_filter="regulated_professional_advice" in (guards.get("output_topics") or []),
                  signed_ttl_ms=agent.get("signed_url_expiration_ms"),
                  end_call_tool=any(t.get("type") == "end_call" for t in configured),
                  has_welcome=bool(llm.get("begin_message")), has_prompt=bool(llm.get("general_prompt")),
                  scenario_inputs=all("{{"+key+"}}" in (llm.get("general_prompt") or "")
                                      for key in ("persona","company","simulation")),
                  extra_charges=bool((agent.get("pii_config") or {}).get("categories")
                      or agent.get("denoising_mode")=="noise-and-background-speech-cancellation"
                      or agent.get("enable_realtime_qa") or agent.get("personality")=="conversational"
                      or llm.get("personality")=="conversational" or agent.get("post_call_analysis_data")
                      or agent.get("post_call_analysis_model") not in (None,"tell-1")),
                  memory_reported=all(type((agent.get("contact_memory_config") or {}).get(k)) is bool
                                      for k in ("enable_read","enable_update")),
                  reads_memory=(agent.get("contact_memory_config") or {}).get("enable_read"),
                  updates_memory=(agent.get("contact_memory_config") or {}).get("enable_update"),
                  extraction_fields=len(agent.get("post_call_analysis_data") or []),
                  webhook=bool(agent.get("webhook_url")), memory=any(
                      (agent.get("contact_memory_config") or {}).get(k) for k in ("enable_read", "enable_update")),
                  external_tools=tools, engine_version=version, detail_errors=errors)


def save_report(report):
    with tempfile.NamedTemporaryFile(dir=VAULT, delete=False) as tmp:
        tmp.write(report.model_dump_json().encode())
    try:
        os.replace(tmp.name, VAULT / "status.json")
    finally:
        if os.path.exists(tmp.name):
            os.unlink(tmp.name)


async def main():
    logging.disable(logging.CRITICAL)
    creds = unlock()
    # Never leave a previous successful check visible after a failed refresh.
    (VAULT / "status.json").unlink(missing_ok=True)
    async with httpx.AsyncHTTPTransport(trust_env=False, retries=0) as transport:
        report = await inspect_agent(creds, transport)
    save_report(report)
    print("Authenticated. Emma identity matched.")
    print(report.model_dump_json(exclude={"credential", "configuration"}))


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except VoiceError as exc:
        print("Verification stopped:", str(exc))
        raise SystemExit(1) from None
    except Exception:
        print("Verification incomplete. No private details printed.")
        raise SystemExit(1) from None
