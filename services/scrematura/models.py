"""Schema stretto della scrematura P1-P6 (verdetto CEO 11/12, decisioni 1 e 2 sul piano).

L'LLM estrae soltanto questi campi; decide la regola in rule.py. Un vero vale solo con
prova testuale; un falso porta la prova contraria oppure dove e cosa si è cercato.
"""

from __future__ import annotations

from enum import Enum
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

NonEmpty = Annotated[str, Field(min_length=1)]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)


class Outcome(str, Enum):
    PASS = "pass"
    REJECT = "scarto"
    HUMAN_REVIEW = "revisione_umana"


class RejectCode(str, Enum):
    """Codici di scarto chiusi."""

    P1P2 = "P1P2"  # deterministico o lineare non adattabile
    P3 = "P3"  # senza costi
    P4 = "P4"  # dati assenti
    P5 = "P5"  # non falsificabile
    P6 = "P6"  # latenza o microstruttura fuori portata


class Evidence(StrictModel):
    quote: NonEmpty
    location: NonEmpty  # sezione o equazione


class SearchTrace(StrictModel):
    """«Cercato in»: rende verificabile un falso per assenza."""

    sections: list[NonEmpty] = Field(min_length=1)
    terms: list[NonEmpty] = Field(min_length=1)


class PropertyFinding(StrictModel):
    value: bool
    evidence: Evidence | None = None
    searched_in: SearchTrace | None = None

    @model_validator(mode="after")
    def _proof(self) -> PropertyFinding:
        if self.value and self.evidence is None:
            raise ValueError("un vero richiede la prova testuale")
        if not self.value and self.evidence is None and self.searched_in is None:
            raise ValueError("un falso richiede la prova contraria o «cercato in»")
        return self


class Extraction(StrictModel):
    paper_id: NonEmpty
    extractor: Literal["claude", "codex"]
    prompt_version: NonEmpty
    p1: PropertyFinding  # uscita probabilistica / a posteriori
    p2: PropertyFinding  # parametri stimati dai dati in esecuzione
    p3: PropertyFinding  # costi nell'obiettivo
    p4: PropertyFinding  # ingressi tra i dati disponibili
    p5: PropertyFinding  # falsificabile su finestra pre-registrabile
    p6: PropertyFinding  # compatibile con i pilastri


class Decision(StrictModel):
    paper_id: NonEmpty
    outcome: Outcome
    reject_codes: tuple[RejectCode, ...]
    disagreements: tuple[str, ...]
    rule_version: NonEmpty


class ResponseDigest(StrictModel):
    """Impronta di una risposta grezza: la risposta resta nel log del servizio, mai nel repo."""

    extractor: Literal["claude", "codex"]
    sha256: Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
    length: Annotated[int, Field(ge=1)]  # caratteri; una risposta vuota è errore CLI
