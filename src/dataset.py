from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

from src.dates import resolve_date

DEFAULT_DATASET = Path("data/dataset.jsonl")


@dataclass(frozen=True)
class Example:
    row_id: str
    received: date
    message: str
    expected: dict[str, Any]


def load_examples(path: Path = DEFAULT_DATASET) -> list[Example]:
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"dataset not found at {path}")

    examples: list[Example] = []
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        line = line.strip()
        if not line:
            continue
        try:
            raw = json.loads(line)
        except json.JSONDecodeError as error:
            raise ValueError(f"{path} line {number} is not valid JSON: {error}") from error

        received = date.fromisoformat(raw["received_date"])
        expected = dict(raw["expected"])
        expected["preferred_date"] = resolve_date(expected.get("preferred_date_raw"), received)
        examples.append(Example(raw["id"], received, raw["message"], expected))

    return examples
