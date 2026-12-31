"""Version-pinned web calls only. A real transport requires the one-use operator launcher."""
import asyncio
import hashlib
import io
import wave
import re
import time
from typing import Literal, Protocol, get_args
from urllib.parse import urlsplit, parse_qs

import httpx
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from .vault import Credentials, VoiceError
from .verify import API, Report, request_json

from .ledger import MAX_MS

Persona = Literal["Office Manager", "HR Manager", "Finance Manager", "Facilities Manager", "Managing Director"]
SCENARIO = "lindenwerk-v2"
COMPANY = "Lindenwerk Demo GmbH"


def variables(persona):
    if persona not in get_args(Persona):
        raise VoiceError("invalid_role")
    return {"persona":persona, "company":COMPANY, "simulation":"true"}


def effective_ms(report):
    if type(report.duration_ms) is not int or not 0 < report.duration_ms <= MAX_MS:
        raise VoiceError("unsafe_duration")
    return min(MAX_MS,report.duration_ms)


class Ice(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    urls: str | list[str]
    username: str | None = None
    credential: str | None = Field(default=None, repr=False)

    @model_validator(mode="after")
    def check_servers(self):
        for url in [self.urls] if isinstance(self.urls, str) else self.urls:
            if url in ("stun:stun.l.google.com:19302", "stun:stun.cloudflare.com:3478"):
                continue  # Exact STUN endpoints in the V0 gateway configuration.
            if not re.fullmatch(r"(?:stun|turn|turns):[a-z0-9.-]+\.retellai\.com(:\d{1,5})?(\?transport=(tcp|udp))?", url):
                raise ValueError("Unreviewed ICE server")
        return self


class Join(BaseModel):
    model_config = ConfigDict(strict=True)
    call_id: str = Field(pattern=r"^[a-zA-Z0-9_-]{1,160}$")
    access_token: str = Field(min_length=1, max_length=8192, repr=False)
    transport: Literal["gateway"]
    ice_servers: list[Ice] = Field(max_length=8)
    expires_at: int

    def check_expiry(self, now_ms):
        # Absolute Unix milliseconds. The operator permit limits creation, not the
        # lifetime Retell assigns to a credential. Never infer units or extend expiry.
        if not 1_000_000_000_000 <= self.expires_at < 10_000_000_000_000:
            raise VoiceError("expiry_units")
        if self.expires_at <= now_ms:
            raise VoiceError("expiry_elapsed")


class Turn(BaseModel):
    model_config = ConfigDict(strict=True)
    role: Literal["agent", "user"]
    content: str = Field(min_length=1, max_length=4000)
    start_sec: float | None = Field(default=None,ge=0,le=7200,allow_inf_nan=False)
    end_sec: float | None = Field(default=None,ge=0,le=7200,allow_inf_nan=False)


def final_turns(rows):
    """Use one final snapshot, in provider order, including overlapping speakers.
    Never append the provisional caption buffer. Retain one-based source indices.
    """
    if not isinstance(rows,list) or len(rows)>300:
        raise VoiceError("invalid_outcome")
    result=[]
    for row in rows:
        if not isinstance(row,dict):
            raise VoiceError("invalid_outcome")
        words=row.get("words")
        times={}
        if isinstance(words,list) and words and isinstance(words[0],dict) and isinstance(words[-1],dict):
            start,end=words[0].get("start"),words[-1].get("end")
            if type(start) in (float,int) and type(end) in (float,int) and 0<=start<=end<=7200:
                times=dict(start_sec=start,end_sec=end)
        result.append(Turn.model_validate(dict(role=row.get("role"),content=row.get("content"),**times)))
    return result


class Result(BaseModel):
    model_config = ConfigDict(strict=True)
    unjoined: bool = False
    duration_ms: int = Field(ge=0, le=7_200_000)
    started: int | None = None
    ended: int | None = None
    extracted: int = 0
    end_reason: str | None = Field(default=None, pattern=r"^[a-z0-9_]{1,80}$")
    successful: bool | None = None
    cents: float | None = Field(ge=0, allow_inf_nan=False)
    turns: list[Turn] = Field(max_length=300)
    recording: str | None = Field(repr=False, exclude=True)


class VoiceProvider(Protocol):
    async def create(self, report: Report, persona: str, receipt: str) -> Join: ...
    async def result(self, report: Report, call_id: str) -> Result: ...
    async def download(self, result: Result) -> bytes: ...


class Retell:
    created_id: str | None = None

    def __init__(self, creds: Credentials, transport: httpx.MockTransport):
        if type(transport) is not httpx.MockTransport:
            raise VoiceError("live_disabled")
        self.creds, self.transport = creds, transport
        self.receipt = None

    async def _request(self, method, path, payload=None):
        req = httpx.Request(method, API + path, json=payload, headers={
            "Authorization": "Bearer " + self.creds.key, "Accept-Encoding": "identity"})
        return await request_json(self.transport, req)

    def _redact(self, model):
        text = model.model_dump_json()
        if self.creds.key in text or self.creds.agent in text:
            raise VoiceError("credential_echo")
        return model

    async def create(self, report, persona, receipt=None):
        if report.credential != self.creds.fingerprint:
            raise VoiceError("credentials_changed")
        self.receipt = receipt
        self.created_id = None
        context=variables(persona)
        if getattr(self,"calendar_snapshot",None) and self.creds.development:
            context["berlin_calendar"]=self.calendar_snapshot
        data = await self._request("POST", "/v3/create-web-call", {
            "agent_id": self.creds.agent, "agent_version": report.version,
            "metadata": {"simulation_ref": hashlib.sha256((receipt or "").encode()).hexdigest()},
            "agent_override": {"agent": {"max_call_duration_ms": effective_ms(report)}},
            "retell_llm_dynamic_variables": context})
        # Save only a safe correlation ID even when the remaining join fields are rejected.
        cid = data.get("call_id")
        if (isinstance(cid, str) and re.fullmatch(r"[a-zA-Z0-9_-]{1,160}", cid)
                and self.creds.key not in cid and self.creds.agent not in cid and cid != data.get("access_token")):
            self.created_id = cid
        try:
            join = Join.model_validate(data)
            if self.created_id is None:
                raise VoiceError("join_id")
            join.check_expiry(int(time.time()*1000))
            return self._redact(join)
        except ValidationError as exc:
            fields = {"ice_servers":"join_ice", "access_token":"join_token", "transport":"join_transport",
                      "call_id":"join_id", "expires_at":"expiry_malformed" if "expires_at" in data else "expiry_missing"}
            field = exc.errors(include_input=False)[0]["loc"][0]
            raise VoiceError(fields.get(field, "invalid_session")) from None

    def _verify_call(self, report, data):
        if (not isinstance(data, dict) or data.get("agent_id") != self.creds.agent
                or type(data.get("agent_version")) is not int or data["agent_version"] != report.version
                or data.get("call_type") != "web_call"):
            raise VoiceError("wrong_call")
        meta = data.get("metadata")
        if self.receipt and (not isinstance(meta, dict)
                or meta.get("simulation_ref") != hashlib.sha256(self.receipt.encode()).hexdigest()):
            raise VoiceError("wrong_call")

    async def lookup(self, report):
        """Read-only recovery. V0 history filters can omit the draft, so verify version locally."""
        if not self.receipt or report.credential != self.creds.fingerprint:
            raise VoiceError("missing_receipt")
        ref = hashlib.sha256(self.receipt.encode()).hexdigest()
        data = await self._request("POST", "/v3/list-calls", {"filter_criteria":{"metadata":[
            {"key":"simulation_ref", "type":"string", "op":"eq", "value":ref}]}, "limit":2})
        rows = data.get("items")
        if not isinstance(rows, list) or len(rows) != 1 or data.get("has_more") is not False:
            raise VoiceError("no_unique_match")
        self._verify_call(report, rows[0])
        return rows[0].get("call_id")

    async def result(self, report, call_id):
        if not isinstance(call_id, str) or not re.fullmatch(r"[a-zA-Z0-9_-]{1,160}", call_id):
            raise VoiceError("invalid_call")
        data = await self._request("GET", "/v2/get-call/" + call_id)
        self._verify_call(report, data)
        if data.get("call_id") != call_id:
            raise VoiceError("wrong_call")
        cost = data.get("call_cost")
        if (self.receipt and data.get("call_status") == "error"
                and data.get("disconnection_reason") == "error_user_not_joined"
                and type(data.get("start_timestamp")) is int and data["start_timestamp"] > 0
                and data["start_timestamp"] == data.get("end_timestamp")
                and type(data.get("duration_ms")) is int and data["duration_ms"] == 0
                and isinstance(cost, dict) and cost.get("product_costs") == []
                and all(type(cost.get(k)) in (int,float) and cost[k] == 0
                        for k in ("combined_cost","total_duration_seconds"))
                and not any(data.get(k) for k in ("transcript","transcript_object","recording_url",
                                                   "recording_multi_channel_url","transfer_end_timestamp"))):
            return Result(unjoined=True, duration_ms=0, cents=0, turns=[], recording=None)
        if data.get("call_status") != "ended":
            raise VoiceError("pending")
        try:
            return self._redact(Result(duration_ms=data["duration_ms"],
                started=data.get("start_timestamp"), ended=data.get("end_timestamp"),
                end_reason=data.get("disconnection_reason"),
                successful=(data.get("call_analysis") or {}).get("call_successful"),
                extracted=len((data.get("call_analysis") or {}).get("custom_analysis_data") or {}),
                cents=(data.get("call_cost") or {}).get("combined_cost"),
                turns=final_turns(data.get("transcript_object") or []),
                recording=data.get("recording_multi_channel_url")))
        except (ValidationError, KeyError, AttributeError):
            raise VoiceError("invalid_outcome") from None

    async def download(self, result):
        # Never forward the bearer token to storage or follow an arbitrary URL.
        url = urlsplit(result.recording or "")
        permitted = url.netloc == "retellai.s3.us-west-2.amazonaws.com"
        if url.netloc == "d1d33audaiiiuu.cloudfront.net":
            params = parse_qs(url.query,keep_blank_values=True)
            permitted = (set(params)=={"Key-Pair-Id","Signature","Expires"}
                         and all(len(v)==1 and v[0] for v in params.values())
                         and re.fullmatch(r"[0-9]{10,11}",params["Expires"][0])
                         and int(params["Expires"][0])>time.time())
        if (url.scheme != "https" or not permitted
                or not url.path.endswith(".wav") or not url.query or url.fragment
                or self.creds.key in result.recording or self.creds.agent in result.recording):
            raise VoiceError("recording_unavailable")
        async with asyncio.timeout(12):
            response = await self.transport.handle_async_request(httpx.Request("GET", result.recording))
            try:
                if response.status_code != 200:
                    raise VoiceError("recording_unavailable")
                raw = bytearray()
                async for part in response.aiter_bytes():
                    if len(raw) + len(part) > 50_000_000:
                        raise VoiceError("recording_too_large")
                    raw.extend(part)
                with wave.open(io.BytesIO(raw)) as audio:
                    frames = audio.getnframes()
                    if (audio.getnchannels() != 2 or not frames or not 8000 <= audio.getframerate() <= 96000
                            or audio.getsampwidth() not in (2, 3, 4)
                            or frames * audio.getsampwidth() * 2 > len(raw)
                            or abs(frames * 1000 / audio.getframerate() - result.duration_ms) > 2000
                            or len(audio.readframes(frames)) != frames * audio.getsampwidth() * 2):
                        raise VoiceError("incomplete_recording")
                return bytes(raw)
            finally:
                await response.aclose()


class HostedRetell(Retell):
    """Created only by the explicit console launcher. One create attempt per process."""
    def __init__(self, creds, report, *, transport=None):
        self.creds = creds
        self.report = report
        self.mocked = transport is not None
        self.transport = transport or httpx.AsyncHTTPTransport(trust_env=False, retries=0)
        self.receipt = None

    async def wait_for_ongoing(self, call_id):
        # The SDK emits call_started on gateway acceptance, before ICE completes.
        # The transcript socket rejects registered calls. Bound reads by the caption deadline.
        if not self.receipt or not re.fullmatch(r"[a-zA-Z0-9_-]{1,160}", call_id):
            raise VoiceError("invalid_call")
        async with asyncio.timeout(4):
            for delay in (0, 0.25, 0.5, 0.75):
                await asyncio.sleep(delay)
                data = await self._request("GET", "/v2/get-call/" + call_id)
                self._verify_call(self.report, data)
                if data.get("call_id") != call_id:
                    raise VoiceError("wrong_call")
                if data.get("call_status") == "ongoing":
                    return
                if data.get("call_status") != "registered":
                    break
        raise VoiceError("not_ongoing")

    async def recheck(self):
        from .verify import inspect_agent
        from .studio import checks
        current = await inspect_agent(self.creds, self.transport)
        if checks(current) or current.configuration != self.report.configuration:
            raise VoiceError("configuration_changed")

    async def create(self, report, persona, receipt):
        if (self.receipt or not re.fullmatch("[a-f0-9]{32}", receipt)
                or report != self.report):
            raise VoiceError("review_changed")
        if self.creds.development and not getattr(self,"calendar_snapshot",None):
            raise VoiceError("calendar_unavailable")
        return await super().create(report, persona, receipt)
