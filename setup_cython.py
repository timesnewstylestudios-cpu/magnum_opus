"""Optional Cython build for hot paths. The game does not require this.

    python -m pip install ".[cython]"
    python setup_cython.py build_ext --inplace

Python 3.12 virtual environments do not include setuptools. Importing it
fails with ModuleNotFoundError until the extra above is installed. The same
annotated Python modules are compiled in place. If the resulting extensions
are absent, CPython runs the pure-Python sources.
"""

from __future__ import annotations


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
        "Windows also needs the Microsoft C++ Build Tools (Desktop development\n"
        "with C++) before that build command. Details: docs/cython.md\n"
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
