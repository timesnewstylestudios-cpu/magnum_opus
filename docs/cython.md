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
python -m pip install ".[cython]"
python setup_cython.py build_ext --inplace
```

`".[cython]"` installs setuptools and Cython. Python 3.12 virtual environments
ship neither, so `python setup_cython.py` used to die with
`ModuleNotFoundError: No module named 'setuptools'` before it could say what
to install. It now prints those two commands and exits. `accel` is the same
pair of packages under the older extra name.

### Windows

1. Install [Microsoft C++ Build Tools](https://visualstudio.microsoft.com/visual-cpp-build-tools/) and select the workload "Desktop development with C++".
2. From PowerShell or cmd, with the virtual environment activated:

```bat
py -3.12 -m venv .venv
.venv\Scripts\activate
python -m pip install -r requirements.txt
python -m pip install ".[cython]"
python setup_cython.py build_ext --inplace
```

The compiler step produces `.pyd` files next to the `.py` sources. Import
prefers those. Delete them to return to pure Python. Linux CI runs this
build after `pip install ".[cython]"` and then runs pytest against the
compiled modules.

Import then prefers the compiled module over the `.py` source. If you delete
the extensions, the pure Python files are the implementation again. Tests and
`python -m magnum_opus` do not need this step.

`setup_cython.py` turns off bounds checks and wraparound for the compiled
build. The Python sources keep normal checks. Do not depend on a compiled
module for correctness: the tests run against the pure Python path, and they
also passed here against the extensions.

The build needs a C compiler and Python's headers (`python3.12-dev` on
Debian). Nothing in the game imports Cython. If the `.so` files are absent,
imports load the `.py` files. `*.so` is gitignored.

## What the compile is worth

`python -m magnum_opus.bench_accel` times three workloads and prints whether
the loaded module is the `.py` or the `.so`. Best of three, this machine:

| Workload | Pure Python | Cython extension | Ratio |
| --- | --- | --- | --- |
| Mesh every chunk of a face-32 globe | 1.074 s | 0.931 s | 1.15× |
| 20-node resistor ladder, 2000 DC solves | 0.076 s | 0.063 s | 1.21× |
| 80-gate XOR chain, 40 settles | 0.002 s | 0.002 s | no measured difference |

The loops still allocate Python objects (lists, dicts, tuples), so compiling
them does not turn the solver into a C inner loop. A 15 to 20 percent gain
on the mesher and the nodal solve is the honest result. The gate settle is
too small to time. Do not quote a larger speedup from this build.
