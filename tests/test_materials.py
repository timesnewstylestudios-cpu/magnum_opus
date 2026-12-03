"""Material table: real quantities, stable ids, circuit tags."""

from magnum_opus.materials import AIR, MATERIALS, PALETTE_PAGES, WATER, circuit_kind, get_material


def test_ids_are_dense_and_unique():
    ids = sorted(MATERIALS)
    assert ids[0] == AIR
    assert ids == list(range(len(ids)))
    keys = [mat.key for mat in MATERIALS.values()]
    assert len(keys) == len(set(keys))


def test_physical_quantities_are_positive():
    for mat in MATERIALS.values():
        assert mat.density_kg_m3 > 0
        assert mat.resistivity_ohm_m > 0
        assert mat.cube_resistance_ohm == mat.resistivity_ohm_m
        if mat.melting_point_k is not None:
            assert mat.melting_point_k > 0
        assert mat.blurb
        assert mat.name


def test_known_conductors_and_insulators():
    from magnum_opus.materials import COPPER, QUARTZ, SILICON

    assert get_material(COPPER).resistivity_ohm_m < 1e-7
    assert get_material(QUARTZ).resistivity_ohm_m > 1e12
    # Intrinsic silicon sits between metals and quartz.
    silicon = get_material(SILICON).resistivity_ohm_m
    assert 1e2 < silicon < 1e5


def test_palette_covers_logic_devices():
    placed = {mat for page in PALETTE_PAGES for mat in page}
    for mat in MATERIALS.values():
        if mat.circuit:
            assert mat.id in placed
    # Hotbar rows are at most 9 wide.
    for page in PALETTE_PAGES:
        assert 1 <= len(page) <= 9


def test_air_is_not_a_circuit():
    assert circuit_kind(AIR) == ""
    assert get_material(AIR).solid is False


def test_water_is_translucent_and_still_stands():
    water = get_material(WATER)
    assert water.opaque is False
    assert water.solid is True
