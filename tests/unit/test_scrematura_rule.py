"""Regola di scrematura: PASS solo con P1-P6 vere e due estrazioni concordi."""

from __future__ import annotations

import pytest
from services.scrematura.models import Outcome, RejectCode
from services.scrematura.rule import RULE_VERSION, decide

from tests.unit._scrematura import PROPS, extraction


def test_all_true_and_concordant_is_pass():
    d = decide(extraction("claude"), extraction("codex"))
    assert d.outcome is Outcome.PASS
    assert d.reject_codes == ()
    assert d.disagreements == ()
    assert d.rule_version == RULE_VERSION


def test_false_by_absence_is_reject_not_human_review():
    d = decide(extraction("claude", false=("p3",)), extraction("codex", false=("p3",)))
    assert d.outcome is Outcome.REJECT
    assert d.reject_codes == (RejectCode.P3,)


def test_p1_and_p2_share_one_code():
    d = decide(
        extraction("claude", false=("p1", "p2", "p6")),
        extraction("codex", false=("p1", "p2", "p6")),
    )
    assert d.outcome is Outcome.REJECT
    assert d.reject_codes == (RejectCode.P1P2, RejectCode.P6)


@pytest.mark.parametrize("prop", PROPS)
def test_one_field_disagreement_is_human_review(prop):
    d = decide(extraction("claude"), extraction("codex", false=(prop,)))
    assert d.outcome is Outcome.HUMAN_REVIEW
    assert d.disagreements == (prop,)
    assert d.reject_codes == ()


def test_different_evidence_with_same_values_is_not_a_disagreement():
    d = decide(extraction("claude", quote="A"), extraction("codex", quote="B"))
    assert d.outcome is Outcome.PASS


def test_same_extractor_twice_is_not_independent():
    with pytest.raises(ValueError):
        decide(extraction("claude"), extraction("claude"))


def test_different_papers_are_not_comparable():
    with pytest.raises(ValueError):
        decide(extraction("claude", paper_id="a"), extraction("codex", paper_id="b"))
