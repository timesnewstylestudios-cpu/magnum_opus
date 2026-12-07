"""Optional Cython build for hot paths. The game does not require this.

    python -m pip install ".[cython]"
    python setup_cython.py build_ext --inplace

Python 3.12 virtual environments do not include setuptools. Importing it
fails with ModuleNotFoundError until the extra above is installed. The same
annotated Python modules are compiled in place. If the resulting extensions
are absent, CPython runs the pure-Python sources.
"""

from __future__ import annotations

import sys

# Names setuptools already understands. Anything else is rejected here so the
# failure is the install note, not a distutils traceback. The flag is left in
# sys.argv; setuptools reads it itself.
_COMPILERS = ("msvc", "mingw32", "unix")


def install_hint(missing: str) -> str:
    """Exact commands to print when setuptools or Cython is not installed."""
    return (
        f"Optional acceleration is missing {missing}.\n"
        "The game runs without it: python -m magnum_opus\n"
        "\n"
        "Install both packages, then build:\n"
        '  python -m pip install ".[cython]"\n'
        "  python setup_cython.py build_ext --inplace\n"
        "\n"
        "The same packages without the project extra:\n"
        "  python -m pip install setuptools cython\n"
        "\n"
        "On Windows the supported compiler is the Microsoft C++ Build Tools\n"
        "workload \"Desktop development with C++\". No --compiler flag.\n"
        "WSL2 and MinGW-w64 are documented in docs/cython.md.\n"
    )


def compiler_choice(argv: list[str]) -> str | None:
    """Return the last ``--compiler`` value, or None when the flag is absent.

    Both ``--compiler=mingw32`` and ``--compiler mingw32`` are accepted.
    The argument list is not modified.
    """
    chosen = None
    index = 0
    while index < len(argv):
        arg = argv[index]
        if arg == "--compiler":
            if index + 1 >= len(argv) or argv[index + 1].startswith("-"):
                raise SystemExit(_compiler_help("a name is required after --compiler"))
            chosen = argv[index + 1]
            index += 2
            continue
        if arg.startswith("--compiler="):
            chosen = arg.split("=", 1)[1]
            if not chosen:
                raise SystemExit(_compiler_help("a name is required after --compiler="))
            index += 1
            continue
        index += 1
    if chosen is None:
        return None
    if chosen not in _COMPILERS:
        raise SystemExit(_compiler_help(chosen))
    return chosen


def compiler_warning(name: str | None) -> str | None:
    """Caveat printed for the unsupported MinGW path. Other choices are quiet."""
    if name != "mingw32":
        return None
    return (
        "Warning: --compiler=mingw32 is unsupported.\n"
        "The supported Windows path is MSVC Build Tools (Desktop development\n"
        "with C++), and that build does not pass --compiler.\n"
        "MinGW-w64 is only worth trying as UCRT: MSYS2 ucrt64 or WinLibs UCRT.\n"
        "An MSVCRT gcc (MSYS2 mingw64, or old MinGW.org) does not match\n"
        "python.org's Universal CRT. Details: docs/cython.md\n"
    )


def _compiler_help(what: str) -> str:
    return (
        f"Unknown compiler: {what}.\n"
        "Leave --compiler off on Windows. setuptools then uses MSVC.\n"
        "  python setup_cython.py build_ext --inplace\n"
        "Unsupported alternative, MinGW-w64 UCRT only:\n"
        "  python setup_cython.py build_ext --inplace --compiler=mingw32\n"
        "Linux and macOS use the default unix compiler. Details: docs/cython.md\n"
    )


def main() -> None:
    try:
        from setuptools import setup
    except ImportError:
        raise SystemExit(install_hint("setuptools")) from None
    try:
        from Cython.Build import cythonize
    except ImportError:
        raise SystemExit(install_hint("Cython")) from None

    chosen = compiler_choice(sys.argv[1:])
    warning = compiler_warning(chosen)
    if warning:
        print(warning, file=sys.stderr)

    setup(
        name="magnum-opus-accel",
        ext_modules=cythonize(
            [
                "magnum_opus/noise.py",
                "magnum_opus/terrain.py",
                "magnum_opus/mesher.py",
                "magnum_opus/circuits.py",
                "magnum_opus/analog.py",
                "magnum_opus/lod.py",
                "magnum_opus/numeric.py",
            ],
            compiler_directives={
                "language_level": "3",
                "boundscheck": False,
                "wraparound": False,
            },
        ),
    )


if __name__ == "__main__":
    main()
