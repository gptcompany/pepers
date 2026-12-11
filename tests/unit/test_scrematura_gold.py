"""Insieme d'oro: hash congelati, PASS presenti, regola caratterizzata su precisione e richiamo."""

from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path

import pytest

from services.scrematura.gold import GoldHashError, load_gold, measure
from services.scrematura.models import Outcome
from services.scrematura.rule import RULE_VERSION

GOLD = Path(__file__).resolve().parents[1] / "fixtures" / "scrematura" / "oro_sintetico"


def _write_sums(directory: Path, names: tuple[str, ...]) -> None:
    lines = [
        f"{hashlib.sha256((directory / n).read_bytes()).hexdigest()}  {n}\n"
        for n in names
    ]
    (directory / "SHA256SUMS").write_text("".join(lines), encoding="utf-8")


def test_synthetic_gold_is_declared_and_contains_pass():
    gold = load_gold(GOLD)
    assert gold.labels.synthetic is True
    assert any(label.outcome is Outcome.PASS for label in gold.labels.labels)


def test_characterization_rule_matches_recorded_metrics():
    # Un cambio di regola o di prompt fa fallire qui finché le misure non sono rifatte e dichiarate.
    gold = load_gold(GOLD)
    assert gold.recorded.rule_version == RULE_VERSION
    assert gold.recorded.prompt_version == gold.extractions.prompt_version
    assert measure(gold) == gold.recorded.metrics


def test_synthetic_gold_counts_false_negatives_and_positives():
    m = measure(load_gold(GOLD))
    assert (m.tp, m.fp, m.fn) == (1, 1, 1)
    assert (m.precision, m.recall) == (0.5, 0.5)


def test_tampered_file_fails_hash(tmp_path):
    copy = shutil.copytree(GOLD, tmp_path / "oro")
    labels = copy / "etichette.json"
    labels.write_bytes(labels.read_bytes() + b" ")
    with pytest.raises(GoldHashError):
        load_gold(copy)


def test_file_not_listed_in_sums_fails(tmp_path):
    copy = shutil.copytree(GOLD, tmp_path / "oro")
    _write_sums(copy, ("etichette.json",))
    with pytest.raises(GoldHashError):
        load_gold(copy)


def test_gold_without_pass_labels_is_refused(tmp_path):
    copy = shutil.copytree(GOLD, tmp_path / "oro")
    path = copy / "etichette.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data["labels"] = [x for x in data["labels"] if x["outcome"] != "pass"]
    path.write_text(json.dumps(data), encoding="utf-8")
    _write_sums(copy, ("etichette.json", "estrazioni.json"))
    with pytest.raises(ValueError, match="PASS"):
        load_gold(copy)
