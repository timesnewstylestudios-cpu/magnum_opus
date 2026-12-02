"""Optional Cython build for hot paths. The game does not require this.

    pip install cython
    python setup_cython.py build_ext --inplace

The same annotated Python modules are compiled in place. If the resulting
extensions are absent, CPython runs the pure-Python sources.
"""

from setuptools import setup

try:
    from Cython.Build import cythonize
except ImportError as exc:  # pragma: no cover
    raise SystemExit(
        "Cython is not installed. The game runs without it: python -m magnum_opus"
    ) from exc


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
