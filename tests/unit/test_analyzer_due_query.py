"""Una corsa con query giudica solo i paper trovati da quella query (F-1253).

L'orchestratore passa all'analyzer la query come ``topic`` del prompt, ma non
quali paper giudicare. La prova usa l'orchestratore, il database e l'analyzer
veri; sono finti la ricerca dei paper e il modello linguistico.
"""

from __future__ import annotations

import json
from unittest.mock import patch

import pytest

from services.analyzer.main import AnalyzerHandler, migrate_db
from services.analyzer.prompt import EXPECTED_SCORE_KEYS
from services.discovery.main import upsert_paper
from services.orchestrator.pipeline import PipelineRunner
from shared.db import transaction

KELLY = "kelly criterion"
BOOK = "limit order book"
TROVATI = {
    KELLY: ["2401.00001", "2401.00002"],
    BOOK: ["2402.00001", "2402.00002"],
}


@pytest.fixture
def corsa(initialized_db):
    """Esegue una corsa e restituisce i titoli giudicati con il topic usato."""
    db = str(initialized_db)
    migrate_db(db)
    giudizi: list[tuple[str, str]] = []

    def llm(prompt, system_prompt, order=None):
        titolo = next(t for q in TROVATI for t in TROVATI[q] if t in prompt)
        topic = next(q for q in TROVATI if f'"{q}"' in system_prompt)
        giudizi.append((titolo, topic))
        voti = {"scores": {chiave: 0.1 for chiave in EXPECTED_SCORE_KEYS}}
        return json.dumps(voti), "finto"

    def servizio(url, params, **_):
        if "topic" not in params:
            for arxiv_id in TROVATI[params["query"]]:
                upsert_paper(db, {
                    "arxiv_id": arxiv_id,
                    "title": f"Paper {arxiv_id}",
                    "abstract": "",
                    "authors": "[]",
                    "categories": "[]",
                    "stage": "discovered",
                })
            return {"papers_found": len(TROVATI[params["query"]]), "errors": []}
        analyzer = AnalyzerHandler.__new__(AnalyzerHandler)
        analyzer.db_path = db
        return analyzer.handle_process(params)

    def esegui(query: str, stages: int) -> list[tuple[str, str]]:
        giudizi.clear()
        runner = PipelineRunner(db)
        with (
            patch.object(runner, "_call_service_with_retry", side_effect=servizio),
            patch("services.analyzer.main.fallback_chain", side_effect=llm),
        ):
            esito = runner.run(query=query, stages=stages, max_papers=2)
        assert esito["status"] == "completed", esito
        return list(giudizi)

    esegui.db = db
    return esegui


def test_la_seconda_query_non_giudica_i_paper_della_prima(corsa):
    # La prima corsa scopre e si ferma prima dell'analyzer: i paper restano
    # "discovered", come dopo un errore del modello o il budget esaurito.
    assert corsa(KELLY, stages=1) == []
    with transaction(corsa.db) as conn:
        conn.execute("UPDATE papers SET created_at = '2024-01-01 00:00:00'")

    giudicati = corsa(BOOK, stages=2)

    assert sorted(giudicati) == [(t, BOOK) for t in TROVATI[BOOK]]


def test_una_sola_query_giudica_i_suoi_paper(corsa):
    """Controllo: senza arretrati la catena di prova giudica i paper giusti."""
    assert sorted(corsa(KELLY, stages=2)) == [(t, KELLY) for t in TROVATI[KELLY]]
