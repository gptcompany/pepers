"""Registro della scrematura: JSONL versionato nel repo, solo in coda, con prove e versioni."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest
from pydantic import ValidationError

from services.scrematura.registro import (
    REGISTRY_PATH,
    RegistryEntry,
    append_entry,
    read_entries,
)
from services.scrematura.rule import RULE_VERSION, decide
from tests.unit._scrematura import extraction

AT = datetime(2026, 12, 11, 12, 0, tzinfo=UTC)


def _entry(paper_id: str = "arxiv:2401.00001") -> RegistryEntry:
    a = extraction("claude", paper_id=paper_id)
    b = extraction("codex", paper_id=paper_id, false=("p5",))
    return RegistryEntry(extractions=(a, b), decision=decide(a, b), recorded_at=AT)


def test_registry_lives_in_the_repo():
    root = Path(__file__).resolve().parents[2]
    assert root / "data" / "scrematura" / "registro.jsonl" == REGISTRY_PATH
    assert REGISTRY_PATH.is_file()


def test_append_and_read_round_trip_with_both_proofs(tmp_path):
    path = tmp_path / "registro.jsonl"
    first, second = _entry("a"), _entry("b")
    append_entry(first, path)
    append_entry(second, path)
    assert read_entries(path) == [first, second]
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    assert len(rows) == 2
    assert rows[0]["decision"]["rule_version"] == RULE_VERSION
    assert [x["prompt_version"] for x in rows[0]["extractions"]] == ["test", "test"]
    assert rows[0]["extractions"][0]["p5"]["evidence"]["quote"] == "citazione"
    assert rows[0]["extractions"][1]["p5"]["searched_in"]["terms"] == ["costi"]


def test_append_never_rewrites_existing_lines(tmp_path):
    path = tmp_path / "registro.jsonl"
    append_entry(_entry("a"), path)
    before = path.read_bytes()
    append_entry(_entry("b"), path)
    assert path.read_bytes().startswith(before)


def test_decision_must_belong_to_the_same_paper():
    a, b = extraction("claude"), extraction("codex")
    other = decide(
        extraction("claude", paper_id="x"), extraction("codex", paper_id="x")
    )
    with pytest.raises(ValidationError):
        RegistryEntry(extractions=(a, b), decision=other, recorded_at=AT)


def test_naive_timestamp_is_refused():
    a, b = extraction("claude"), extraction("codex")
    with pytest.raises(ValidationError):
        RegistryEntry(
            extractions=(a, b),
            decision=decide(a, b),
            recorded_at=AT.replace(tzinfo=None),
        )
