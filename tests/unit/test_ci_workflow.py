"""Il check richiesto su main, «ubuntu-latest / py3.11», nasce da ci.yml su ogni PR (F-1019, F-1020)."""

from pathlib import Path

import yaml

CI = Path(__file__).resolve().parents[2] / ".github" / "workflows" / "ci.yml"


def _ci() -> dict:
    return yaml.safe_load(CI.read_text(encoding="utf-8"))


def test_job_name_matches_required_check():
    job = _ci()["jobs"]["test"]
    versions = job["strategy"]["matrix"]["python-version"]
    names = {job["name"].replace("${{ matrix.python-version }}", v) for v in versions}
    assert "ubuntu-latest / py3.11" in names


def test_job_runs_on_hosted_runner():
    assert _ci()["jobs"]["test"]["strategy"]["matrix"]["runner"] == ["ubuntu-latest"]


def test_pull_request_has_no_path_filter():
    # Un filtro sui path salta il check richiesto e una PR di sole docs resta BLOCKED (F-1019).
    assert not {"paths", "paths-ignore"} & set(_ci()[True]["pull_request"] or {})


def test_no_secret_read_from_env_file():
    # I segreti arrivano solo da secrets.* di GitHub: nessuno step legge .env (dotenvx).
    assert "dotenvx" not in CI.read_text(encoding="utf-8")
