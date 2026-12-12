"""Estrazione P1-P6 con due LLM simulati: prompt versionato, fuori schema in revisione umana."""

from __future__ import annotations

import hashlib
import json

import pytest

from services.scrematura import extract
from services.scrematura.extract import ExtractedProperties, screen
from services.scrematura.models import Outcome, RejectCode
from services.scrematura.prompt import PROMPT_VERSION, RESPONSE_EXAMPLE, build_prompt
from services.scrematura.rule import RULE_VERSION
from tests.unit._scrematura import PROPS

PAPER = "arxiv:2401.00001"
TEXT = "Sezione 2.\n  Il  modello stima\nP(effetto | causa)  online.\nSezione 3. Nessun costo."
QUOTE = "Il modello stima P(effetto | causa) online."  # spazi diversi dal testo
# Caratterizzazione: cambiare il prompt richiede una nuova versione e il suo hash qui.
PROMPT_SHA256 = {
    "scrematura-1": "51f858f5ca67fbee99abd278da88036fa492e3d54fcbbbd98886d57bf6e7fa2d"
}
FALSE = {"value": False, "searched_in": {"sections": ["sez. 3"], "terms": ["costi"]}}


def _true(quote: str = QUOTE) -> dict:
    return {"value": True, "evidence": {"quote": quote, "location": "sez. 2"}}


def _answer(false: tuple[str, ...] = (), drop: str = "", **override) -> str:
    data = {p: FALSE if p in false else _true() for p in PROPS if p != drop}
    data.update(override)
    return json.dumps(data)


def _llm(monkeypatch, claude, codex) -> dict[str, str]:
    prompts: dict[str, str] = {}

    def fake(name, answer):
        def call(prompt, *args, **kwargs):
            prompts[name] = prompt
            if isinstance(answer, Exception):
                raise answer
            return answer

        return call

    monkeypatch.setattr(extract, "call_claude_cli", fake("claude", claude))
    monkeypatch.setattr(extract, "call_codex_cli", fake("codex", codex))
    return prompts


def test_concordant_all_true_is_pass(monkeypatch):
    _llm(monkeypatch, _answer(), _answer())
    s = screen(PAPER, TEXT)
    assert s.decision.outcome is Outcome.PASS
    assert s.faults == ()
    assert [e.extractor for e in s.extractions] == ["claude", "codex"]
    assert {(e.paper_id, e.prompt_version) for e in s.extractions} == {
        (PAPER, PROMPT_VERSION)
    }


def test_concordant_false_is_reject_with_code(monkeypatch):
    _llm(monkeypatch, _answer(false=("p3",)), _answer(false=("p3",)))
    s = screen(PAPER, TEXT)
    assert s.decision.outcome is Outcome.REJECT
    assert s.decision.reject_codes == (RejectCode.P3,)


def test_one_field_differs_is_human_review(monkeypatch):
    _llm(monkeypatch, _answer(), _answer(false=("p5",)))
    s = screen(PAPER, TEXT)
    assert s.decision.outcome is Outcome.HUMAN_REVIEW
    assert s.decision.disagreements == ("p5",)
    assert s.extractions is not None


@pytest.mark.parametrize(
    "bad",
    [
        "non è json",
        _answer(drop="p6"),
        _answer(paper_id=PAPER),  # l'LLM non sceglie paper, estrattore o versione
        _answer(p2={"value": True}),  # vero senza prova
        _answer(p1={"value": "true", "evidence": _true()["evidence"]}),
        _answer(p1=_true("citazione inventata")),
        _answer(p1=_true(QUOTE.lower())),  # si normalizzano solo gli spazi
        _answer(p1=_true("   ")),
        _answer(p3={"value": False, "evidence": {"quote": "falsa", "location": "x"}}),
    ],
)
def test_out_of_schema_is_human_review_never_pass(monkeypatch, bad):
    _llm(monkeypatch, _answer(), bad)
    s = screen(PAPER, TEXT)
    assert s.decision.outcome is Outcome.HUMAN_REVIEW
    assert s.decision.paper_id == PAPER
    assert s.decision.rule_version == RULE_VERSION
    assert s.decision.reject_codes == ()
    assert s.extractions is None
    assert len(s.faults) == 1
    assert s.faults[0].startswith("codex")


def test_both_out_of_schema_lists_both_faults(monkeypatch):
    _llm(monkeypatch, "x", "y")
    s = screen(PAPER, TEXT)
    assert s.decision.outcome is Outcome.HUMAN_REVIEW
    assert [f.split(":")[0] for f in s.faults] == ["claude", "codex"]


@pytest.mark.parametrize(
    ("claude", "codex", "failing"),
    [
        (RuntimeError("claude_cli exit 1: boom"), _answer(), "claude"),
        (_answer(), TimeoutError("codex_cli timeout"), "codex"),
        (_answer(), "", "codex"),  # risposta vuota
    ],
)
def test_cli_error_propagates_without_decision(
    monkeypatch, caplog, claude, codex, failing
):
    _llm(monkeypatch, claude, codex)
    with pytest.raises((RuntimeError, TimeoutError)):
        screen(PAPER, TEXT)
    errors = [r.getMessage() for r in caplog.records if r.levelname == "ERROR"]
    assert any(PAPER in m and failing in m for m in errors)


def test_both_llms_get_the_same_prompt_built_from_the_paper(monkeypatch):
    prompts = _llm(monkeypatch, _answer(), _answer())
    screen(PAPER, TEXT)
    assert prompts["claude"] == prompts["codex"] == build_prompt(PAPER, TEXT)
    assert TEXT in prompts["claude"]


def test_prompt_lists_six_properties_and_available_data():
    prompt = build_prompt(PAPER, TEXT)
    assert all(f"{p}:" in prompt for p in PROPS)
    for source in (
        "Hyperliquid",
        "ccxt",
        "liquidazioni",
        "DVOL",
        "Deribit",
        "spongebb",
    ):
        assert source in prompt
    assert "backtest" in prompt


def test_prompt_hash_is_bound_to_version():
    built = build_prompt("arxiv:0000.00000", "testo")
    assert hashlib.sha256(built.encode()).hexdigest() == PROMPT_SHA256[PROMPT_VERSION]


def test_response_example_matches_schema():
    ExtractedProperties.model_validate_json(json.dumps(RESPONSE_EXAMPLE))


def _sha(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()


def _fenced(*blocks: str, info: str = "json") -> str:
    body = "\n\n".join(f"```{info}\n{b}\n```" for b in blocks)
    return f"Ecco le proprietà estratte.\n\n{body}\n\nFine della risposta."


@pytest.mark.parametrize("info", ["json", "JSON", ""])
def test_single_json_block_with_text_around_is_read(monkeypatch, info):
    _llm(monkeypatch, _answer(), _fenced(_answer(), info=info))
    s = screen(PAPER, TEXT)
    assert s.decision.outcome is Outcome.PASS
    assert s.faults == ()


@pytest.mark.parametrize(
    ("bad", "fault"),
    [
        (_fenced(_answer(), _answer()), "blocchi json: 2"),  # ambiguo: fallisce chiuso
        (_fenced(_answer(), info="python"), "blocchi json: 0"),
        ("Nessun blocco qui.", "blocchi json: 0"),
        (
            _fenced(_answer(p1=_true("citazione inventata"))),
            "p1 citazione assente dal testo",
        ),
        (_fenced(_answer(drop="p6")), "schema missing in p6"),
        (
            _answer(drop="p6"),
            "schema missing in p6",
        ),  # json valido: niente ricerca di blocchi
    ],
)
def test_fenced_answer_out_of_schema_names_the_fault(monkeypatch, bad, fault):
    _llm(monkeypatch, _answer(), bad)
    s = screen(PAPER, TEXT)
    assert s.decision.outcome is Outcome.HUMAN_REVIEW
    assert s.extractions is None
    assert s.faults == (f"codex: {fault}",)


def test_each_response_is_kept_as_hash_and_length(monkeypatch):
    bad = "non è json"
    _llm(monkeypatch, _answer(), bad)
    s = screen(PAPER, TEXT)
    assert [(r.extractor, r.sha256, r.length) for r in s.responses] == [
        ("claude", _sha(_answer()), len(_answer())),
        ("codex", _sha(bad), len(bad)),
    ]


def test_screen_calls_the_cli_wrappers_with_their_real_signature(monkeypatch):
    from unittest.mock import create_autospec

    from shared import llm

    for name in ("call_claude_cli", "call_codex_cli"):
        fake = create_autospec(getattr(llm, name), return_value=_answer())
        monkeypatch.setattr(extract, name, fake)
    assert screen(PAPER, TEXT).decision.outcome is Outcome.PASS
    for name in ("call_claude_cli", "call_codex_cli"):
        getattr(extract, name).assert_called_once()
