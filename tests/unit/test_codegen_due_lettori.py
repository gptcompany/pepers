"""I due lettori: normalizzazione, confronto e versioni fissate (F-1252)."""

from __future__ import annotations

from importlib.metadata import version
from unittest.mock import patch

import pytest
from sympy import Add, Eq, Mul, Pow, Rational, Sum, Symbol, log, symbols

from services.codegen import two_readers
from services.codegen.two_readers import read_formula, same_reading, strip_script_spaces

a, b, x, x_b, y, phi, varphi = symbols("a b x x_{b} y phi varphi")


@pytest.mark.parametrize(
    ("latex", "atteso"),
    [
        (r"K _ { n } ^ { 2 }", r"K_{n}^{2}"),
        (r"\frac { a } { b } + c", r"\frac{a}{b}+ c"),
        # Lo spazio che chiude un comando separa due simboli: resta.
        (r"\alpha x ^ 2", r"\alpha x^2"),
        (r"x _ \theta y", r"x_\theta y"),
        (r"\lambda _ { \mu t }", r"\lambda_{\mu t}"),
        # Senza lo spazio di controllo la barra diventerebbe una graffa letterale.
        (r"a \ { b }", r"a \ {b}"),
        (r"a \ }", r"a \ }"),
        # Dove non ci sono pedici, esponenti o graffe non cambia niente.
        (r"a b + \beta c", r"a b + \beta c"),
    ],
)
def test_si_tolgono_solo_gli_spazi_attorno_a_pedici_esponenti_e_graffe(latex, atteso):
    assert strip_script_spaces(latex) == atteso


def test_se_togliere_gli_spazi_cambia_la_lettura_la_formula_e_rifiutata():
    with patch.object(two_readers, "strip_script_spaces", lambda s: s.replace(" ", "")):
        with pytest.raises(ValueError, match="changes the reading"):
            read_formula(r"\alpha x")


@pytest.mark.parametrize(
    ("antlr", "lark"),
    [
        (varphi, phi),
        (Symbol("varphi_{n}"), Symbol("phi_{n}")),
        (Add(x, x, evaluate=False), 2 * x),
        (Eq(y, Mul(x, Pow(2, -1, evaluate=False), evaluate=False)), Eq(y, x / 2)),
    ],
)
def test_nomi_greci_e_conti_non_svolti_non_sono_differenze(antlr, lark):
    assert same_reading(antlr, lark)


@pytest.mark.parametrize(
    ("antlr", "lark"),
    [
        (Symbol("theta"), Symbol("theta'")),
        (Symbol("x_{a}"), Symbol("x_{ab}")),
        (Symbol("x_{1}"), x),
        (x**2, x),
        (Eq(y, x), x),
        (Eq(y, x), Eq(x, y)),
    ],
)
def test_ogni_altra_differenza_conta(antlr, lark):
    assert not same_reading(antlr, lark)


@pytest.mark.parametrize(
    ("latex", "attesa"),
    [
        (r"y = \varphi + 1", varphi + 1),
        (r"y = \log_{b}(x)", log(x, b)),
        (r"y = x _ { b } ^ { a }", x_b**a),
        # Senza graffe il pedice è una sola lettera, come in TeX.
        (r"y = x_ab", Symbol("x_{a}") * b),
        # Lo stesso per l'esponente, gli estremi e la frazione.
        (r"y = x^2 \cdot a", x**2 * a),
        (r"y = \sum_{x=1}^2a x", Sum(a * x, (x, 1, 2))),
        (r"y = \frac123", Rational(3, 2)),
        # Un comando è già un segno solo, e \frac porta con sé i suoi argomenti.
        (r"y = x^\alpha", x ** Symbol("alpha")),
        (r"y = x^\frac12", x ** Rational(1, 2)),
        # Con le graffe il numero è tutto nell'esponente.
        (r"y = x^{12}", x**12),
    ],
)
def test_i_due_lettori_insieme_leggono_giusto(latex, attesa):
    assert same_reading(read_formula(latex), Eq(y, attesa))


@pytest.mark.parametrize(
    ("pacchetto", "attesa"),
    [("sympy", "1.14.0"), ("lark", "1.3.1"), ("antlr4-python3-runtime", "4.11.0")],
)
def test_le_versioni_sono_quelle_provate(pacchetto, attesa):
    """Se cade: il lettore Lark è sperimentale, i casi e il conteggio vanno rifatti."""
    assert version(pacchetto) == attesa
