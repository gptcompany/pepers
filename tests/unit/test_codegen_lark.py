"""Sonda sul backend pubblico Lark di SymPy 1.14.0 (F-1252).

Decide chi giudica se una formula è convertita intera. Se su ogni caso Lark
solleva o legge giusto, il giudice è Lark e non serve un controllo sul modulo
ANTLR privato di SymPy. Gli esiti escono negli avvisi di pytest.
"""

from __future__ import annotations

import warnings

import pytest
from lark.exceptions import LarkError
from sympy import Basic, Eq, Function, Sum, Symbol, binomial, floor, symbols
from sympy.parsing.latex import LaTeXParsingError, parse_latex

from services.codegen.generators import clean_latex
from tests.unit.test_codegen_troncamento import NON_CONVERTIBILI

N, i, k, p, y, theta = symbols("N i k p y theta")
x_1, x_2 = Symbol("x_{1}"), Symbol("x_{2}")

# nome: (sorgente già ripulita, unica lettura giusta; None = deve sollevare)
CASI = {
    "691": (
        r"{ r } { Q _ { 1 } ^ { - } = \frac { q _ { 1 } ^ { - } } "
        r"{ 1 - q _ { 1 } ^ { - } } }",
        None,
    ),
    "707": (
        r"F (k, N, p) = \sum_ {i = 0} ^ {\lfloor k \rfloor} \binom {N} {i} "
        r"p ^ {i} (1 - p) ^ {N - i}",
        Eq(
            Function("F")(k, N, p),
            Sum(binomial(N, i) * p**i * (1 - p) ** (N - i), (i, 0, floor(k))),
        ),
    ),
    "pedice-dopo-esponente": (r"y = x^2_1 + x^2_2", Eq(y, x_1**2 + x_2**2)),
    "pedice-dopo-esponente-graffe": (r"y = x^{2}_{1}", Eq(y, x_1**2)),
    "apice": (r"y = \theta' - \theta", Eq(y, Symbol("theta'") - theta)),
    "secondo-argomento": (r"y = \cos(u, v)", None),
    "secondo-argomento-log": (r"y = \log(p , q)", None),
    "pedice-su-funzione": (r"y = \exp_{q}(x)", None),
    "valutazione": (r"y = x^2 |_{0}", None),
    "catena": (r"a = b = c", None),
    "coda": (r"K ^ { * } = 2 p - 1", None),
}

# Formule che ANTLR oggi legge intere: quante ne costa Lark come giudice.
COSTO = [
    r"\frac{p}{a} - \frac{q}{b}",
    r"\frac{\mu - r}{\sigma^2}",
    r"y = x + 1",
    r"y = K_{n}",
    r"y = K _ { n }",
    r"y = K_{k-1}",
    r"y = z_{\frac{\alpha}{2}}",
    r"F(n + 1) = 1",
    r"y = \log_{b}(x)",
    r"Y _ { k } = ( X _ { k } + 1 ) / 2",
]


def _lark(latex: str) -> tuple[Basic | None, str]:
    """La lettura di Lark, oppure None e il motivo se non dà un'espressione."""
    try:
        esito = parse_latex(latex, backend="lark")
    except (LarkError, LaTeXParsingError) as e:
        return None, f"solleva {type(e).__name__}"
    if not isinstance(esito, Basic):  # l'albero ambiguo torna senza errore
        return None, f"non dà un'espressione: {type(esito).__name__}"
    return esito, f"legge {esito}"


@pytest.mark.parametrize(("latex", "giusta"), CASI.values(), ids=CASI.keys())
def test_lark_solleva_o_legge_giusto(latex, giusta):
    esito, descrizione = _lark(latex)

    warnings.warn(f"LARK {descrizione} <- {latex}", stacklevel=1)
    assert esito is None or (giusta is not None and esito == giusta)


@pytest.mark.parametrize("latex", COSTO)
def test_costo_di_lark_sulle_formule_oggi_intere(latex):
    """Misura, non soglia: cade solo se Lark dà un errore non previsto."""
    warnings.warn(f"COSTO {_lark(latex)[1]} <- {latex}", stacklevel=1)


@pytest.mark.parametrize(
    "nome",
    [
        "623-frazione",
        "606-somma",
        "571-prodotto",
        "1324-integrale",
        "589-catena",
        "kelly-f-asterisco",
        "catena-che-finisce-con-una-somma",
    ],
)
def test_lark_solleva_sulle_formule_reali_non_convertibili(nome):
    latex = clean_latex(NON_CONVERTIBILI[nome][0]).rstrip(" ,")
    esito, descrizione = _lark(latex)

    warnings.warn(f"LARK {descrizione} <- {latex}", stacklevel=1)
    assert esito is None


def test_lark_legge_una_formula_semplice():
    """Senza questo, un Lark che solleva sempre farebbe passare la sonda."""
    x = Symbol("x")
    assert _lark(r"y = x + 1")[0] == Eq(y, x + 1)
