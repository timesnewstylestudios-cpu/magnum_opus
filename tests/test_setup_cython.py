"""The optional build tells you how to install setuptools and Cython."""

import importlib.util
from pathlib import Path


def _load():
    path = Path(__file__).resolve().parents[1] / "setup_cython.py"
    spec = importlib.util.spec_from_file_location("setup_cython_script", path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def test_missing_setuptools_message_names_the_extra():
    text = _load().install_hint("setuptools")
    assert "setuptools" in text
    assert "cython" in text
    assert 'pip install ".[cython]"' in text
    assert "pip install setuptools cython" in text
    assert "python -m magnum_opus" in text
    assert "Microsoft C++ Build Tools" in text
