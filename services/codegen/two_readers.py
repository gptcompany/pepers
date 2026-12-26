r"""Accept a formula only if two independent LaTeX readers agree on it (F-1252).

SymPy's ANTLR reader drops parts of a formula without an error, even with
``strict=True``: ``x^2_1`` becomes ``x**2``. A list of the known losses would let
the next one through, so the formula is read three times, through public
interfaces only, and refused unless the readings coincide:

1. ANTLR strict on the text as it is;
2. ANTLR strict on the text without the spaces around ``_``, ``^``, ``{``, ``}``:
   the same expression proves that removing them changed nothing;
3. Lark on that same text (it cannot read ``K _ { n }``): the independent judge.

Lark reads less: ``\sigma``, ``\pi``, subscripts with operators and anything
ambiguous are refusals. It is experimental in SymPy 1.14.0, hence the pinned
versions and the test that fails when they change.

Agreement does not catch a mistake both readers make. Two are known:

- in ``x^a_b`` they give the subscript to the exponent, TeX gives it to the base:
  refused by name;
- in ``x^12`` they take the whole number, TeX takes one token (``x^{1}2``): ANTLR
  reads the text once more with those braces written, and must not change its mind.
  ``\frac`` needs no such check: both readers take single digits there, as TeX does.
"""

from __future__ import annotations

import re
from typing import Any

import lark  # noqa: F401  # without it every formula would be refused: fail at startup
import sympy
from sympy.parsing.latex import parse_latex


def strip_script_spaces(latex: str) -> str:
    r"""Remove the spaces around ``_``, ``^`` and braces, and no others.

    The space ending a command (``\alpha x``) stays, and so does the control
    space ``\ ``, whose backslash would otherwise escape the next character.
    """
    return re.sub(r"(?<!\\)\s+(?=[_^{}])|(?<=[_^{}])\s+", "", latex)


def same_reading(first: sympy.Basic, second: sympy.Basic) -> bool:
    r"""Tell whether two readings are the same expression.

    Two differences between the readers are not differences of content: ANTLR
    leaves operations unevaluated, and Lark drops ``var`` from Greek names
    (``\varphi`` is ``phi``). Any other difference, names included, counts.
    """
    return _canonical(first) == _canonical(second)


def _canonical(expr: sympy.Basic) -> sympy.Basic:
    if isinstance(expr, sympy.Symbol):
        return sympy.Symbol(expr.name.replace("var", ""))
    return expr.func(*map(_canonical, expr.args)) if expr.args else expr


def _read(reader: str, latex: str, **options: Any) -> sympy.Basic:
    try:
        expr = parse_latex(latex, **options)
    except Exception as e:  # the readers raise many types, all mean "refused"
        reason = str(e).split("\n")[0]
        raise ValueError(f"{reader} cannot read it: {type(e).__name__}: {reason}") from e
    if not isinstance(expr, sympy.Basic):  # Lark returns the tree if ambiguous
        raise ValueError(f"{reader} cannot read it: ambiguous")
    return expr


def read_formula(latex: str) -> sympy.Basic:
    """Return ANTLR's reading of the whole formula, or raise with the reason."""
    stripped = strip_script_spaces(latex)
    if re.search(r"\^(?:\\[a-zA-Z]+|[^{\\])_", stripped):
        raise ValueError("subscript after an exponent without braces")
    expr = _read("ANTLR strict", latex, strict=True)
    if not same_reading(expr, _read("ANTLR strict without spaces", stripped, strict=True)):
        raise ValueError("removing the spaces around _ ^ { } changes the reading")
    judge = _read("Lark", stripped, backend="lark")
    if not same_reading(expr, judge):
        raise ValueError(f"the two readers differ: ANTLR {expr}, Lark {judge}")
    # Last, so that it can only refuse more. A command is one token for all three.
    braced = re.sub(r"([_^])([^{\\])", r"\1{\2}", stripped)
    as_tex = _read("ANTLR strict with the braces TeX implies", braced, strict=True)
    if not same_reading(expr, as_tex):
        raise ValueError(f"the braces TeX implies change the reading: {expr}, TeX {as_tex}")
    return expr
