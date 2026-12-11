"""Registro della scrematura: JSONL versionato in pepers, una riga per paper, solo in coda.

Ogni riga porta le due estrazioni con le prove, l'esito e le versioni di prompt e regola.
La copia sul Dell è di lavoro: il registro vale quando è nel repo (verdetto CEO 11/12).
"""

from __future__ import annotations

import logging
from pathlib import Path

from pydantic import AwareDatetime, model_validator

from services.scrematura.models import Decision, Extraction, StrictModel

logger = logging.getLogger(__name__)

REGISTRY_PATH = (
    Path(__file__).resolve().parents[2] / "data" / "scrematura" / "registro.jsonl"
)


class RegistryEntry(StrictModel):
    extractions: tuple[Extraction, Extraction]
    decision: Decision
    recorded_at: AwareDatetime

    @model_validator(mode="after")
    def _same_paper(self) -> RegistryEntry:
        a, b = self.extractions
        if not a.paper_id == b.paper_id == self.decision.paper_id:
            raise ValueError("estrazioni e decisione di paper diversi")
        if a.extractor == b.extractor:
            raise ValueError("le due estrazioni devono avere estrattori diversi")
        return self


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
