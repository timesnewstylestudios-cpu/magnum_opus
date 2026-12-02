# Optional Cython

The game runs on CPython. Hot loops are written as straight-line, annotated
Python so Cython 3 can compile the same files:

- `magnum_opus/noise.py`
- `magnum_opus/terrain.py`
- `magnum_opus/mesher.py`
- `magnum_opus/circuits.py`
- `magnum_opus/analog.py`
- `magnum_opus/lod.py`

Each of those modules starts with `# cython: language_level=3`, which CPython
ignores.

To build the extensions:

```
pip install cython
python setup_cython.py build_ext --inplace
```

Import then prefers the compiled module over the `.py` source. If you delete
the extensions, the pure Python files are the implementation again. Tests and
`python -m magnum_opus` do not need this step.

`setup_cython.py` turns off bounds checks and wraparound for the compiled
build. The Python sources keep normal checks. Do not depend on a compiled
module for correctness: the tests run against the pure Python path.
