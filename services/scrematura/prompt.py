"""Prompt versionato dell'estrazione P1-P6 (verdetto CEO 11/12): l'LLM estrae, non decide.

Ogni cambio del testo alza PROMPT_VERSION e l'hash registrato nei test, e va rimisurato
sull'insieme d'oro.
"""

from __future__ import annotations

import json

PROMPT_VERSION = "scrematura-1"

# Forma della risposta, mostrata all'LLM; i segnaposto non compaiono in nessun paper, quindi
# un esempio copiato fallisce la verifica delle citazioni.
RESPONSE_EXAMPLE = {
    "p1": {
        "value": True,
        "evidence": {"quote": "<citazione letterale>", "location": "<sezione o eq.>"},
    },
    "p2": {
        "value": False,
        "searched_in": {"sections": ["<sezione letta>"], "terms": ["<termine>"]},
    },
    "p3": {
        "value": False,
        "evidence": {"quote": "<citazione contraria>", "location": "<sezione o eq.>"},
    },
    "p4": {
        "value": True,
        "evidence": {"quote": "<citazione letterale>", "location": "<sezione o eq.>"},
    },
    "p5": {
        "value": True,
        "evidence": {"quote": "<citazione letterale>", "location": "<sezione o eq.>"},
    },
    "p6": {
        "value": False,
        "searched_in": {"sections": ["<sezione letta>"], "terms": ["<termine>"]},
    },
}

_TEMPLATE = """\
Sei un estrattore. Leggi il paper qui sotto e compila sei proprietà vero/falso.
Non giudicare se il paper è utile: estrai soltanto, la decisione la prende una regola.

Proprietà:
p1: l'uscita del metodo è una probabilità o una distribuzione a posteriori \
(P(effetto | causa), stato, parametro).
p2: i parametri sono stimati dai dati durante l'esecuzione (sequenziale, online, \
bayesiano), non costanti.
p3: i costi entrano nell'obiettivo (fee, slippage, selezione avversa): la tesi è netta \
dei costi.
p4: gli ingressi richiesti sono un sottoinsieme dei dati disponibili: L2, trade, funding \
e OI di Hyperliquid; OI e liquidazioni via ccxt; DVOL e opzioni Deribit; serie spongebb \
solo come contesto. Un ingresso richiesto fuori da questo elenco rende p4 falsa.
p5: la tesi è falsificabile su una finestra pre-registrabile: definisce causa, effetto, \
orizzonte e misura.
p6: compatibile con i pilastri: nessuna finestra o soglia fissa salvo limiti; non richiede \
latenza sotto il nostro round trip misurato né cancellazioni istantanee; funziona con \
stop reduce_only e guardia che può fermare tutto.
Il backtest del paper non è una proprietà: non conta per nessuna delle sei.

Prove:
- value true: "evidence" obbligatoria, con "quote" (citazione copiata alla lettera dal \
testo, senza parafrasi) e "location" (sezione o equazione).
- value false: "evidence" con la citazione che lo contraddice, oppure "searched_in" con \
"sections" (le sezioni lette) e "terms" (i termini cercati).

Rispondi solo con un oggetto JSON con esattamente le chiavi p1, p2, p3, p4, p5, p6 e \
nessun altro campo, nessun testo prima o dopo. Forma:
{example}

Paper {paper_id}:
<<<
{text}
>>>
"""


def build_prompt(paper_id: str, text: str) -> str:
    example = json.dumps(RESPONSE_EXAMPLE, ensure_ascii=False, indent=2)
    return _TEMPLATE.format(example=example, paper_id=paper_id, text=text)
