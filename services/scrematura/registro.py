"""Registro della scrematura: JSONL versionato in pepers, una riga per paper, solo in coda.

Ogni riga porta le due estrazioni con le prove, l'esito e le versioni di prompt e regola;
una risposta fuori schema porta invece i motivi e l'impronta delle risposte (CEO 11/12, 3).
La copia sul Dell è di lavoro: il registro vale quando è nel repo (verdetto CEO 11/12).
"""

from __future__ import annotations

import logging
from datetime import datetime
from pathlib import Path

from pydantic import AwareDatetime, model_validator

from services.scrematura.extract import Screening
from services.scrematura.models import (
    Decision,
    Extraction,
    NonEmpty,
    Outcome,
    ResponseDigest,
    StrictModel,
)

logger = logging.getLogger(__name__)

REGISTRY_PATH = (
    Path(__file__).resolve().parents[2] / "data" / "scrematura" / "registro.jsonl"
)


class RegistryEntry(StrictModel):
    extractions: tuple[Extraction, Extraction] | None  # None se una è fuori schema
    faults: tuple[NonEmpty, ...] = ()
    responses: tuple[ResponseDigest, ...] = ()
    decision: Decision
    recorded_at: AwareDatetime

    @model_validator(mode="after")
    def _same_paper(self) -> RegistryEntry:
        if self.extractions is None:
            if not self.faults or not self.responses:
                raise ValueError("il fuori schema richiede motivi e impronte")
            if self.decision.outcome is not Outcome.HUMAN_REVIEW:
                raise ValueError("il fuori schema va solo in revisione umana")
            return self
        if self.faults:
            raise ValueError("motivi di fuori schema con due estrazioni valide")
        a, b = self.extractions
        if not a.paper_id == b.paper_id == self.decision.paper_id:
            raise ValueError("estrazioni e decisione di paper diversi")
        if a.extractor == b.extractor:
            raise ValueError("le due estrazioni devono avere estrattori diversi")
        return self


def entry_from_screening(s: Screening, recorded_at: datetime) -> RegistryEntry:
    return RegistryEntry(
        extractions=s.extractions,
        faults=s.faults,
        responses=s.responses,
        decision=s.decision,
        recorded_at=recorded_at,
    )


def append_entry(entry: RegistryEntry, path: Path = REGISTRY_PATH) -> None:
    with path.open("a", encoding="utf-8") as fh:
        fh.write(entry.model_dump_json() + "\n")
    logger.info(
        "registro paper=%s esito=%s file=%s",
        entry.decision.paper_id,
        entry.decision.outcome.value,
        path,
    )


def read_entries(path: Path = REGISTRY_PATH) -> list[RegistryEntry]:
    lines = path.read_text(encoding="utf-8").splitlines()
    return [RegistryEntry.model_validate_json(line) for line in lines if line]
