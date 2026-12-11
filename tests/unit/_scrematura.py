"""Costruttori condivisi dai test della scrematura P1-P6."""

from __future__ import annotations

from services.scrematura.models import (
    Evidence,
    Extraction,
    PropertyFinding,
    SearchTrace,
)

PROPS = ("p1", "p2", "p3", "p4", "p5", "p6")


def finding(value: bool, quote: str = "citazione") -> PropertyFinding:
    if value:
        return PropertyFinding(
            value=True, evidence=Evidence(quote=quote, location="sez. 2, eq. 3")
        )
    return PropertyFinding(
        value=False, searched_in=SearchTrace(sections=["sez. 3"], terms=["costi"])
    )


def extraction(
    extractor: str = "claude",
    paper_id: str = "arxiv:2401.00001",
    quote: str = "citazione",
    false: tuple[str, ...] = (),
) -> Extraction:
    props = {p: finding(p not in false, quote) for p in PROPS}
    return Extraction(
        paper_id=paper_id, extractor=extractor, prompt_version="test", **props
    )
