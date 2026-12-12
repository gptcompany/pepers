"""Due estrazioni indipendenti P1-P6 (Claude e Codex) e decisione con la regola.

L'LLM estrae soltanto; paper, estrattore e versione del prompt li mette il codice. Una
risposta fuori schema, o con una citazione assente dal testo, va in revisione umana, mai
in PASS né in SCARTO. Un errore della CLI si propaga senza decisione (Fabbrica 11/12).
Un JSON dentro un solo blocco di codice si legge; zero o più blocchi sono fuori schema.
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
import time
from dataclasses import dataclass

from markdown_it import MarkdownIt
from pydantic import ValidationError

from services.scrematura.models import (
    Decision,
    Extraction,
    Outcome,
    PropertyFinding,
    ResponseDigest,
    StrictModel,
)
from services.scrematura.prompt import PROMPT_VERSION, build_prompt
from services.scrematura.rule import PROPERTIES, RULE_VERSION, decide
from shared.llm import call_claude_cli, call_codex_cli

logger = logging.getLogger(__name__)

_SPACES = re.compile(r"\s+")
_MARKDOWN = MarkdownIt()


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
    responses: tuple[ResponseDigest, ...] = ()


def _spaces(s: str) -> str:
    # Solo gli spazi bianchi: maiuscole, punteggiatura e caratteri restano come sono.
    return _SPACES.sub(" ", s)


def _fenced_json(raw: str) -> str:
    """L'unico blocco ```json (o senza lingua) di una risposta con testo intorno."""
    blocks = [
        t.content
        for t in _MARKDOWN.parse(raw)
        if t.type == "fence" and t.info.strip().lower() in ("", "json")
    ]
    if len(blocks) != 1:  # assente o ambiguo: fallisce chiuso
        raise OutOfSchema(f"blocchi json: {len(blocks)}")
    return blocks[0]


def _parse(raw: str, text: str) -> ExtractedProperties:
    try:
        json.loads(raw)
    except json.JSONDecodeError:
        raw = _fenced_json(raw)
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


def _call(
    extractor: str, call, paper_id: str, prompt: str
) -> tuple[str, ResponseDigest]:
    start = time.monotonic()
    try:
        raw = call(prompt, "")  # il prompt porta già le istruzioni: nessun system
        if not raw.strip():
            raise RuntimeError(f"{extractor}: risposta vuota")
    except Exception as exc:
        logger.error(
            "scrematura paper=%s estrattore=%s errore CLI: %r", paper_id, extractor, exc
        )
        raise
    digest = ResponseDigest(
        extractor=extractor,
        sha256=hashlib.sha256(raw.encode()).hexdigest(),
        length=len(raw),
    )
    logger.info(
        "scrematura paper=%s estrattore=%s prompt=%s durata=%.1fs len=%d sha256=%s",
        paper_id,
        extractor,
        PROMPT_VERSION,
        time.monotonic() - start,
        digest.length,
        digest.sha256,
    )
    return raw, digest


def screen(paper_id: str, text: str) -> Screening:
    prompt = build_prompt(paper_id, text)
    # Stesso prompt, chiamate separate: nessuna estrazione vede l'altra.
    calls = [
        (name, *_call(name, call, paper_id, prompt))
        for name, call in (("claude", call_claude_cli), ("codex", call_codex_cli))
    ]
    responses = tuple(digest for _, _, digest in calls)
    extractions: list[Extraction] = []
    faults: list[str] = []
    for name, raw, _ in calls:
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
        return Screening(decision, None, tuple(faults), responses)
    a, b = extractions
    return Screening(decide(a, b), (a, b), (), responses)
