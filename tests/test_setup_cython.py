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
    script = _load()
    text = script.install_hint("setuptools")
    assert "setuptools" in text
    assert "cython" in text
    assert 'pip install ".[cython]"' in text
    assert "pip install setuptools cython" in text
    assert "python -m magnum_opus" in text
    assert "Microsoft C++ Build Tools" in text
    assert "Desktop development with C++" in text


def test_compiler_flag_is_read_and_not_rewritten():
    script = _load()
    argv = ["build_ext", "--inplace", "--compiler=mingw32"]
    assert script.compiler_choice(argv) == "mingw32"
    assert argv == ["build_ext", "--inplace", "--compiler=mingw32"]
    assert script.compiler_choice(["build_ext", "--compiler", "msvc"]) == "msvc"
    assert script.compiler_choice(["build_ext", "--inplace"]) is None
    assert script.compiler_choice(["--compiler", "unix", "--compiler=msvc"]) == "msvc"
    assert script.compiler_warning("msvc") is None
    assert script.compiler_warning(None) is None


def test_mingw_warning_names_the_ucrt_toolchains():
    text = _load().compiler_warning("mingw32")
    assert text is not None
    assert "unsupported" in text
    assert "UCRT" in text
    assert "ucrt64" in text
    assert "WinLibs" in text
    assert "MSVCRT" in text
    assert "MSVC" in text


def test_unknown_compiler_is_rejected():
    import pytest

    with pytest.raises(SystemExit) as caught:
        _load().compiler_choice(["build_ext", "--compiler=clang"])
    message = caught.value.code
    assert isinstance(message, str)
    assert "clang" in message
    assert "mingw32" in message
    assert "MSVC" in message
