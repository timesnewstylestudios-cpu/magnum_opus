"""Crystal scales, the solver reading, a voltage trace, and one spectral line."""

from magnum_opus.instruments import Scope, dopant_spacing_m, microscope, multimeter, spectrometer
from magnum_opus.materials import COPPER, DIRT, N_SILICON, SILICON
from magnum_opus.world import World


def test_silicon_cell_and_dopant_spacing():
    text = microscope(SILICON)
    assert "543.1 pm" in text
    assert "235.2 pm" in text
    doped = microscope(N_SILICON)
    gap = dopant_spacing_m()
    assert 40e-9 < gap < 50e-9
    assert "46.4 nm" in doped
    assert "No crystal model" in microscope(DIRT)


def test_multimeter_reads_a_marked_resistor():
    world = World(mode="flat", seed=1, face_size=8, depth=4, inner_radius=4.0, sea_level=0, mantle_top=0)
    pos = (0, 1, 1, 1)
    from magnum_opus.materials import RESISTOR

    world.set_block(pos, RESISTOR, sync=False)
    world.device_data[pos] = {"ohms": 1000.0}
    world.analog.voltage[pos] = 5.0
    world.analog.current[pos] = 0.005
    text = multimeter(world, pos)
    assert "5.000 V" in text
    assert "0.0050 A" in text
    assert "1000 ohm" in text


def test_scope_keeps_a_short_trace():
    scope = Scope(capacity=3)
    scope.sample(0.0, 0.0)
    scope.sample(0.1, 1.0)
    scope.sample(0.2, 2.0)
    scope.sample(0.3, 3.0)
    assert len(scope.samples) == 3
    assert scope.samples[0][1] == 1.0
    assert "3.000" in scope.text()


def test_spectrometer_names_the_copper_edge_and_refuses_dirt():
    assert "2.1 eV" in spectrometer(COPPER)
    assert "no line" in spectrometer(DIRT)
