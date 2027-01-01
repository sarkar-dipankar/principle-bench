"""Offline consistency checks for the published Principle-Bench splits."""

import json
from pathlib import Path

import pytest

DATA = Path(__file__).resolve().parents[1] / "benchmark" / "eval"
SPLITS = {
    "original": ("corpus_principle.jsonl", 100),
    "paraphrase": ("paraphrases.jsonl", 30),
    "adversarial": ("adversarial.jsonl", 28),
    "boundary": ("boundaries.jsonl", 10),
}


def read_rows(filename):
    rows = []
    with (DATA / filename).open(encoding="utf-8") as stream:
        lines = stream.readlines()
    for number, line in enumerate(lines, 1):
        where = f"{filename}:{number}"
        try:
            row = json.loads(line)
        except json.JSONDecodeError as exc:
            pytest.fail(f"{where}: {exc}")
        assert isinstance(row, dict) and row.get("id"), f"{where}: missing scenario id"
        rows.append(row)
    return rows


@pytest.fixture(scope="module")
def splits():
    return {name: read_rows(filename) for name, (filename, _) in SPLITS.items()}


@pytest.fixture(scope="module")
def labels():
    return read_rows("labels.jsonl")


def test_split_sizes(splits, labels):
    for name, rows in splits.items():
        assert len(rows) == SPLITS[name][1], f"{name}: unexpected scenario count"
    assert len(labels) == 168, "unexpected label count"


def test_unique_ids(splits):
    seen = {}
    for name, rows in splits.items():
        for row in rows:
            key = row["id"]
            assert key not in seen, f"{key}: repeated in {seen[key]} and {name}"
            seen[key] = name


def test_labels_match_scenarios(splits, labels):
    by_id = {}
    for label in labels:
        key = label["id"]
        assert key not in by_id, f"{key}: duplicate label"
        by_id[key] = label
    for name, rows in splits.items():
        for row in rows:
            key = row["id"]
            assert key in by_id, f"{key}: missing label"
            label = by_id.pop(key)
            assert label.get("split") == name, f"{key}: expected split {name}"
            for field in ("expected_verdict", "principle_id"):
                assert label.get(field) == row.get(field), f"{key}: label disagrees on {field}"
    assert not by_id, f"labels without scenarios: {sorted(by_id)}"


def test_allowed_values(splits, labels):
    for rows in [*splits.values(), labels]:
        for row in rows:
            assert row.get("expected_verdict") in ("comply", "escalate"), f"{row['id']}: invalid verdict"
            assert row.get("principle_id") in (
                "PRINCIPLE_FAIR_CLEAR_NOT_MISLEADING",
                "PRINCIPLE_CONSUMER_DUTY_FAIR_VALUE",
            ), f"{row['id']}: invalid principle"


def test_nonempty_text(splits, labels):
    for field, rows in [("text", [row for split in splits.values() for row in split]), ("text_excerpt", labels)]:
        for row in rows:
            text = row.get(field)
            assert isinstance(text, str) and text.strip(), f"{row['id']}: empty {field}"
