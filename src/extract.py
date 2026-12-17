from __future__ import annotations

import os
from datetime import date
from typing import Any, Optional

from dotenv import load_dotenv
from groq import Groq
from pydantic import ValidationError

from src.dates import resolve_date
from src.schema import ExtractedFields, Record

DEFAULT_MODEL = "openai/gpt-oss-20b"

SYSTEM_PROMPT = """You turn a customer's message to a device repair shop into a structured record.

Rules:

- Never invent information. If the message does not state something, use null.
- is_order is true only when the customer is asking for a device to be repaired.
  Price questions, opening-hours questions, thank-you notes and marketing emails
  are not orders. When is_order is false, every other field must be null.
- device: the device as the customer wrote it, including brand and model, with
  "my" removed. If no device is named, null. A phrase such as "a device i have
  at home" does not name a device.
- fault: the problem in short form, in the customer's own words, not a diagnosis.
  Two problems become one comma-separated string. A vague complaint is still a
  fault: "acting weird" is a fault, not null.
- preferred_date_raw: the customer's own words about when they want to come,
  copied exactly. Never convert it to a calendar date and never work out a date
  yourself. Vague phrases such as "next week" or "sometime after the holidays"
  belong here unchanged. "asap" is not a date.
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


def call_model(client: Groq, model: str, messages: list[dict[str, str]]) -> str:
    response = client.chat.completions.create(
        model=model,
        messages=messages,
        temperature=0,
        response_format={
            "type": "json_schema",
            "json_schema": {
                "name": "repair_record",
                "strict": True,
                "schema": strict_schema(),
            },
        },
    )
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
) -> Record:
    client = client or build_client()
    model = resolve_model_name(model)
    messages = build_messages(message)
    last_error: Optional[ValidationError] = None

    for _ in range(max_attempts):
        content = call_model(client, model, messages)
        try:
            fields = ExtractedFields.model_validate_json(content)
        except ValidationError as error:
            last_error = error
            messages = messages + [
                {"role": "assistant", "content": content},
                {"role": "user", "content": RETRY_PROMPT.format(error=summarise(error))},
            ]
            continue
        return Record(
            **fields.model_dump(),
            preferred_date=resolve_date(fields.preferred_date_raw, received),
        )

    raise ExtractionError(
        f"output failed validation after {max_attempts} attempts: {summarise(last_error)}"
    )


def summarise(error: Optional[ValidationError]) -> str:
    if error is None:
        return "unknown error"
    return "; ".join(
        f"{'.'.join(str(part) for part in item['loc']) or 'record'}: {item['msg']}"
        for item in error.errors()
    )
