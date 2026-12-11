"""Regola di scrematura: PASS solo con P1-P6 vere e due estrazioni indipendenti concordi.

Si confrontano solo i valori vero/falso, campo per campo; le prove non si confrontano
(decisione 2). Il backtest del paper non entra e non c'è alcuna soglia numerica.
"""

from __future__ import annotations

import logging

from services.scrematura.models import Decision, Extraction, Outcome, RejectCode

logger = logging.getLogger(__name__)

# Ogni cambio della regola alza la versione e rifà le misure sull'insieme d'oro.
RULE_VERSION = "1"
PROPERTIES = ("p1", "p2", "p3", "p4", "p5", "p6")
_CODE = {
    "p1": RejectCode.P1P2,
    "p2": RejectCode.P1P2,
    "p3": RejectCode.P3,
    "p4": RejectCode.P4,
    "p5": RejectCode.P5,
    "p6": RejectCode.P6,
}


def decide(a: Extraction, b: Extraction) -> Decision:
    if a.paper_id != b.paper_id:
        raise ValueError(f"paper diversi: {a.paper_id!r} e {b.paper_id!r}")
    if a.extractor == b.extractor:
        raise ValueError(f"estrazioni non indipendenti: due volte {a.extractor!r}")
    values = {p: getattr(a, p).value for p in PROPERTIES}
    disagreements = tuple(p for p in PROPERTIES if values[p] != getattr(b, p).value)
    codes: tuple[RejectCode, ...] = ()
    if disagreements:
        outcome = Outcome.HUMAN_REVIEW
    else:
        codes = tuple(dict.fromkeys(_CODE[p] for p in PROPERTIES if not values[p]))
        outcome = Outcome.REJECT if codes else Outcome.PASS
    logger.info(
        "scrematura paper=%s esito=%s codici=%s disaccordi=%s regola=%s",
        a.paper_id,
        outcome.value,
        [c.value for c in codes],
        list(disagreements),
        RULE_VERSION,
    )
    return Decision(
        paper_id=a.paper_id,
        outcome=outcome,
        reject_codes=codes,
        disagreements=disagreements,
        rule_version=RULE_VERSION,
    )
