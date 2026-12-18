from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Optional

import time

from src.cache import DEFAULT_CACHE, ResponseCache
from src.dataset import DEFAULT_DATASET, load_examples
from groq import APIError, AuthenticationError

from src.extract import ExtractionError, build_client, extract_record, resolve_model_name
from src.schema import Record
from src.score import format_report, score


def parse_args(argv: Optional[list[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="python -m src.cli",
        description="Extract records from the message dataset and score them per field.",
    )
    parser.add_argument("--dataset", type=Path, default=DEFAULT_DATASET)
    parser.add_argument("--model", default=None)
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--save", type=Path, default=None)
    parser.add_argument("--no-cache", action="store_true")
    parser.add_argument("--delay", type=float, default=2.0)
    return parser.parse_args(argv)


def run(argv: Optional[list[str]] = None) -> int:
    args = parse_args(argv)
    examples = load_examples(args.dataset)
    if args.limit:
        examples = examples[: args.limit]

    model = resolve_model_name(args.model)
    client = build_client()
    cache = ResponseCache(DEFAULT_CACHE, enabled=not args.no_cache)

    results: list[tuple] = []
    for position, example in enumerate(examples, start=1):
        print(f"\r  extracting {position}/{len(examples)}", end="", file=sys.stderr, flush=True)
        try:
            before = len(cache)
            record = extract_record(
                example.message, example.received, client=client, model=model, cache=cache
            )
            results.append((example, record, None))
            if args.delay and len(cache) != before:
                time.sleep(args.delay)
        except AuthenticationError:
            raise
        except (ExtractionError, APIError) as error:
            results.append((example, None, " ".join(str(error).split())[:120]))
    print("\r" + " " * 40 + "\r", end="", file=sys.stderr)

    report = score(results)
    print(format_report(report, model, str(args.dataset)))

    if args.save:
        write_predictions(args.save, results)
        print(f"\npredictions written to {args.save}")

    return 0


def write_predictions(path: Path, results: list[tuple]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        for example, record, error in results:
            payload = {
                "id": example.row_id,
                "received_date": example.received.isoformat(),
                "message": example.message,
                "expected": _serialise(example.expected),
                "predicted": _serialise(record.model_dump()) if record else None,
                "error": error,
            }
            handle.write(json.dumps(payload, ensure_ascii=False) + "\n")


def _serialise(values: dict) -> dict:
    return {key: (value.isoformat() if hasattr(value, "isoformat") else value) for key, value in values.items()}


if __name__ == "__main__":
    raise SystemExit(run())
