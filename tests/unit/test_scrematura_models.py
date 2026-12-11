"""Schema stretto della scrematura: vero solo con prova, falso con prova o «cercato in»."""

from __future__ import annotations

import json

import pytest
from pydantic import ValidationError
from services.scrematura.models import (
    Evidence,
    Extraction,
    PropertyFinding,
    RejectCode,
    SearchTrace,
)

from tests.unit._scrematura import extraction


def test_true_without_evidence_is_invalid():
    with pytest.raises(ValidationError):
        PropertyFinding(value=True)


def test_true_with_only_search_trace_is_invalid():
    with pytest.raises(ValidationError):
        PropertyFinding(
            value=True, searched_in=SearchTrace(sections=["sez. 1"], terms=["x"])
        )


def test_false_without_evidence_or_search_trace_is_invalid():
    with pytest.raises(ValidationError):
        PropertyFinding(value=False)


def test_false_by_absence_carries_search_trace():
    f = PropertyFinding(
        value=False, searched_in=SearchTrace(sections=["sez. 4"], terms=["fee"])
    )
    assert f.searched_in.sections == ["sez. 4"]


def test_false_contradicted_by_text_carries_evidence():
    f = PropertyFinding(
        value=False, evidence=Evidence(quote="costi ignorati", location="sez. 5")
    )
    assert f.evidence.location == "sez. 5"


@pytest.mark.parametrize(
    "sections,terms", [([], ["fee"]), (["sez. 1"], []), ([""], ["fee"])]
)
def test_search_trace_needs_sections_and_terms(sections, terms):
    with pytest.raises(ValidationError):
        SearchTrace(sections=sections, terms=terms)


@pytest.mark.parametrize("quote,location", [("", "sez. 1"), ("testo", "")])
def test_evidence_needs_quote_and_location(quote, location):
    with pytest.raises(ValidationError):
        Evidence(quote=quote, location=location)


def test_value_is_strict_bool():
    with pytest.raises(ValidationError):
        PropertyFinding(
            value="true", evidence=Evidence(quote="testo", location="sez. 1")
        )


def test_extractor_is_claude_or_codex():
    with pytest.raises(ValidationError):
        extraction(extractor="gemini")


def test_extra_fields_are_forbidden():
    data = extraction().model_dump(mode="json")
    Extraction.model_validate_json(json.dumps(data))
    data["backtest_sharpe"] = 3.1
    with pytest.raises(ValidationError, match="backtest_sharpe"):
        Extraction.model_validate_json(json.dumps(data))


def test_reject_codes_are_a_closed_list():
    assert [c.name for c in RejectCode] == ["P1P2", "P3", "P4", "P5", "P6"]
