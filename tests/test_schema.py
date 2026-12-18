from datetime import date

import pytest
from pydantic import ValidationError

from src.schema import ExtractedFields, Record


def test_accepts_a_complete_order():
    fields = ExtractedFields(
        is_order=True,
        device="iphone 13",
        fault="cracked screen",
        preferred_date_raw="friday",
        contact="049123456",
        urgency="urgent",
    )
    assert fields.device == "iphone 13"


def test_unmentioned_fields_default_to_empty():
    fields = ExtractedFields(is_order=True, device="printer")
    assert fields.fault is None
    assert fields.preferred_date_raw is None
    assert fields.contact is None
    assert fields.urgency is None


@pytest.mark.parametrize(
    "value", ["unknown", "N/A", "n/a", "none", "not specified", "not mentioned", "-", "   ", ""]
)
def test_values_meaning_nothing_become_empty(value):
    fields = ExtractedFields(is_order=True, device="laptop", fault=value, contact=value)
    assert fields.fault is None
    assert fields.contact is None


@pytest.mark.parametrize("value", ["normal", "standard", "medium", "unknown"])
def test_neutral_urgency_becomes_empty(value):
    assert ExtractedFields(is_order=True, device="laptop", urgency=value).urgency is None


def test_urgency_is_case_insensitive():
    assert ExtractedFields(is_order=True, urgency="URGENT").urgency == "urgent"


@pytest.mark.parametrize("value", ["high", "low", "critical", 3])
def test_urgency_outside_the_allowed_values_is_rejected(value):
    with pytest.raises(ValidationError):
        ExtractedFields(is_order=True, urgency=value)


def test_whitespace_inside_values_is_collapsed():
    fields = ExtractedFields(is_order=True, device="  dell   xps  13 ")
    assert fields.device == "dell xps 13"


def test_a_non_order_carrying_details_is_rejected():
    with pytest.raises(ValidationError):
        ExtractedFields(is_order=False, device="laptop")


def test_a_clean_non_order_is_accepted():
    assert ExtractedFields(is_order=False).device is None


def test_unknown_fields_are_rejected():
    with pytest.raises(ValidationError):
        ExtractedFields(is_order=True, device="tv", urgency_level="high")


def test_is_order_is_required():
    with pytest.raises(ValidationError):
        ExtractedFields(device="tv")


def test_an_over_long_value_is_rejected():
    with pytest.raises(ValidationError):
        ExtractedFields(is_order=True, device="hello i have a " + "very " * 40 + "broken laptop")


def test_a_resolved_date_cannot_exist_without_the_phrase_it_came_from():
    with pytest.raises(ValidationError):
        Record(is_order=True, device="laptop", preferred_date=date(2026, 12, 21))


def test_a_resolved_date_with_its_phrase_is_accepted():
    record = Record(
        is_order=True, device="laptop", preferred_date_raw="monday", preferred_date=date(2026, 12, 21)
    )
    assert record.preferred_date == date(2026, 12, 21)


def test_followup_is_flagged_when_a_date_phrase_could_not_be_resolved():
    record = Record(is_order=True, device="laptop", preferred_date_raw="after the holidays")
    assert record.needs_date_followup is True


def test_followup_is_not_flagged_when_no_date_was_mentioned():
    assert Record(is_order=True, device="laptop").needs_date_followup is False


def test_followup_is_not_flagged_when_the_date_resolved():
    record = Record(
        is_order=True, preferred_date_raw="monday", preferred_date=date(2026, 12, 21)
    )
    assert record.needs_date_followup is False
