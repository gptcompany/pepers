"""Registro della scrematura: JSONL versionato nel repo, solo in coda, con prove e versioni."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest
from pydantic import ValidationError

from services.scrematura.models import Decision, Outcome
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


def _review(paper_id: str = "arxiv:2401.00001") -> Decision:
    return Decision(
        paper_id=paper_id,
        outcome=Outcome.HUMAN_REVIEW,
        reject_codes=(),
        disagreements=(),
        rule_version=RULE_VERSION,
    )


def _digests() -> tuple:
    from services.scrematura.models import ResponseDigest

    return (
        ResponseDigest(extractor="claude", sha256="a" * 64, length=10),
        ResponseDigest(extractor="codex", sha256="b" * 64, length=12),
    )


def test_out_of_schema_entry_is_appended_and_read_back(tmp_path):
    path = tmp_path / "registro.jsonl"
    entry = RegistryEntry(
        extractions=None,
        faults=("codex: blocchi json: 2",),
        responses=_digests(),
        decision=_review(),
        recorded_at=AT,
    )
    append_entry(entry, path)
    assert read_entries(path) == [entry]
    row = json.loads(path.read_text(encoding="utf-8"))
    assert row["extractions"] is None
    assert row["faults"] == ["codex: blocchi json: 2"]
    assert [r["sha256"] for r in row["responses"]] == ["a" * 64, "b" * 64]


def test_entry_from_screening_keeps_faults_and_digests():
    from services.scrematura.extract import Screening
    from services.scrematura.registro import entry_from_screening

    s = Screening(
        decision=_review(),
        extractions=None,
        faults=("claude: x",),
        responses=_digests(),
    )
    entry = entry_from_screening(s, AT)
    assert (entry.extractions, entry.faults, entry.responses) == (
        None,
        ("claude: x",),
        _digests(),
    )
    assert entry.decision == s.decision
    assert entry.recorded_at == AT


@pytest.mark.parametrize(
    "fields",
    [
        {"extractions": None, "responses": "digests"},  # fuori schema senza il motivo
        {"extractions": None, "faults": ("codex: x",)},  # senza impronta della risposta
        {"faults": ("codex: x",), "responses": "digests"},  # motivo con due estrazioni
    ],
)
def test_out_of_schema_needs_faults_and_digests_without_extractions(fields):
    a, b = extraction("claude"), extraction("codex")
    data = {"extractions": (a, b), "decision": _review(), "recorded_at": AT}
    data.update(fields)
    if "responses" in data:
        data["responses"] = _digests()
    with pytest.raises(ValidationError):
        RegistryEntry(**data)


@pytest.mark.parametrize("outcome", [Outcome.PASS, Outcome.REJECT])
def test_out_of_schema_is_only_human_review(outcome):
    decision = _review().model_copy(update={"outcome": outcome})
    with pytest.raises(ValidationError):
        RegistryEntry(
            extractions=None,
            faults=("codex: x",),
            responses=_digests(),
            decision=decision,
            recorded_at=AT,
        )


@pytest.mark.parametrize(
    ("sha", "length"), [("A" * 64, 1), ("a" * 63, 1), ("a" * 64, 0)]
)
def test_response_digest_is_strict(sha, length):
    from services.scrematura.models import ResponseDigest

    with pytest.raises(ValidationError):
        ResponseDigest(extractor="codex", sha256=sha, length=length)
