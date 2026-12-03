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

### Windows (supported): MSVC

The supported Windows compiler is the
[Microsoft C++ Build Tools](https://visualstudio.microsoft.com/visual-cpp-build-tools/)
workload "Desktop development with C++". setuptools finds `cl.exe` on its
own. Do not pass `--compiler`.

1. Install the Build Tools and select that workload.
2. Open a normal PowerShell or cmd. If `cl` is not on `PATH`, open the
   "x64 Native Tools Command Prompt" (or the Developer PowerShell) that the
   installer adds, so the Visual Studio environment is set.
3. With the virtual environment activated:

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
compiled modules. That job uses gcc, not MSVC. The Windows compiler itself
is not exercised in CI.

### WSL2 and gcc

A WSL2 distro builds the same way as Linux. The result is a Linux `.so`
for the Python inside WSL. Windows `python.exe` does not load it.

```bash
sudo apt install python3.12-dev gcc
python3 -m pip install ".[cython]"
python3 setup_cython.py build_ext --inplace
```

### MinGW-w64 UCRT (unsupported)

```bat
python setup_cython.py build_ext --inplace --compiler=mingw32
```

`setup_cython.py` forwards `--compiler` to setuptools unchanged, either as
`--compiler=mingw32` or as `--compiler mingw32`. `mingw32` is the name
setuptools uses for 64-bit gcc as well. The script prints a warning and
still builds. Any other name is rejected before Cython runs.

This path is unsupported. It is not what CI runs, and it was not built on
a Windows machine here. Known caveats:

- Only an UCRT toolchain matches python.org's Universal CRT. That is MSYS2's
  `ucrt64` environment, or a WinLibs UCRT build. MSYS2 `mingw64` / `mingw32`
  (MSVCRT) and the old MinGW.org gcc link a different C runtime. The `.pyd`
  then fails to link, or crashes on import.
- Run the build from that UCRT shell so its `gcc` is first on `PATH`. Do not
  mix it with a Developer Command Prompt that also exposes `cl`.
- python.org does not ship `libpython312.a`. The mingw32 linker asks for
  `-lpython312`. Generate an import library from `python312.dll` (`gendef`,
  then `dlltool -d python312.def -l libpython312.a`) and put it where the
  linker searches. Otherwise the link stops at `cannot find -lpython312`.
- Some setuptools releases still pass `-mno-cygwin`, which current gcc
  rejects. When the build stops there, use MSVC.
- A `.pyd` from this toolchain is untested. If import fails, delete the
  `.pyd` files and rebuild with MSVC.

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
