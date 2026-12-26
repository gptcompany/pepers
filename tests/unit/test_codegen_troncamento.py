"""Il generatore converte una formula intera oppure dichiara un errore (F-1252).

Le sorgenti con un numero sono formule reali di ``research.db`` (id nel nome
del caso): prima della correzione producevano codice di un solo simbolo o
numero con ``error`` vuoto.
"""

from __future__ import annotations

from unittest.mock import patch

import pytest

from services.codegen.generators import generate_all

FORMULA_707 = (
    r"F (k, N, p) = \sum_ {i = 0} ^ {\lfloor k \rfloor} \binom {N} {i} "
    r"p ^ {i} (1 - p) ^ {N - i},"
)

# nome: (sorgente, frammento del motivo atteso)
NON_CONVERTIBILI = {
    "691-frazione-in-array": (
        r"\begin{array} { r } { Q _ { 1 } ^ { - } = \frac { q _ { 1 } ^ { - } } "
        r"{ 1 - q _ { 1 } ^ { - } } } \end{array}",
        "array",
    ),
    "623-frazione": (
        r"p _ {- i} = \frac {(x _ {- i} + 1)}{2} \text {f o r} "
        r"i = 1, 2, \dots , m,",
        "ANTLR strict",
    ),
    "606-somma": (
        r"K _ {n} = \frac {1}{n} \sum_ {k = 0} ^ {n - 1} \tilde {K} _ {k},",
        "ANTLR strict",
    ),
    "571-prodotto": (
        r"P _ {\mathbf {X}} = \prod_ {k = 0} ^ {n - 1} \Pr \left(X _ {k} \mid "
        r"X _ {k - 1}, X _ {k - 2}, \dots , X _ {k - m}\right)",
        "ANTLR strict",
    ),
    "1324-integrale": (
        r"\lambda _ { k } ( t ) = \mu _ { k } + \sum _ { l = 1 } ^ { p } "
        r"\int _ { 0 } ^ { t - } f _ { k , l } ( t - s ) d N _ { l } ( s ) , "
        r"\quad ( 1 )",
        "ANTLR strict",
    ),
    "589-catena": (
        r"p = p _ { 0 } = p _ { \infty } = \omega _ { 0 }",
        "Lark cannot",
    ),
    "690-piu-righe": (
        r"\begin{array}{l} 0 = C _ {1} ^ {-} f (q _ {1} ^ {-}, p) - 1 = "
        r"C _ {1} ^ {-} \frac {Q _ {1} ^ {-} - P}{1 + Q _ {1} ^ {-}} - 1, \\ "
        r"\Rightarrow C _ {1} ^ {-} = \frac {Q _ {1} ^ {-} + 1}{Q _ {1} ^ {-} - P} "
        r"= \frac {1 - p}{q _ {1} ^ {-} - p}, \tag {1} \\ \end{array}",
        "array",
    ),
    "553-coda-non-consumata": (r"K ^ { * } = 2 p - 1", "ANTLR strict"),
    "kelly-f-asterisco": (
        r"f^* = \frac{p}{a} - \frac{q}{b}",
        "ANTLR strict",
    ),
    "piu-righe": (r"a = b \\ c = d", "multi-line"),
    "piu-righe-senza-uguale": (r"x \\ y", "multi-line"),
    "array-di-una-riga": (r"\begin{array}{r} x + 1 \end{array}", "array"),
    "matrice-di-una-riga": (r"v = \begin{bmatrix} a & b \end{bmatrix}", "matrix"),
    "catena-che-finisce-con-un-simbolo": (r"a = b = c", "Lark cannot"),
    "catena-che-finisce-con-una-somma": (r"y = a + b = c + d", "Lark cannot"),
    # SymPy legge queste parti per intero e poi le scarta nella conversione.
    "pedice-dopo-esponente": (
        r"y = \sigma^2_1 + \sigma^2_2",
        "exponent without braces",
    ),
    "pedice-dopo-esponente-in-funzione": (
        r"y = \sin \sigma^{2}_{X}",
        "Lark cannot",
    ),
    "apice-su-simbolo": (r"y = \theta' - \theta", "readers differ"),
    "funzione-a-due-argomenti": (r"s = \cos(u, v)", "Lark cannot"),
    "logaritmo-a-due-argomenti": (r"d = \log(p \| q)", "Lark cannot"),
    "pedice-su-funzione": (r"y = \exp_{q}(x)", "Lark cannot"),
    "valutazione-senza-variabile": (r"y = x^2 |_{0}", "Lark cannot"),
    # ANTLR prende la x fra due numeri per il segno di moltiplicazione.
    "x-fra-due-numeri": (r"y = 2 x \sqrt{3}", "readers differ"),
    # I due lettori sbagliano insieme: il pedice è della base, non dell'esponente.
    "pedice-dopo-esponente-nudo": (r"y = x ^ a _ b", "exponent without braces"),
    "pedice-dopo-esponente-greco": (r"y = x^\alpha_{1}", "exponent without braces"),
    # Senza graffe TeX prende un solo segno; i due lettori ne prendono di più.
    "esponente-di-due-cifre": (r"y = x^12", "braces TeX implies"),
    "esponente-di-due-cifre-con-spazi": (r"y = x _ { 1 } ^ 12", "braces TeX implies"),
    "esponente-decimale": (r"y = (a + b)^1.5", "braces TeX implies"),
    "esponente-con-apice": (r"y = e^a'", "braces TeX implies"),
    "esponente-di-funzione": (r"y = \sin^12 x", "braces TeX implies"),
    "estremo-di-somma": (r"y = \sum_{i=1}^12 i", "braces TeX implies"),
    "estremo-di-prodotto": (r"y = \prod_{i=1}^12 i", "braces TeX implies"),
    "estremo-superiore-di-integrale": (r"y = \int_0^12 x dx", "braces TeX implies"),
    "estremo-inferiore-di-integrale": (r"y = \int_12^{20} x dx", "braces TeX implies"),
    "base-di-logaritmo-con-pedice": (r"y = \log_a_b x", "braces TeX implies"),
    # Perdita di copertura accettata: Lark non le legge.
    "707": (FORMULA_707, "Lark cannot"),
    "sigma": (r"y = \sigma + 1", "Lark cannot"),
    "pi": (r"y = \pi r", "Lark cannot"),
    "pedice-con-operatore": (r"y = K_{k-1}", "Lark cannot"),
    # Diventa codice solo il membro destro: il sinistro deve essere un nome.
    "sinistro-perso-mezzo": (r"x^2 + y^2 = \frac{1}{2}", "left side"),
    "sinistro-perso-somma": (r"\frac{y}{2} = a + b", "left side"),
    "rete-frazione": (r"\frac{a}{b} = c", "left side"),
    "rete-somma-di-termini": (r"x^2 + y^2 = 1", "left side"),
    "rete-prodotto": (r"a \cdot b = c", "left side"),
}


@pytest.fixture(autouse=True)
def _senza_llm():
    with patch("services.codegen.generators._llm_codegen_python", return_value=None):
        yield


def _per_linguaggio(latex: str) -> dict[str, dict]:
    risultati = {r["language"]: r for r in generate_all(latex, 1)}
    assert set(risultati) == {"c99", "rust", "python"}
    return risultati


@pytest.mark.parametrize(
    ("latex", "motivo"), NON_CONVERTIBILI.values(), ids=NON_CONVERTIBILI.keys()
)
def test_formula_non_convertibile_intera_da_errore_con_motivo(latex, motivo):
    for linguaggio, r in _per_linguaggio(latex).items():
        assert r["code"] == "", f"{linguaggio}: troncone {r['code']!r}"
        assert r["error"] and motivo in r["error"]


def test_somma_intera_in_python_ed_errore_dove_non_esiste():
    """L'``=`` dentro la sommatoria non spezza più la formula."""
    risultati = _per_linguaggio(r"y = \sum _ { k = 1 } ^ { n } k")

    python = risultati["python"]
    assert python["error"] is None
    assert "sum(" in python["code"]
    assert python["metadata"]["variables"] == ["n"]
    for linguaggio in ("c99", "rust"):
        assert risultati[linguaggio]["code"] == ""
        assert "Sum" in risultati[linguaggio]["error"]


@pytest.mark.parametrize("coda", [",", ".", ";", " .", r" \\", r" \thinspace"])
@pytest.mark.parametrize("latex", [r"y = \frac{a}{b} + c", r"x = 1", r"x^2"])
def test_la_coda_che_non_e_formula_non_cambia_il_codice(latex, coda):
    atteso = generate_all(latex, 1)

    assert all(r["error"] is None for r in atteso)
    assert generate_all(latex + coda, 1) == atteso


@pytest.mark.parametrize(
    ("latex", "variabili"),
    [
        (r"y = \frac{a}{b} + c", {"a", "b", "c"}),
        (r"\Rightarrow y = a + b", {"a", "b"}),
        (r"y = x_1^2 + x_2^2", {"x_{1}", "x_{2}"}),
        (r"y = K _ { n } ^ { 2 }", {"K_{n}"}),
        (r"i = -1", set()),
    ],
)
def test_formula_intera_resta_convertita(latex, variabili):
    for r in _per_linguaggio(latex).values():
        assert r["error"] is None
        assert r["code"]
        assert set(r["metadata"]["variables"]) == variabili
