"""Insieme d'oro: etichette dell'operatore ed estrazioni congelate con SHA256SUMS.

Cartella con etichette.json, estrazioni.json (una per prompt_version), SHA256SUMS che
copre entrambi (verificabile con `sha256sum -c`) e misure.json, le misure registrate
che il test di caratterizzazione ricalcola. Classe positiva: PASS; la revisione umana
conta come non-PASS, quindi un PASS etichettato che la regola non dà è un falso negativo.
"""

from __future__ import annotations

import hashlib
import logging
from dataclasses import dataclass
from pathlib import Path

from pydantic import Field, model_validator

from services.scrematura.models import (
    Extraction,
    NonEmpty,
    Outcome,
    RejectCode,
    StrictModel,
)
from services.scrematura.rule import decide

logger = logging.getLogger(__name__)

HASHED = ("etichette.json", "estrazioni.json")


class GoldHashError(ValueError):
    """Un file dell'oro non coincide con l'hash congelato o non è coperto."""


class Label(StrictModel):
    paper_id: NonEmpty
    outcome: Outcome
    reject_codes: tuple[RejectCode, ...]

    @model_validator(mode="after")
    def _consistent(self) -> Label:
        if self.outcome is Outcome.HUMAN_REVIEW:
            raise ValueError("l'operatore etichetta solo pass o scarto")
        if (self.outcome is Outcome.PASS) == bool(self.reject_codes):
            raise ValueError("pass senza codici, scarto con almeno un codice")
        return self


class Labels(StrictModel):
    synthetic: bool
    note: str
    labels: tuple[Label, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def _has_pass(self) -> Labels:
        ids = [x.paper_id for x in self.labels]
        if len(ids) != len(set(ids)):
            raise ValueError("paper_id ripetuto nelle etichette")
        if not any(x.outcome is Outcome.PASS for x in self.labels):
            raise ValueError("l'oro deve contenere paper PASS per misurare il richiamo")
        return self


class Extractions(StrictModel):
    prompt_version: NonEmpty
    extractions: tuple[Extraction, ...]

    @model_validator(mode="after")
    def _one_prompt(self) -> Extractions:
        if any(e.prompt_version != self.prompt_version for e in self.extractions):
            raise ValueError("estrazioni di più versioni di prompt nello stesso file")
        return self


class Metrics(StrictModel):
    tp: int
    fp: int
    fn: int
    precision: float | None  # None se la regola non dà alcun PASS
    recall: float


class Recorded(StrictModel):
    rule_version: NonEmpty
    prompt_version: NonEmpty
    metrics: Metrics


@dataclass(frozen=True)
class Gold:
    labels: Labels
    extractions: Extractions
    recorded: Recorded


def _verify(directory: Path) -> None:
    listed: dict[str, str] = {}
    for line in (directory / "SHA256SUMS").read_text(encoding="utf-8").splitlines():
        digest, sep, name = line.partition("  ")
        if not sep:
            raise GoldHashError(f"riga SHA256SUMS non valida: {line!r}")
        listed[name] = digest
    for name in HASHED:
        if name not in listed:
            raise GoldHashError(f"{name} non coperto da SHA256SUMS")
        actual = hashlib.sha256((directory / name).read_bytes()).hexdigest()
        if actual != listed[name]:
            raise GoldHashError(f"{name}: hash {actual} diverso da {listed[name]}")


def load_gold(directory: Path) -> Gold:
    _verify(directory)
    gold = Gold(
        labels=Labels.model_validate_json((directory / HASHED[0]).read_bytes()),
        extractions=Extractions.model_validate_json(
            (directory / HASHED[1]).read_bytes()
        ),
        recorded=Recorded.model_validate_json((directory / "misure.json").read_bytes()),
    )
    logger.info(
        "oro caricato dir=%s etichette=%d sintetico=%s prompt=%s",
        directory,
        len(gold.labels.labels),
        gold.labels.synthetic,
        gold.extractions.prompt_version,
    )
    return gold


def measure(gold: Gold) -> Metrics:
    tp = fp = fn = 0
    for label in gold.labels.labels:
        pair = [e for e in gold.extractions.extractions if e.paper_id == label.paper_id]
        if len(pair) != 2:
            raise ValueError(
                f"{label.paper_id}: servono due estrazioni, trovate {len(pair)}"
            )
        predicted = decide(*pair).outcome is Outcome.PASS
        expected = label.outcome is Outcome.PASS
        tp += predicted and expected
        fp += predicted and not expected
        fn += expected and not predicted
    return Metrics(
        tp=tp,
        fp=fp,
        fn=fn,
        precision=tp / (tp + fp) if tp + fp else None,
        recall=tp / (tp + fn),
    )
