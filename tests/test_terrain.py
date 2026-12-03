"""Terrain is deterministic and Earth-like in order, not in radius."""

from magnum_opus.config import FACE_SIZE, MANTLE_TOP, SEA_LEVEL, SHELL_DEPTH
from magnum_opus.materials import COAL, GOLD_ORE, GRASS, ICE, MANTLE, SAND, SNOW, STONE, WATER
from magnum_opus.terrain import generate_column, latitude_deg, material_at


def _args(mode="globe"):
    return dict(
        face_size=FACE_SIZE,
        depth=SHELL_DEPTH,
        sea_level=SEA_LEVEL,
        mantle_top=MANTLE_TOP,
        mode=mode,
    )


def test_same_seed_same_column():
    kwargs = _args()
    first = generate_column(1337, 4, 10, 12, **kwargs)
    second = generate_column(1337, 4, 10, 12, **kwargs)
    assert first == second
    assert len(first) == SHELL_DEPTH


def test_different_seed_changes_something():
    kwargs = _args()
    a = generate_column(1, 2, 3, 4, **kwargs)
    b = generate_column(2, 2, 3, 4, **kwargs)
    assert a != b


def test_mantle_is_inside_crust():
    column = generate_column(1337, 4, 16, 16, **_args())
    assert column[0] == MANTLE
    assert MANTLE in column[: MANTLE_TOP + 1]
    # Some non-mantle solid exists above the mantle.
    assert any(mat not in (MANTLE, WATER) and mat != 0 for mat in column[MANTLE_TOP + 1 :])


def test_gold_sits_deeper_than_coal():
    gold_d = []
    coal_d = []
    kwargs = _args()
    step = max(4, FACE_SIZE // 32)
    face = 0
    while face < 6:
        u = 0
        while u < FACE_SIZE:
            v = 0
            while v < FACE_SIZE:
                column = generate_column(1337, face, u, v, **kwargs)
                d = 0
                while d < SHELL_DEPTH:
                    if column[d] == GOLD_ORE:
                        gold_d.append(d)
                    elif column[d] == COAL:
                        coal_d.append(d)
                    d += 1
                v += step
            u += step
        face += 2
    assert gold_d and coal_d
    assert sum(gold_d) / len(gold_d) < sum(coal_d) / len(coal_d)


def test_poles_are_colder_than_the_equator():
    polar = 0
    polar_n = 0
    tropical = 0
    tropical_n = 0
    kwargs = _args()
    step = max(2, FACE_SIZE // 64)
    face = 0
    while face < 6:
        u = 0
        while u < FACE_SIZE:
            v = 0
            while v < FACE_SIZE:
                lat = latitude_deg(face, u, v, FACE_SIZE, "globe")
                column = generate_column(99, face, u, v, **kwargs)
                # Surface is the highest non-air, non-water voxel.
                d = SHELL_DEPTH - 1
                surface = STONE
                while d >= 0:
                    if column[d] not in (0, WATER):
                        surface = column[d]
                        break
                    d -= 1
                if lat >= 70:
                    polar_n += 1
                    if surface in (SNOW, ICE):
                        polar += 1
                elif lat <= 15:
                    tropical_n += 1
                    if surface in (GRASS, SAND):
                        tropical += 1
                v += step
            u += step
        face += 1
    assert polar_n > 0 and tropical_n > 0
    assert polar / polar_n > 0.8
    assert tropical / tropical_n > 0.8


def test_material_at_matches_column():
    pos = (1, 5, 6, 4)
    kwargs = _args()
    column = generate_column(7, pos[0], pos[1], pos[2], **kwargs)
    assert material_at(7, pos, **kwargs) == column[pos[3]]
