from __future__ import annotations

from datetime import date
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

Urgency = Literal["urgent", "flexible"]

TEXT_FIELDS = ("device", "fault", "preferred_date_raw", "contact")
DETAIL_FIELDS = TEXT_FIELDS + ("urgency",)

NULL_LIKE = frozenset(
    {
        "",
        "-",
        "--",
        "?",
        "n/a",
        "na",
        "none",
        "null",
        "nil",
        "unknown",
        "unspecified",
        "not specified",
        "not mentioned",
        "not provided",
        "not given",
        "not stated",
        "no date",
        "no device",
        "no fault",
        "no contact",
    }
)

URGENCY_NULL_LIKE = NULL_LIKE | {"normal", "standard", "medium", "regular", "default"}


class ExtractedFields(BaseModel):
    model_config = ConfigDict(extra="forbid")

    is_order: bool
    device: Optional[str] = Field(default=None, max_length=80)
    fault: Optional[str] = Field(default=None, max_length=300)
    preferred_date_raw: Optional[str] = Field(default=None, max_length=120)
    contact: Optional[str] = Field(default=None, max_length=120)
    urgency: Optional[Urgency] = None

    @field_validator(*TEXT_FIELDS, mode="before")
    @classmethod
    def null_like_to_none(cls, value: object) -> object:
        if not isinstance(value, str):
            return value
        cleaned = " ".join(value.split())
        if cleaned.casefold() in NULL_LIKE:
            return None
        return cleaned

    @field_validator("urgency", mode="before")
    @classmethod
    def normalise_urgency(cls, value: object) -> object:
        if not isinstance(value, str):
            return value
        cleaned = " ".join(value.split()).casefold()
        if cleaned in URGENCY_NULL_LIKE:
            return None
        return cleaned

    @model_validator(mode="after")
    def non_order_carries_no_details(self):
        if self.is_order:
            return self
        filled = [name for name in DETAIL_FIELDS if getattr(self, name) is not None]
        if filled:
            raise ValueError(
                "is_order is false but these fields are filled: " + ", ".join(filled)
            )
        return self


class Record(ExtractedFields):
    preferred_date: Optional[date] = None

    @model_validator(mode="after")
    def resolved_date_needs_a_source_phrase(self):
        if self.preferred_date is not None and self.preferred_date_raw is None:
            raise ValueError("preferred_date is set but preferred_date_raw is empty")
        return self

    @property
    def needs_date_followup(self) -> bool:
        return self.preferred_date_raw is not None and self.preferred_date is None
