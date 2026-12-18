from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Any, Optional

from src.dataset import Example
from src.schema import Record

SCORED_FIELDS = (
    "is_order",
    "device",
    "fault",
    "preferred_date_raw",
    "preferred_date",
    "contact",
    "urgency",
)

ALWAYS_PRESENT = ("is_order",)
RELAXED_FIELDS = ("device", "fault")
RELAXED_THRESHOLD = 0.5
PUNCTUATION = str.maketrans({c: " " for c in ".,;:!?\"'()-"})


def normalise(value: Any) -> Any:
    if value is None or isinstance(value, bool):
        return value
    if isinstance(value, date):
        return value.isoformat()
    return " ".join(str(value).split()).casefold()


def tokens(value: Any) -> set[str]:
    return set(str(value).translate(PUNCTUATION).split())


def relaxed_match(expected: Any, got: Any) -> bool:
    if expected == got:
        return True
    if expected is None or got is None:
        return False
    left, right = tokens(expected), tokens(got)
    if not left or not right:
        return False
    return len(left & right) / len(left | right) >= RELAXED_THRESHOLD


@dataclass
class Mismatch:
    row_id: str
    field_name: str
    expected: Any
    got: Any


@dataclass
class FieldScore:
    name: str
    correct: int = 0
    total: int = 0
    correct_filled: int = 0
    total_filled: int = 0
    relaxed_filled: int = 0

    @property
    def accuracy(self) -> float:
        return self.correct / self.total if self.total else 0.0

    @property
    def accuracy_filled(self) -> Optional[float]:
        if self.name in ALWAYS_PRESENT or not self.total_filled:
            return None
        return self.correct_filled / self.total_filled

    @property
    def accuracy_relaxed(self) -> Optional[float]:
        if self.name not in RELAXED_FIELDS or not self.total_filled:
            return None
        return self.relaxed_filled / self.total_filled


@dataclass
class Report:
    scores: list[FieldScore] = field(default_factory=list)
    mismatches: list[Mismatch] = field(default_factory=list)
    failures: list[tuple[str, str]] = field(default_factory=list)
    exact_records: int = 0
    total: int = 0

    @property
    def exact_accuracy(self) -> float:
        return self.exact_records / self.total if self.total else 0.0


def score(results: list[tuple[Example, Optional[Record], Optional[str]]]) -> Report:
    report = Report(scores=[FieldScore(name) for name in SCORED_FIELDS], total=len(results))
    by_name = {s.name: s for s in report.scores}

    for example, record, error in results:
        if record is None:
            report.failures.append((example.row_id, error or "unknown error"))
            continue

        row_correct = True
        for name in SCORED_FIELDS:
            expected = normalise(example.expected.get(name))
            got = normalise(getattr(record, name))
            hit = expected == got
            tally = by_name[name]
            tally.total += 1
            tally.correct += hit
            if expected is not None:
                tally.total_filled += 1
                tally.correct_filled += hit
                if name in RELAXED_FIELDS:
                    tally.relaxed_filled += relaxed_match(expected, got)
            if not hit:
                row_correct = False
                report.mismatches.append(
                    Mismatch(example.row_id, name, example.expected.get(name), getattr(record, name))
                )
        report.exact_records += row_correct

    return report


def format_report(report: Report, model: str, dataset: str) -> str:
    scored = report.total - len(report.failures)
    lines = [
        f"model:   {model}",
        f"dataset: {dataset} ({report.total} messages)",
        "",
        f"field scores cover the {scored} messages that produced a valid record",
        "",
        f"{'field':<20}{'all rows':>18}{'gold non-empty':>22}{'relaxed':>18}",
    ]
    for tally in report.scores:
        all_rows = f"{tally.correct}/{tally.total}  {tally.accuracy:6.1%}"
        filled = tally.accuracy_filled
        non_empty = (
            "-" if filled is None else f"{tally.correct_filled}/{tally.total_filled}  {filled:6.1%}"
        )
        loose = tally.accuracy_relaxed
        relaxed = (
            "-" if loose is None else f"{tally.relaxed_filled}/{tally.total_filled}  {loose:6.1%}"
        )
        lines.append(f"{tally.name:<20}{all_rows:>18}{non_empty:>22}{relaxed:>18}")

    lines += [
        "",
        f"records fully correct: {report.exact_records}/{report.total}  {report.exact_accuracy:.1%}",
        f"failed extractions:    {len(report.failures)}",
        "",
        "relaxed = token overlap of at least 50%, for the free-text fields only",
    ]

    if report.failures:
        lines.append("")
        lines.append("failures:")
        lines += [f"  {row_id}  {reason}" for row_id, reason in report.failures]

    if report.mismatches:
        lines.append("")
        lines.append("mismatches:")
        for item in report.mismatches:
            lines.append(
                f"  {item.row_id:<5}{item.field_name:<20}"
                f"expected {item.expected!r}  got {item.got!r}"
            )

    return "\n".join(lines)
