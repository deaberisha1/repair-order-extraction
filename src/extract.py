from __future__ import annotations

import os
import time
from datetime import date
from typing import Any, Optional

from dotenv import load_dotenv
from groq import BadRequestError, Groq, RateLimitError
from pydantic import ValidationError

from src.cache import ResponseCache
from src.dates import resolve_date
from src.schema import ExtractedFields, Record

DEFAULT_MODEL = "openai/gpt-oss-20b"

SYSTEM_PROMPT = """You turn a customer's message to a device repair shop into a structured record.

Rules:

- Never invent information. If the message does not state something, use null.
- is_order is true whenever the customer describes a problem with a device of
  theirs that they want dealt with, even if they never explicitly ask for a
  repair. Describing the fault is enough. Asking whether you have availability
  is an order. Mark it false only when the message is not about a specific
  broken device of theirs: general price enquiries, opening hours, thank-you
  notes, marketing. When is_order is false, every other field must be null.
- device: the device as the customer wrote it, including brand and model, with
  "my" removed. If no device is named, null. A phrase such as "a device i have
  at home" does not name a device.
- fault: the core problem only. Drop qualifiers, durations, explanations and
  trailing punctuation.
  "makes a loud buzzing sound whenever i plug it in" -> "makes a buzzing sound"
  "the touchpad stopped working about three weeks ago" -> "touchpad stopped working"
  "speaker is crackly and the volume is stuck" -> "crackly speaker, volume stuck"
  A vague complaint is still a fault: "acting weird" is a fault, not null.
- preferred_date_raw: only the time expression itself, never the sentence around it.
  "could i pop in on saturday?" -> "saturday"
  "would monday suit you at all" -> "monday"
  "i was hoping to come by on the 14th" -> "the 14th"
  Vague phrases such as "next week" or "sometime after the holidays" belong here
  unchanged. Never work out a date yourself. "asap" is not a date.
- contact: the email address or phone number exactly as written.
- urgency: "urgent" only if the customer signals haste, "flexible" only if they
  signal the opposite. If they signal neither, null. Never infer urgency from how
  serious the fault sounds.

Keep the customer's own wording and capitalisation."""

RETRY_PROMPT = """Your previous answer did not fit the required format: {error}

Return a corrected record. Use null for anything the message does not state."""


class ExtractionError(Exception):
    pass


def strict_schema() -> dict[str, Any]:
    schema = ExtractedFields.model_json_schema()
    schema.pop("title", None)
    for field in schema["properties"].values():
        field.pop("title", None)
        field.pop("default", None)
    schema["required"] = list(schema["properties"])
    schema["additionalProperties"] = False
    return schema


def build_client() -> Groq:
    load_dotenv()
    api_key = os.environ.get("GROQ_API_KEY")
    if not api_key:
        raise ExtractionError(
            "GROQ_API_KEY is not set. Copy .env.example to .env and add your key."
        )
    return Groq(api_key=api_key)


def resolve_model_name(model: Optional[str] = None) -> str:
    if model:
        return model
    load_dotenv()
    return os.environ.get("GROQ_MODEL", DEFAULT_MODEL)


def build_messages(message: str) -> list[dict[str, str]]:
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": message},
    ]


def call_model(
    client: Groq,
    model: str,
    messages: list[dict[str, str]],
    strict: bool = True,
    rate_limit_retries: int = 4,
) -> str:
    for attempt in range(rate_limit_retries + 1):
        try:
            response = client.chat.completions.create(
                model=model,
                messages=messages,
                temperature=0,
                response_format={
                    "type": "json_schema",
                    "json_schema": {
                        "name": "repair_record",
                        "strict": strict,
                        "schema": strict_schema(),
                    },
                },
            )
            break
        except RateLimitError as error:
            if attempt == rate_limit_retries:
                raise
            time.sleep(_retry_delay(error, attempt))

    content = response.choices[0].message.content
    if not content:
        raise ExtractionError("the model returned an empty response")
    return content


def extract_record(
    message: str,
    received: date,
    client: Optional[Groq] = None,
    model: Optional[str] = None,
    max_attempts: int = 2,
    cache: Optional[ResponseCache] = None,
) -> Record:
    model = resolve_model_name(model)
    cache_key = ResponseCache.key(model, SYSTEM_PROMPT, message) if cache is not None else None
    if cache_key is not None:
        cached = cache.get(cache_key)
        if cached is not None:
            return _build_record(cached, received)

    client = client or build_client()
    messages = build_messages(message)
    last_error: Optional[ValidationError] = None

    last_reason: Optional[str] = None
    strict = True

    for _ in range(max_attempts):
        try:
            content = call_model(client, model, messages, strict=strict)
        except BadRequestError as error:
            last_reason = f"provider rejected the generation: {_short(error)}"
            strict = False
            continue
        try:
            fields = ExtractedFields.model_validate_json(content)
        except ValidationError as error:
            last_error = error
            last_reason = summarise(error)
            strict = False
            messages = messages + [
                {"role": "assistant", "content": content},
                {"role": "user", "content": RETRY_PROMPT.format(error=summarise(error))},
            ]
            continue
        if cache_key is not None:
            cache.set(cache_key, content)
        return Record(
            **fields.model_dump(),
            preferred_date=resolve_date(fields.preferred_date_raw, received),
        )

    raise ExtractionError(
        f"no valid record after {max_attempts} attempts: {last_reason or summarise(last_error)}"
    )


def _build_record(content: str, received: date) -> Record:
    fields = ExtractedFields.model_validate_json(content)
    return Record(
        **fields.model_dump(),
        preferred_date=resolve_date(fields.preferred_date_raw, received),
    )


def _retry_delay(error: RateLimitError, attempt: int) -> float:
    header = getattr(getattr(error, "response", None), "headers", {}) or {}
    raw = header.get("retry-after")
    if raw:
        try:
            return min(float(raw) + 1.0, 120.0)
        except ValueError:
            pass
    return min(10.0 * (2**attempt), 120.0)


def _short(error: Exception, limit: int = 120) -> str:
    text = " ".join(str(error).split())
    return text if len(text) <= limit else text[: limit - 1] + "\u2026"


def summarise(error: Optional[ValidationError]) -> str:
    if error is None:
        return "unknown error"
    return "; ".join(
        f"{'.'.join(str(part) for part in item['loc']) or 'record'}: {item['msg']}"
        for item in error.errors()
    )
