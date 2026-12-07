# Distance terrain

A chunk does not have to be meshed at full resolution to be visible. Each
column chunk keeps a summary: for every column, the top solid material and
its depth. That summary is written under `cache/lod/<seed>/` as a small
binary file, stamped with the edits in that chunk so a mined block does not
come back from the cache.

## Rings

| Distance | What is drawn |
| --- | --- |
| Inside 12 m | Full chunk meshes. They unload past 20 m, so a ring does not thrash. |
| Next band | Summary downsampled 2×, greedy-meshed. These are requested after the far ring. |
| Farther, out to the limb | 4×, then 8×. The far ring is built first so the horizon is up before the near chunks finish. |

The coarse top stays one height, so a tree does not tent the rectangle.
On a chunk border the skirt drops to the neighbour's ground when that
ground is lower, and otherwise only 0.2 m. The normal is the wall's own
cross product. A 2× ring against a 4× ring can still leave a sliver where
the coarser edge is one straight segment and the finer edge bends. Full
chunks are not greedy-merged: on the globe those quads are not coplanar.

## Culling

The horizon angle is `acos(R / (R + h))`. A chunk whose radial direction sits
past that angle, plus a small margin, is not drawn. From the surface of the
64 m sea-level globe that angle is about 15 m of ground, so the coarse rings
are a thin band at the limb until you fly. From altitude the limb moves out
and the 2× / 4× / 8× rings fill it. The back of the planet is the same test.
Chunks behind the look direction are dropped, except the ground underfoot.

## Loading

The queue is a heap. Score is distance, minus a bonus for being in front of
the camera, minus a bonus along the velocity, so the loader prefetches where
you are going. Two worker threads build meshes. The client uploads only until
a 4 ms budget is spent that frame. `python -m magnum_opus.bench` prints the
old full-view numbers and the LOD first-view time, the slowest chunk, and the
mesh bytes.
