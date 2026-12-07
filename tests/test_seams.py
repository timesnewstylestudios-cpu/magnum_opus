"""LOD chunks share border vertices. Water is drawn after the solid under it."""

from magnum_opus.lod import mesh_heightfield, summarize_chunk
from magnum_opus.materials import AIR, STONE, WATER
from magnum_opus.mesher import mesh_chunk
from magnum_opus.textures import TILES_X, TILES_Y, build_atlas
from magnum_opus.world import World


def _ys(mesh, axis: int, value: float, along: float) -> list[float]:
    vertices = mesh[0]
    found = []
    index = 0
    while index < len(vertices):
        point = (vertices[index], vertices[index + 1], vertices[index + 2])
        other = [point[i] for i in range(3) if i != axis]
        if abs(point[axis] - value) < 1.0e-5 and abs(other[1] - along) < 1.5:
            found.append(point[1] if axis != 1 else point[0])
        index += 3
    return found


def test_adjacent_lod_chunks_use_the_same_border():
    world = World(mode="flat", seed=3, face_size=32, depth=8, inner_radius=8.0, sea_level=1, mantle_top=0)
    # A tall column on chunk 0's +U edge. The next chunk is lower. The taller
    # skirt has to reach the lower top, or the sky shows through the step.
    world.set_block((0, 7, 3, 6), STONE, sync=False)
    _w, _h, _rgba, tile_of, _lamp = build_atlas()
    left_m, left_h = summarize_chunk(world, 0, 0, 0)
    right_m, right_h = summarize_chunk(world, 0, 1, 0)
    left = mesh_heightfield(world, 0, 0, 0, left_m, left_h, 4, tile_of, TILES_X, TILES_Y)
    right = mesh_heightfield(world, 0, 1, 0, right_m, right_h, 4, tile_of, TILES_X, TILES_Y)
    edge = 8 * world.block_size
    left_ys = _ys(left, 0, edge, 3.0 * world.block_size)
    right_ys = _ys(right, 0, edge, 3.0 * world.block_size)
    assert left_ys and right_ys
    assert min(left_ys) <= max(right_ys) + 0.25
    assert min(right_ys) <= max(left_ys) + 0.25


def test_solid_under_water_is_emitted_before_the_surface():
    world = World(mode="flat", seed=1, face_size=16, depth=6, inner_radius=4.0, sea_level=0, mantle_top=0)
    world.set_block((0, 2, 2, 1), STONE, sync=False)
    world.set_block((0, 2, 2, 2), WATER, sync=False)
    world.set_block((0, 2, 2, 3), AIR, sync=False)
    _w, _h, _rgba, tile_of, lamp = build_atlas()
    vertices, _normals, _uvs, colors, _indices = mesh_chunk(world, (0, 0, 0, 0), tile_of, TILES_X, TILES_Y, lamp)
    first_water = None
    last_solid = None
    index = 0
    while index < len(colors):
        vertex = index // 4
        if colors[index + 3] < 0.99:
            if first_water is None:
                first_water = vertex
        else:
            last_solid = vertex
        index += 4
    assert first_water is not None and last_solid is not None
    assert last_solid < first_water
    saw_seabed = False
    index = 0
    while index < first_water * 3:
        y = vertices[index + 1]
        x = vertices[index]
        if abs(y - 2.0) < 1.0e-6 and 2.0 <= x <= 3.0:
            saw_seabed = True
        index += 3
    assert saw_seabed
    saw_surface = False
    index = first_water * 3
    while index < len(vertices):
        if abs(vertices[index + 1] - 3.0) < 1.0e-6:
            saw_surface = True
        index += 3
    assert saw_surface
