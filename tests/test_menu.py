"""Title, pause, and settings. No window."""

import json
from pathlib import Path

from magnum_opus.menu import Menu, list_saves, menu_png
from magnum_opus.settings import (
    Settings,
    config_dir,
    load_settings,
    radii_for,
    save_settings,
)


def test_default_radii_match_today():
    radii = radii_for(96)
    assert radii["lod_load"] == 96.0
    assert radii["full_load"] == 12.0
    assert abs(radii["view"] - 56.0) < 1.0e-9
    assert abs(radii["lod_unload"] - 128.0) < 1.0e-9
    assert abs(radii["full_unload"] - 20.0) < 1.0e-9
    assert abs(radii["unload"] - 84.0) < 1.0e-9
    wider = radii_for(192)
    assert wider["lod_load"] == 192.0
    assert wider["full_load"] == 24.0
    assert wider["view"] == 112.0
    assert radii_for(1)["lod_load"] == 32.0
    assert radii_for(9000)["lod_load"] == 512.0


def test_windows_config_uses_appdata():
    path = config_dir("win32", {"APPDATA": r"C:\Users\ada\AppData\Roaming"}, Path("/tmp"))
    assert path == Path(r"C:\Users\ada\AppData\Roaming") / "MagnumOpus"
    linux = config_dir("linux", {"XDG_CONFIG_HOME": "/tmp/xdg"}, Path("/home/ada"))
    assert linux == Path("/tmp/xdg/magnum-opus")


def test_settings_roundtrip_and_a_broken_file(tmp_path: Path):
    path = tmp_path / "settings.json"
    saved = save_settings(Settings(render_distance=144, fov=70, gamepad=False, sim_budget=96), path)
    assert saved == path
    loaded = load_settings(path)
    assert loaded.render_distance == 144
    assert loaded.fov == 70
    assert loaded.gamepad is False
    assert loaded.sim_budget == 96
    assert loaded.fullscreen is False
    path.write_text("{not json", encoding="utf-8")
    assert load_settings(path).render_distance == 96
    path.write_text(json.dumps({"render_distance": 4, "fov": 200, "sim_budget": "nope"}), encoding="utf-8")
    broken = load_settings(path)
    assert broken.render_distance == 96
    path.write_text(json.dumps({"render_distance": 4, "fov": 200, "sim_budget": 4}), encoding="utf-8")
    clamped = load_settings(path)
    assert clamped.render_distance == 32
    assert clamped.fov == 110
    assert clamped.sim_budget == 8


def test_menu_png_is_not_blank():
    raw = menu_png(Menu(Settings()).panel_text())
    assert raw[:8] == b"\x89PNG\r\n\x1a\n"
    from PIL import Image
    import io

    image = Image.open(io.BytesIO(raw))
    colors = image.getcolors(image.size[0] * image.size[1])
    assert colors is not None and len(colors) > 8


def test_title_new_world_and_pause():
    menu = Menu(Settings(), seed=1337, survival=False)
    assert menu.screen == "title"
    assert [row[1] for row in menu.rows()] == ["New world", "Load world", "Settings", "Quit"]
    menu.activate()
    assert menu.screen == "new"
    menu.adjust(1)
    assert menu.survival is True
    menu.move(1)
    menu.adjust(3)
    assert menu.seed == 1340
    menu.type_digit("2")
    assert menu.seed == 13402
    menu.move(1)
    assert menu.activate() == "start"
    menu.open_pause()
    assert [row[0] for row in menu.rows()] == ["resume", "settings", "save", "title"]
    assert menu.activate() == "resume"
    assert menu.screen == "play"


def test_settings_cycle_and_load_list(tmp_path: Path):
    menu = Menu(Settings())
    menu.move(2)
    menu.activate()
    assert menu.screen == "settings"
    assert menu.settings.render_distance == 96
    menu.adjust(1)
    assert menu.settings.render_distance == 144
    menu.adjust(-1)
    assert menu.settings.render_distance == 96
    menu.move(3)
    menu.activate()
    assert menu.settings.gamepad is False
    assert menu.back() == "back"
    assert menu.screen == "title"
    (tmp_path / "world.mop").write_bytes(b"x")
    (tmp_path / "other.mop").write_bytes(b"y")
    (tmp_path / "note.txt").write_text("no", encoding="utf-8")
    assert list_saves(tmp_path) == ["other.mop", "world.mop"]
    menu.saves = list_saves(tmp_path)
    menu.open("load")
    assert menu.activate() == "load-file"
    assert menu.chosen_save == "other.mop"
