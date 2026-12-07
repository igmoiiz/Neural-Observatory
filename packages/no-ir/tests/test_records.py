from datetime import datetime

import pytest
from pydantic import TypeAdapter, ValidationError

from no_ir import ParameterSpec, Provenance, SourceRef, TensorSpec
from no_ir.models import Dim

dim = TypeAdapter(Dim)


@pytest.mark.parametrize("value", [0, 7, "batch", "seq_len", None])
def test_valid_dims(value):
    assert dim.validate_python(value) == value


@pytest.mark.parametrize("value", [True, False, -1, 1.5, "3", "", "has space", "x" * 65])
def test_invalid_dims(value):
    with pytest.raises(ValidationError):
        dim.validate_python(value)


def test_unknown_rank_vs_unknown_dims():
    assert TensorSpec(shape=None).shape is None
    assert TensorSpec(shape=[None, 4]).shape == [None, 4]


def test_parameter_count_is_strict_int():
    with pytest.raises(ValidationError):
        ParameterSpec(name="w", shape=[2], count=True)


@pytest.mark.parametrize("path", ["model/mlp.py", "a.py", "pkg/sub/mod.py"])
def test_valid_source_paths(path):
    assert SourceRef(path=path).path == path


@pytest.mark.parametrize(
    "path",
    [
        "/etc/passwd",
        "C:/Users/x/model.py",
        "c:model.py",
        "\\\\server\\share\\m.py",
        "model\\mlp.py",
        "../outside.py",
        "pkg/../../x.py",
        "./model.py",
        "pkg//x.py",
        "",
    ],
)
def test_invalid_source_paths(path):
    with pytest.raises(ValidationError):
        SourceRef(path=path)


def test_source_line_order():
    SourceRef(path="m.py", line_start=3, line_end=3)
    with pytest.raises(ValidationError):
        SourceRef(path="m.py", line_start=5, line_end=4)
    with pytest.raises(ValidationError):
        SourceRef(path="m.py", line_end=4)
    with pytest.raises(ValidationError):
        SourceRef(path="m.py", line_start=0)


def _prov(**kw):
    base = dict(
        kind="structural",
        method="module_traversal",
        adapter="pytorch",
        adapter_version="0.0.1",
        captured_at="2026-12-07T12:00:00+00:00",
    )
    base.update(kw)
    return Provenance.model_validate(base)


def test_static_provenance_requires_source():
    with pytest.raises(ValidationError, match="static provenance"):
        _prov(kind="static", method="ast")
    assert _prov(kind="static", method="ast", source={"path": "m.py"}).source is not None


def test_captured_at_must_be_timezone_aware():
    with pytest.raises(ValidationError):
        _prov(captured_at=datetime(2026, 12, 7, 12, 0))


def test_unknown_evidence_kind_rejected():
    with pytest.raises(ValidationError):
        _prov(kind="observed")
