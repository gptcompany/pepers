"""Due estrazioni indipendenti P1-P6 (Claude e Codex) e decisione con la regola.

L'LLM estrae soltanto; paper, estrattore e versione del prompt li mette il codice. Una
risposta fuori schema, o con una citazione assente dal testo, va in revisione umana, mai
in PASS né in SCARTO. Un errore della CLI si propaga senza decisione (Fabbrica 11/12).
"""

from __future__ import annotations

import hashlib
import logging
import re
import time
from dataclasses import dataclass

from pydantic import ValidationError

from services.scrematura.models import (
    Decision,
    Extraction,
    Outcome,
    PropertyFinding,
    StrictModel,
)
from services.scrematura.prompt import PROMPT_VERSION, build_prompt
from services.scrematura.rule import PROPERTIES, RULE_VERSION, decide
from shared.llm import call_claude_cli, call_codex_cli

logger = logging.getLogger(__name__)

_SPACES = re.compile(r"\s+")


class ExtractedProperties(StrictModel):
    """Risposta attesa dall'LLM: le sei proprietà e nessun altro campo."""

    p1: PropertyFinding
    p2: PropertyFinding
    p3: PropertyFinding
    p4: PropertyFinding
    p5: PropertyFinding
    p6: PropertyFinding


class OutOfSchema(ValueError):
    pass


@dataclass(frozen=True)
class Screening:
    decision: Decision
    extractions: tuple[Extraction, Extraction] | None  # None se una è fuori schema
    faults: tuple[str, ...]


def _spaces(s: str) -> str:
    # Solo gli spazi bianchi: maiuscole, punteggiatura e caratteri restano come sono.
    return _SPACES.sub(" ", s)


def _parse(raw: str, text: str) -> ExtractedProperties:
    try:
        props = ExtractedProperties.model_validate_json(raw)
    except ValidationError as exc:
        first = exc.errors()[0]
        where = ".".join(str(x) for x in first["loc"]) or "radice"
        raise OutOfSchema(f"schema {first['type']} in {where}") from exc
    body = _spaces(text)
    for p in PROPERTIES:
        ev = getattr(props, p).evidence
        if ev is not None and (not ev.quote.strip() or _spaces(ev.quote) not in body):
            raise OutOfSchema(f"{p} citazione assente dal testo")
    return props


def _call(extractor: str, call, paper_id: str, prompt: str) -> str:
    start = time.monotonic()
    try:
        raw = call(prompt)
        if not raw.strip():
            raise RuntimeError(f"{extractor}: risposta vuota")
    except Exception as exc:
        logger.error(
            "scrematura paper=%s estrattore=%s errore CLI: %r", paper_id, extractor, exc
        )
        raise
    logger.info(
        "scrematura paper=%s estrattore=%s prompt=%s durata=%.1fs len=%d sha256=%s",
        paper_id,
        extractor,
        PROMPT_VERSION,
        time.monotonic() - start,
        len(raw),
        hashlib.sha256(raw.encode()).hexdigest(),
    )
    return raw


def screen(paper_id: str, text: str) -> Screening:
    prompt = build_prompt(paper_id, text)
    # Stesso prompt, chiamate separate: nessuna estrazione vede l'altra.
    raws = [
        (name, _call(name, call, paper_id, prompt))
        for name, call in (("claude", call_claude_cli), ("codex", call_codex_cli))
    ]
    extractions: list[Extraction] = []
    faults: list[str] = []
    for name, raw in raws:
        try:
            props = _parse(raw, text)
        except OutOfSchema as exc:
            faults.append(f"{name}: {exc}")
            continue
        found = {p: getattr(props, p) for p in PROPERTIES}
        extractions.append(
            Extraction(
                paper_id=paper_id,
                extractor=name,
                prompt_version=PROMPT_VERSION,
                **found,
            )
        )
    if faults:
        # TODO: il fuori schema entra nel registro quando screen() sarà collegata alla
        # pipeline; oggi resta solo nel log e in Screening.faults (Fabbrica 11/12).
        logger.warning(
            "scrematura paper=%s esito=%s fuori_schema=%s prompt=%s",
            paper_id,
            Outcome.HUMAN_REVIEW.value,
            faults,
            PROMPT_VERSION,
        )
        decision = Decision(
            paper_id=paper_id,
            outcome=Outcome.HUMAN_REVIEW,
            reject_codes=(),
            disagreements=(),
            rule_version=RULE_VERSION,
        )
        return Screening(decision, None, tuple(faults))
    a, b = extractions
    return Screening(decide(a, b), (a, b), ())
