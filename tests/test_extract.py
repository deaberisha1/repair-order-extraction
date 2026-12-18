import json
from datetime import date
from types import SimpleNamespace

import httpx
import pytest
from groq import BadRequestError

from src.cache import ResponseCache
from src.extract import ExtractionError, extract_record, strict_schema

RECEIVED = date(2026, 12, 17)

COMPLETE = json.dumps(
    {
        "is_order": True,
        "device": "iphone 13",
        "fault": "cracked screen",
        "preferred_date_raw": "friday",
        "contact": "049123456",
        "urgency": None,
    }
)

CONTRADICTORY = json.dumps(
    {
        "is_order": False,
        "device": "laptop",
        "fault": None,
        "preferred_date_raw": None,
        "contact": None,
        "urgency": None,
    }
)


class FakeClient:
    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = 0
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, **kwargs):
        self.calls += 1
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=reply))])


def rejection():
    request = httpx.Request("POST", "https://api.groq.com/openai/v1/chat/completions")
    response = httpx.Response(400, request=request, json={"error": {"message": "Failed to validate JSON."}})
    return BadRequestError("Failed to validate JSON.", response=response, body=None)


def test_schema_sent_to_the_provider_is_strict():
    schema = strict_schema()
    assert schema["required"] == list(schema["properties"])
    assert schema["additionalProperties"] is False
    assert all("default" not in prop for prop in schema["properties"].values())


def test_a_valid_reply_becomes_a_record_with_the_date_resolved():
    record = extract_record("...", RECEIVED, client=FakeClient([COMPLETE]), model="fake")
    assert record.device == "iphone 13"
    assert record.preferred_date == date(2026, 12, 18)


def test_an_unresolvable_phrase_is_kept_but_not_turned_into_a_date():
    reply = json.dumps(
        {
            "is_order": True,
            "device": "pixel 7",
            "fault": "green line",
            "preferred_date_raw": "sometime after the holidays",
            "contact": None,
            "urgency": "flexible",
        }
    )
    record = extract_record("...", RECEIVED, client=FakeClient([reply]), model="fake")
    assert record.preferred_date_raw == "sometime after the holidays"
    assert record.preferred_date is None
    assert record.needs_date_followup is True


def test_a_contradictory_reply_is_retried_and_can_recover():
    client = FakeClient([CONTRADICTORY, COMPLETE])
    record = extract_record("...", RECEIVED, client=client, model="fake")
    assert client.calls == 2
    assert record.device == "iphone 13"


def test_repeated_invalid_replies_raise_rather_than_return_a_bad_record():
    client = FakeClient([CONTRADICTORY, CONTRADICTORY])
    with pytest.raises(ExtractionError):
        extract_record("...", RECEIVED, client=client, model="fake")


def test_a_provider_rejection_falls_back_to_a_non_strict_request():
    client = FakeClient([rejection(), COMPLETE])
    record = extract_record("...", RECEIVED, client=client, model="fake")
    assert client.calls == 2
    assert record.device == "iphone 13"


def test_an_identical_message_is_served_from_the_cache(tmp_path):
    cache = ResponseCache(tmp_path / "responses.json")
    client = FakeClient([COMPLETE])
    extract_record("my iphone broke", RECEIVED, client=client, model="fake", cache=cache)
    extract_record("my iphone broke", RECEIVED, client=client, model="fake", cache=cache)
    assert client.calls == 1


def test_changing_the_model_bypasses_the_cache(tmp_path):
    cache = ResponseCache(tmp_path / "responses.json")
    client = FakeClient([COMPLETE, COMPLETE])
    extract_record("my iphone broke", RECEIVED, client=client, model="one", cache=cache)
    extract_record("my iphone broke", RECEIVED, client=client, model="two", cache=cache)
    assert client.calls == 2
