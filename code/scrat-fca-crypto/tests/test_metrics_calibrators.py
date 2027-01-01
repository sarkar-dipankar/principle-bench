"""Calibrator loading warnings that run without the private scrat-core package."""

from __future__ import annotations

import importlib
import importlib.machinery
import json
import sys
import types
from pathlib import Path

import pytest

PKG_DIR = Path(__file__).resolve().parents[1] / "src" / "scrat_fca_crypto"


def _import_metrics(monkeypatch: pytest.MonkeyPatch):
    """Import eval.metrics with package and scrat_core.calibration stubs in sys.modules."""
    pkg = types.ModuleType("scrat_fca_crypto")
    pkg.__path__ = [str(PKG_DIR)]
    pkg.__package__ = "scrat_fca_crypto"
    pkg.__spec__ = importlib.machinery.ModuleSpec("scrat_fca_crypto", loader=None, is_package=True)

    eval_pkg = types.ModuleType("scrat_fca_crypto.eval")
    eval_pkg.__path__ = [str(PKG_DIR / "eval")]
    eval_pkg.__package__ = "scrat_fca_crypto.eval"
    eval_pkg.__spec__ = importlib.machinery.ModuleSpec(
        "scrat_fca_crypto.eval", loader=None, is_package=True
    )

    core = types.ModuleType("scrat_core")
    core.__path__ = []
    calibration = types.ModuleType("scrat_core.calibration")
    calibration.expected_calibration_error = lambda probs, labels: 0.0
    calibration.load_calibrator = lambda path: None
    core.calibration = calibration

    for name, module in [
        ("scrat_fca_crypto", pkg),
        ("scrat_fca_crypto.eval", eval_pkg),
        ("scrat_core", core),
        ("scrat_core.calibration", calibration),
    ]:
        monkeypatch.setitem(sys.modules, name, module)
    monkeypatch.delitem(sys.modules, "scrat_fca_crypto.eval.metrics", raising=False)
    return importlib.import_module("scrat_fca_crypto.eval.metrics")


def test_skipped_calibrator_files_warn_and_return_empty(monkeypatch, tmp_path, capsys):
    metrics = _import_metrics(monkeypatch)
    bad_json = tmp_path / "platt_good_PRINCIPLE_TEST.json"
    bad_json.write_text("{not valid json", encoding="utf-8")
    bad_name = tmp_path / "platt_badname.json"
    bad_name.write_text('{"slope": 1.0}', encoding="utf-8")

    calls = []

    def fake_load(path):
        calls.append(Path(path).name)
        return json.loads(Path(path).read_text(encoding="utf-8"))

    monkeypatch.setattr(metrics, "load_calibrator", fake_load)
    with pytest.raises(json.JSONDecodeError) as exc_info:
        json.loads(bad_json.read_text(encoding="utf-8"))

    with pytest.warns(UserWarning) as record:
        result = metrics._load_calibrators(tmp_path)

    assert result == {}
    assert len(record) == 2
    messages = [str(w.message) for w in record]
    name_msgs = [m for m in messages if "could not parse method/principle from name" in m]
    err_msgs = [m for m in messages if "could not parse method/principle from name" not in m]
    assert len(name_msgs) == 1
    assert "[metrics] skipping " in name_msgs[0]
    assert "platt_badname.json" in name_msgs[0]
    assert len(err_msgs) == 1
    assert err_msgs[0] == f"[metrics] skipping {bad_json}: {exc_info.value}"
    assert calls == ["platt_good_PRINCIPLE_TEST.json"]
    assert capsys.readouterr().out == "loaded 0 calibrators\n"


def test_valid_calibrators_still_load_and_bad_names_do_not(monkeypatch, tmp_path, capsys):
    metrics = _import_metrics(monkeypatch)
    (tmp_path / "platt_alpha_PRINCIPLE_ONE.json").write_text('{"slope": 1.5}', encoding="utf-8")
    (tmp_path / "platt_llm-judge_PRINCIPLE_TWO.json").write_text('{"slope": 2.0}', encoding="utf-8")
    (tmp_path / "platt_PRINCIPLE_ONLY.json").write_text('{"slope": 9.9}', encoding="utf-8")

    monkeypatch.setattr(
        metrics, "load_calibrator", lambda path: json.loads(Path(path).read_text(encoding="utf-8"))
    )
    with pytest.warns(UserWarning) as record:
        result = metrics._load_calibrators(tmp_path)

    assert result == {
        ("alpha", "PRINCIPLE_ONE"): {"slope": 1.5},
        ("llm-judge", "PRINCIPLE_TWO"): {"slope": 2.0},
    }
    assert len(record) == 1
    assert "platt_PRINCIPLE_ONLY.json" in str(record[0].message)
    assert "could not parse method/principle from name" in str(record[0].message)
    assert capsys.readouterr().out == "loaded 2 calibrators\n"


def test_missing_or_none_calibrators_dir_returns_empty(monkeypatch, tmp_path, capsys):
    metrics = _import_metrics(monkeypatch)
    assert metrics._load_calibrators(None) == {}
    assert metrics._load_calibrators(tmp_path / "missing") == {}
    assert capsys.readouterr().out == ""
