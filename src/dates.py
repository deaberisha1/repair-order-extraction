from __future__ import annotations

import re
from datetime import date, timedelta
from typing import Optional

WEEKDAYS = {
    "monday": 0,
    "mon": 0,
    "tuesday": 1,
    "tue": 1,
    "tues": 1,
    "wednesday": 2,
    "wed": 2,
    "thursday": 3,
    "thu": 3,
    "thur": 3,
    "thurs": 3,
    "friday": 4,
    "fri": 4,
    "saturday": 5,
    "sat": 5,
    "sunday": 6,
    "sun": 6,
}

MONTHS = {
    "january": 1,
    "jan": 1,
    "february": 2,
    "feb": 2,
    "march": 3,
    "mar": 3,
    "april": 4,
    "apr": 4,
    "may": 5,
    "june": 6,
    "jun": 6,
    "july": 7,
    "jul": 7,
    "august": 8,
    "aug": 8,
    "september": 9,
    "sep": 9,
    "sept": 9,
    "october": 10,
    "oct": 10,
    "november": 11,
    "nov": 11,
    "december": 12,
    "dec": 12,
}

_MONTH_ALTERNATION = "|".join(sorted(MONTHS, key=len, reverse=True))

ISO_PATTERN = re.compile(r"\b(\d{4})-(\d{1,2})-(\d{1,2})\b")
NUMERIC_PATTERN = re.compile(r"\b(\d{1,2})[./](\d{1,2})(?:[./](\d{2,4}))?\b")
DAY_MONTH_PATTERN = re.compile(
    r"\b(\d{1,2})(?:st|nd|rd|th)?\s+(?:of\s+)?(" + _MONTH_ALTERNATION + r")\b"
)
MONTH_DAY_PATTERN = re.compile(
    r"\b(" + _MONTH_ALTERNATION + r")\s+(\d{1,2})(?:st|nd|rd|th)?\b"
)
IN_DAYS_PATTERN = re.compile(r"\bin\s+(\d{1,2})\s+days?\b")
WEEKDAY_PATTERN = re.compile(r"\b(" + "|".join(sorted(WEEKDAYS, key=len, reverse=True)) + r")\b")


def resolve_date(phrase: Optional[str], received: date) -> Optional[date]:
    if phrase is None:
        return None
    text = " ".join(phrase.split()).casefold()
    if not text:
        return None
    for parser in (
        _from_iso,
        _from_numeric,
        _from_month_name,
        _from_day_words,
        _from_in_days,
        _from_weekday,
    ):
        resolved = parser(text, received)
        if resolved is not None:
            return resolved
    return None


def _from_iso(text: str, received: date) -> Optional[date]:
    match = ISO_PATTERN.search(text)
    if match is None:
        return None
    year, month, day = (int(part) for part in match.groups())
    return _safe_date(year, month, day)


def _from_numeric(text: str, received: date) -> Optional[date]:
    match = NUMERIC_PATTERN.search(text)
    if match is None:
        return None
    day, month, year = match.group(1), match.group(2), match.group(3)
    if year is None:
        return _next_matching_year(int(day), int(month), received)
    year_value = int(year)
    if year_value < 100:
        year_value += 2000
    return _safe_date(year_value, int(month), int(day))


def _from_month_name(text: str, received: date) -> Optional[date]:
    match = DAY_MONTH_PATTERN.search(text)
    if match is not None:
        return _next_matching_year(int(match.group(1)), MONTHS[match.group(2)], received)
    match = MONTH_DAY_PATTERN.search(text)
    if match is not None:
        return _next_matching_year(int(match.group(2)), MONTHS[match.group(1)], received)
    return None


def _from_day_words(text: str, received: date) -> Optional[date]:
    if "day after tomorrow" in text:
        return received + timedelta(days=2)
    if re.search(r"\btomorrow\b", text):
        return received + timedelta(days=1)
    if re.search(r"\btoday\b", text):
        return received
    return None


def _from_in_days(text: str, received: date) -> Optional[date]:
    match = IN_DAYS_PATTERN.search(text)
    if match is not None:
        return received + timedelta(days=int(match.group(1)))
    if re.search(r"\bin\s+(a|one)\s+week\b", text):
        return received + timedelta(days=7)
    return None


def _from_weekday(text: str, received: date) -> Optional[date]:
    match = WEEKDAY_PATTERN.search(text)
    if match is None:
        return None
    return _next_weekday(received, WEEKDAYS[match.group(1)])


def _next_weekday(received: date, target: int) -> date:
    ahead = (target - received.weekday()) % 7
    if ahead == 0:
        ahead = 7
    return received + timedelta(days=ahead)


def _next_matching_year(day: int, month: int, received: date) -> Optional[date]:
    for year in (received.year, received.year + 1):
        candidate = _safe_date(year, month, day)
        if candidate is not None and candidate >= received:
            return candidate
    return None


def _safe_date(year: int, month: int, day: int) -> Optional[date]:
    try:
        return date(year, month, day)
    except ValueError:
        return None
