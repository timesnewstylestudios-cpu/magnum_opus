"""Desktop client. Ursina is imported here, and only when the game starts.

Headless tests never import this module's Ursina symbols: ``main`` loads the
engine after parsing arguments, and after the offscreen/audio config is set.
"""

from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

from magnum_opus.adder import find_stamp_origin, set_inputs, stamp_world
from magnum_opus.astronomy import clock_hms, day_of_year, sun_direction
from magnum_opus.config import (
    DEFAULT_SAVE_NAME,
    DEFAULT_SEED,
    DEFAULT_TIME_SCALE,
    EYE_HEIGHT,
    FLY_SPEED,
    GRAVITY,
    SAVE_DIR_NAME,
    SIM_TICK_HZ,
    UPLOAD_BUDGET_S,
    WALK_SPEED,
)
from magnum_opus.coords import DIR_NAMES
from magnum_opus.flight import Flyer
from magnum_opus.geom import add, dot, length, mul, normalize, sub
from magnum_opus.input_map import GAMEPAD_BUTTONS, apply_deadzone, trigger_down
from magnum_opus.menu import Menu, list_saves, menu_png
from magnum_opus.settings import load_settings, radii_for, save_settings
from magnum_opus.inventory import Inventory
from magnum_opus.materials import (
    AIR,
    CAPACITOR,
    FURNACE,
    PALETTE_PAGES,
    ELECTRON_MICROSCOPE,
    MULTIMETER,
    OSCILLOSCOPE,
    PROBE,
    RESISTOR,
    SPECTROMETER,
    SWITCH,
    TERMINAL,
    WHEAT,
    WORKBENCH,
    get_material,
)
from magnum_opus.programs import ADD_TWO_SWITCHES, COUNTER_TO_LAMPS
from magnum_opus.stream import ChunkStreamer
from magnum_opus.terminal import TerminalSession
from magnum_opus.savefile import SaveError, dumps, loads
from magnum_opus.textures import TILES_X, TILES_Y, build_atlas, encode_png
from magnum_opus.world import World, world_from_state


def _parse(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="magnum_opus", description="Magnum Opus, a science voxel game")
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--flat", action="store_true", help="wrapping flat world instead of the globe")
    parser.add_argument("--time-scale", type=float, default=DEFAULT_TIME_SCALE, help="1 is a real Earth day")
    parser.add_argument("--save", type=str, default="", help="load this .mop file on startup")
    parser.add_argument("--screenshot-dir", type=str, default="", help="render a few views and exit")
    parser.add_argument("--survival", action="store_true", help="start in survival instead of creative")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = _parse(argv)
    from panda3d.core import loadPrcFileData

    loadPrcFileData("", "audio-library-name null")
    loadPrcFileData("", "notify-level-audio error")
    if args.screenshot_dir:
        loadPrcFileData("", "win-size 1280 720")
        loadPrcFileData("", "window-type offscreen")
        loadPrcFileData("", "framebuffer-hardware false")

    from ursina import Entity, Mesh, Text, Ursina, Vec3, application, camera, color, destroy, held_keys, mouse, window
    from ursina.shader import Shader

    app = Ursina(
        title="Magnum Opus",
        fullscreen=False,
        borderless=False,
        size=(1280, 720),
        vsync=False,
        development_mode=False,
        show_ursina_splash=False,
        window_type="offscreen" if args.screenshot_dir else "onscreen",
    )
    window.exit_button.visible = False
    window.fps_counter.enabled = not args.screenshot_dir
    camera.fov = 80
    camera.clip_plane_near = 0.08
    camera.clip_plane_far = 500

    game = Client(args, Shader, Mesh, Entity, Text, Vec3, color, destroy, held_keys, mouse, window, camera, application)
    game.bootstrap()
    app.run()
    return 0


class Client:
    """The playable client. Constructed after Ursina exists."""

    def __init__(self, args, Shader, Mesh, Entity, Text, Vec3, color, destroy, held_keys, mouse, window, camera, application) -> None:
        self.args = args
        self.Shader = Shader
        self.Mesh = Mesh
        self.Entity = Entity
        self.Text = Text
        self.Vec3 = Vec3
        self.color = color
        self.destroy = destroy
        self.held_keys = held_keys
        self.mouse = mouse
        self.window = window
        self.camera = camera
        self.application = application
        self.world: World | None = None
        self.flyer: Flyer | None = None
        self.inventory = Inventory(creative=True)
        self.page = 0
        self.slot = 0
        self.roll = 0
        self.cooldown = 0.0
        self.help_on = True
        self.encyclopedia = False
        self.enc_page = 0
        self.message = ""
        self.message_t = 0.0
        self.sim_acc = 0.0
        self.lamp_cache: dict = {}
        self.chunks: dict = {}
        self.atlas = None
        self.tile_of: dict = {}
        self.lamp_tile = 0
        self.shader = None
        self.hud_slots: list = []
        self.hud_labels: list = []
        self.hud_text = None
        self.crosshair = None
        self.frame = 0
        self.pad_prev: set[str] = set()
        self.trigger_prev = {"place": False, "break": False}
        self.driver = None
        self.streamer = None
        self.terminal_pos = None
        self.terminal_session = None
        self.terminal_panel = None
        self.terminal_text = None
        self.workbench_pos = None
        self.smelt_cursor = 0
        self.break_cell = None
        self.break_t = 0.0
        self._stream_pos = None
        self.library = None
        self.shot_caption = ""
        self.body = None
        from magnum_opus.instruments import Scope

        self.scope = Scope()
        self.settings = load_settings()
        self.menu = Menu(self.settings, seed=getattr(args, "seed", DEFAULT_SEED), survival=bool(getattr(args, "survival", False)))
        self.menu_bg = None
        self.menu_text = None

    def bootstrap(self) -> None:
        self.settings = load_settings()
        self.menu = Menu(self.settings, seed=self.args.seed, survival=bool(self.args.survival))
        self.menu.saves = list_saves(Path(SAVE_DIR_NAME))
        self._build_texture()
        self._build_shader()
        self._build_hud()
        self._build_menu()
        self._apply_settings()
        if self.args.screenshot_dir or self.args.save:
            self._load_world()
            self._finish_world()
            if self.args.screenshot_dir:
                self.menu.screen = "title"
                self.menu.stack = ["title"]
                self._show_menu()
            else:
                self.menu.screen = "play"
                self.menu.stack = []
                self._hide_menu()
                self.mouse.locked = True
        else:
            self.menu.screen = "title"
            self.menu.stack = ["title"]
            self._show_menu()
            self.mouse.locked = False
        self.driver = self.Entity(ignore_paused=True)
        self.driver.update = self._update
        self.driver.input = self._input
        if self.world is not None and self.menu.screen == "play":
            self._say("Survival. G toggles creative. H toggles help." if self.world.survival else "Creative mode. G toggles survival. H toggles help.")

    def _finish_world(self) -> None:
        assert self.world is not None
        self.world.sim_budget = int(self.settings.sim_budget)
        if self.streamer is not None:
            self.streamer.close()
        for entity in list(self.chunks.values()):
            self.destroy(entity)
        self.chunks.clear()
        self.streamer = ChunkStreamer(
            self.world, self.tile_of, TILES_X, TILES_Y, self.lamp_tile, background=not self.args.screenshot_dir
        )
        self.streamer.apply_radii(radii_for(self.settings.render_distance))
        eye, heading = self.world.spawn_pose()
        self.flyer = Flyer(eye, heading, pitch=-0.15, flying=True)
        self._warm_view(eye, limit=16)

    def _leave_world(self) -> None:
        if self.terminal_session is not None:
            self._close_terminal()
        if self.streamer is not None:
            self.streamer.close()
            self.streamer = None
        for entity in list(self.chunks.values()):
            self.destroy(entity)
        self.chunks.clear()
        self.world = None
        self.flyer = None
        self.body = None
        self.workbench_pos = None

    def _apply_settings(self) -> None:
        item = self.settings.clamped()
        self.settings.render_distance = item.render_distance
        self.settings.fov = item.fov
        self.settings.mouse_sensitivity = item.mouse_sensitivity
        self.settings.gamepad = item.gamepad
        self.settings.sim_budget = item.sim_budget
        self.settings.fullscreen = item.fullscreen
        self.camera.fov = self.settings.fov
        if self.world is not None:
            self.world.sim_budget = int(self.settings.sim_budget)
        if self.streamer is not None:
            self.streamer.apply_radii(radii_for(self.settings.render_distance))
        if not self.args.screenshot_dir:
            try:
                self.window.fullscreen = bool(self.settings.fullscreen)
            except Exception:
                pass

    def _build_menu(self) -> None:
        # The menu is drawn with the same Text node as the HUD. A second
        # Text, and an untextured UI quad, both screenshot as a flat colour
        # in the offscreen window. The shot files are written from menu_png.
        self.menu_panels = []
        self.menu_bg = None
        self.menu_text = None
        self._menu_stamp = ""

    def _show_menu(self) -> None:
        for panel in getattr(self, "menu_panels", []):
            panel.enabled = False
        if self.menu_text is not None:
            self.menu_text.enabled = False
        if self.crosshair is not None:
            self.crosshair.enabled = False
        if self.hud_text is not None:
            self.hud_text.enabled = False
        for slot in self.hud_slots:
            slot.enabled = False
        self._refresh_menu()

    def _hide_menu(self) -> None:
        for panel in getattr(self, "menu_panels", []):
            panel.enabled = False
        if self.menu_text is not None:
            self.menu_text.enabled = False
        if self.crosshair is not None:
            self.crosshair.enabled = True
        if self.hud_text is not None:
            self.hud_text.enabled = True
        for slot in self.hud_slots:
            slot.enabled = True

    def _refresh_menu(self) -> None:
        if self.hud_text is None or self.menu.screen == "play":
            return
        self.hud_text.enabled = True
        self.hud_text.position = (-0.55, 0.34)
        self.hud_text.scale = 1
        self.hud_text.color = self.color.rgba(236, 242, 220, 255)
        self.hud_text.text = self.menu.panel_text()

    def _write_menu_shot(self, path: Path) -> None:
        """Write the menu image. The offscreen window drops UI text."""
        import io

        from PIL import Image

        panel = Image.open(io.BytesIO(menu_png(self.menu.panel_text()))).convert("RGB")
        canvas = Image.new("RGB", (1280, 720), (6, 10, 14))
        fitted = panel.copy()
        fitted.thumbnail((1200, 680), Image.Resampling.NEAREST)
        canvas.paste(fitted, ((1280 - fitted.width) // 2, (720 - fitted.height) // 2))
        canvas.save(path)
        print("screenshot", path)

    def _begin_new_world(self) -> None:
        from magnum_opus.physiology import Body

        mode = "flat" if self.args.flat else "globe"
        self.world = World(seed=int(self.menu.seed), mode=mode)
        self.world.time_scale = self.args.time_scale
        self.world.survival = bool(self.menu.survival)
        self._pending_player = None
        self.inventory.creative = not self.world.survival
        self.inventory.counts = {}
        self.body = Body()
        self._finish_world()
        self.menu.screen = "play"
        self.menu.stack = []
        self._hide_menu()
        if not self.args.screenshot_dir:
            self.mouse.locked = True
        self._say("Survival. G toggles creative. H toggles help." if self.world.survival else "Creative mode. G toggles survival. H toggles help.")

    def _begin_load(self, name: str) -> None:
        path = Path(SAVE_DIR_NAME) / name
        try:
            state = loads(path.read_bytes())
            self.world, player = world_from_state(state)
        except (OSError, SaveError) as exc:
            self._say(str(exc))
            return
        self._pending_player = player
        self.inventory.creative = not self.world.survival
        self.inventory.counts = dict(self.world.item_counts)
        from magnum_opus.physiology import Body

        self.body = Body()
        if "energy_j" in player:
            self.body.energy_j = float(player["energy_j"])
            self.body.temp_c = float(player.get("body_c", self.body.temp_c))
        self._finish_world()
        self.menu.screen = "play"
        self.menu.stack = []
        self._hide_menu()
        if not self.args.screenshot_dir:
            self.mouse.locked = True
        self._say(f"Loaded {path.name}")

    def _open_pause(self) -> None:
        self.menu.open_pause()
        self.mouse.locked = False
        self._show_menu()

    def _menu_action(self, action: str) -> None:
        if action == "quit":
            self.application.quit()
        elif action == "start":
            self._begin_new_world()
        elif action == "resume":
            self._hide_menu()
            if not self.args.screenshot_dir:
                self.mouse.locked = True
        elif action == "save-world":
            if self.world is not None:
                self._save()
        elif action == "to-title":
            self._leave_world()
            self._show_menu()
        elif action == "load-file":
            self._begin_load(self.menu.chosen_save)
        elif action == "refresh-saves":
            self.menu.saves = list_saves(Path(SAVE_DIR_NAME))
        elif action in ("changed", "back"):
            self._apply_settings()
            save_settings(self.settings)
        self._refresh_menu()

    def _menu_key(self, key: str) -> None:
        menu = self.menu
        if key in ("up arrow", "w"):
            menu.move(-1)
        elif key in ("down arrow", "s"):
            menu.move(1)
        elif key in ("left arrow", "a", "[", "left bracket"):
            menu.adjust(-1 if key not in ("[", "left bracket") else -2)
            self._apply_settings()
        elif key in ("right arrow", "d", "]", "right bracket"):
            menu.adjust(1 if key not in ("]", "right bracket") else 2)
            self._apply_settings()
        elif key in ("enter", "space"):
            self._menu_action(menu.activate())
        elif key == "escape":
            if menu.screen == "pause":
                self._menu_action("resume")
            elif menu.screen != "title":
                self._menu_action(menu.back())
        elif key == "backspace":
            menu.backspace_seed()
        elif len(key) == 1 and key.isdigit():
            menu.type_digit(key)
        self._refresh_menu()

    def _menu_frame(self) -> None:
        pad = self._gamepad(dispatch=False)
        if pad is not None:
            for action in pad["edges"]:
                if action == "time_faster":
                    self.menu.move(-1)
                elif action == "time_slower":
                    self.menu.move(1)
                elif action == "palette_prev":
                    self.menu.adjust(-1)
                    self._apply_settings()
                elif action == "palette_next":
                    self.menu.adjust(1)
                    self._apply_settings()
                elif action == "radial_out":
                    self._menu_action(self.menu.activate())
                elif action == "radial_in":
                    if self.menu.screen == "pause":
                        self._menu_action("resume")
                    else:
                        self._menu_action(self.menu.back())
        self._refresh_menu()

    def _load_world(self) -> None:
        if self.args.save:
            state = loads(Path(self.args.save).read_bytes())
            self.world, player = world_from_state(state)
            # Player is applied after the flyer exists; stash it.
            self._pending_player = player
        else:
            mode = "flat" if self.args.flat else "globe"
            self.world = World(seed=self.args.seed, mode=mode)
            self.world.time_scale = self.args.time_scale
            self._pending_player = None
        assert self.world is not None
        if self.args.survival:
            self.world.survival = True
        self.inventory.creative = not self.world.survival
        self.inventory.counts = dict(self.world.item_counts)
        from magnum_opus.physiology import Body

        self.body = Body()

    def _build_texture(self) -> None:
        from panda3d.core import Filename, PNMImage, Texture

        width, height, rgba, self.tile_of, self.lamp_tile = build_atlas()
        folder = Path(".cache")
        folder.mkdir(exist_ok=True)
        path = folder / "atlas.png"
        path.write_bytes(encode_png(width, height, rgba))
        image = PNMImage()
        if not image.read(Filename.fromOsSpecific(str(path.resolve()))):
            raise RuntimeError(f"could not read atlas {path}")
        tex = Texture("magnum_atlas")
        tex.load(image)
        tex.setMagfilter(Texture.FT_nearest)
        tex.setMinfilter(Texture.FT_nearest)
        tex.setWrapU(Texture.WM_clamp)
        tex.setWrapV(Texture.WM_clamp)
        self.atlas = tex

    def _build_shader(self) -> None:
        self.shader = self.Shader(
            name="magnum_planet",
            language=self.Shader.GLSL,
            vertex="""
#version 140
uniform mat4 p3d_ModelViewProjectionMatrix;
in vec4 p3d_Vertex;
in vec3 p3d_Normal;
in vec2 p3d_MultiTexCoord0;
in vec4 p3d_Color;
out vec2 uvs;
out vec3 nrm;
out vec4 vertex_color;
void main() {
    gl_Position = p3d_ModelViewProjectionMatrix * p3d_Vertex;
    uvs = p3d_MultiTexCoord0;
    nrm = p3d_Normal;
    vertex_color = p3d_Color;
}
""",
            fragment="""
#version 140
uniform sampler2D p3d_Texture0;
uniform vec3 sun_dir;
uniform vec3 sun_color;
uniform vec3 ambient;
in vec2 uvs;
in vec3 nrm;
in vec4 vertex_color;
out vec4 fragColor;
void main() {
    vec3 n = nrm;
    float len_n = length(n);
    if (len_n < 1e-4) {
        n = vec3(0.0, 1.0, 0.0);
    } else {
        n = n / len_n;
    }
    vec3 sun = normalize(sun_dir);
    float front = max(dot(n, sun), 0.0);
    float back = max(dot(-n, sun), 0.0);
    float ndl = max(front, back * 0.45);
    vec3 tint = min(vertex_color.rgb, vec3(1.0));
    vec3 emission = max(vertex_color.rgb - vec3(1.0), vec3(0.0));
    vec3 albedo = texture(p3d_Texture0, uvs).rgb * tint;
    vec3 lit = albedo * (ambient + sun_color * ndl) + emission;
    fragColor = vec4(lit, vertex_color.a);
}
""",
        )

    def _warm_plan(self, limit: int = 80) -> None:
        """Build the priority list (full near, LOD far) on this thread."""
        assert self.streamer is not None and self.flyer is not None and self.world is not None
        up = self.world.up_at(self.flyer.pos) if self.world.mode == "globe" else (0.0, 1.0, 0.0)
        forward = self.flyer.forward(up)
        jobs = self.streamer.plan(self.flyer.pos, forward, (0.0, 0.0, 0.0))
        # Far rings are first in the plan. A wide shot also needs the ground
        # the camera is aimed at, which is the near end of that list.
        if len(jobs) > limit:
            take = jobs[:24] + jobs[-limit:]
        else:
            take = jobs[:limit]
        self.streamer.sync_build(take)
        for key in take:
            if key and key[0] == "lod" and self._full_covers(key):
                continue
            self._upload_cached(key)

    def _warm_view(self, xyz: tuple, limit: int = 80) -> None:
        """Mesh the nearest chunks on this thread so a view is not empty."""
        assert self.streamer is not None
        keys = self.streamer.desired(xyz)[:limit]
        self.streamer.sync_build(keys)
        for key in keys:
            self._upload_cached(key)

    def _upload_cached(self, key: tuple) -> None:
        assert self.streamer is not None
        mesh = self.streamer.cache.get(key)
        if mesh is None:
            return
        vertices, normals, uvs, colors, indices = mesh
        old = self.chunks.pop(key, None)
        if old is not None:
            self.destroy(old)
        if not indices:
            return
        model = self.Mesh(vertices=vertices, normals=normals, uvs=uvs, colors=colors, triangles=indices)
        entity = self.Entity(model=model, shader=self.shader, double_sided=True)
        entity.setTexture(self.atlas)
        try:
            from panda3d.core import TransparencyAttrib

            translucent = False
            sample = 3
            while sample < len(colors):
                if colors[sample] < 0.99:
                    translucent = True
                    break
                sample += 4
            if translucent:
                # Water after the opaque chunks. Depth write stays on so the
                # surface still occludes what is behind it.
                entity.setTransparency(TransparencyAttrib.MAlpha)
                entity.setBin("transparent", 10)
                entity.setDepthWrite(True)
            else:
                entity.setBin("opaque", 0)
        except Exception:
            pass
        self.chunks[key] = entity
        if not key or key[0] != "lod":
            stale = [
                other
                for other in list(self.chunks)
                if other and other[0] == "lod" and len(key) == 4 and other[1] == key[0] and other[2] == key[1] and other[3] == key[2]
            ]
            for other in stale:
                self.destroy(self.chunks.pop(other))
        self._push_light(entity)

    def _remesh(self, key: tuple) -> None:
        from magnum_opus.mesher import mesh_chunk

        assert self.world is not None and self.streamer is not None
        self.streamer.invalidate(key)
        vertices, normals, uvs, colors, indices = mesh_chunk(
            self.world, key, self.tile_of, TILES_X, TILES_Y, self.lamp_tile
        )
        self.streamer.cache[key] = (vertices, normals, uvs, colors, indices)
        self.streamer.dirty.discard(key)
        if len(key) == 4:
            face, cu, cv, _cd = key
            for level in (2, 4, 8):
                self.streamer.invalidate(("lod", face, cu, cv, level))
        self._upload_cached(key)

    def _push_light(self, entity=None) -> None:
        assert self.world is not None
        sun = sun_direction(self.world.time_s)
        targets = self.chunks.values() if entity is None else (entity,)
        for ent in targets:
            ent.set_shader_input("sun_dir", self.Vec3(*sun))
            ent.set_shader_input("sun_color", self.Vec3(1.05, 0.98, 0.88))
            ent.set_shader_input("ambient", self.Vec3(0.16, 0.17, 0.20))

    def _build_hud(self) -> None:
        # A quad on camera.ui is enormous because the UI root is scaled.
        # A one-character plus stays a few pixels wide.
        if not self.args.screenshot_dir:
            self.crosshair = self.Text(
                parent=self.camera.ui,
                text="+",
                origin=(0, 0),
                position=(0, 0),
                scale=1,
                color=self.color.rgba(255, 255, 255, 220),
            )
        self.hud_text = self.Text(
            parent=self.camera.ui,
            text="",
            position=(-0.86, 0.47),
            scale=0.72,
            origin=(-0.5, 0.5),
            color=self.color.rgba(240, 244, 248, 255),
        )
        self.hud_slots = []
        self.hud_labels = []
        i = 0
        while i < 9:
            slot = self.Entity(
                parent=self.camera.ui,
                model="quad",
                color=self.color.rgba(20, 24, 28, 180),
                scale=(0.055, 0.075),
                position=(-0.36 + i * 0.09, -0.42),
            )
            label = self.Text(
                parent=slot,
                text=str(i + 1),
                origin=(0, 0),
                scale=(8, 6),
                color=self.color.white,
            )
            self.hud_slots.append(slot)
            self.hud_labels.append(label)
            i += 1

    # --- frame -----------------------------------------------------------

    def _update(self) -> None:
        self.frame += 1
        if self._pending_player and self.flyer is not None:
            self._apply_player(self._pending_player)
            self._pending_player = None
        if self.args.screenshot_dir:
            self._screenshot_frame()
            return
        if self.menu.screen != "play" or self.world is None or self.flyer is None:
            self._menu_frame()
            return
        self._play_frame()

    def _play_frame(self) -> None:
        from ursina import time as utime

        dt = utime.dt if utime.dt else 1.0 / 60.0
        if dt > 0.05:
            dt = 0.05
        assert self.world is not None and self.flyer is not None
        self.world.time_s += dt * self.world.time_scale
        if self.terminal_session is None:
            self._look(dt)
            self._move(dt)
        self._aim_camera()
        self._sim(dt)
        self._tick_furnaces(dt)
        if self.world.survival and self.body is not None:
            self.body.tick(dt, self._air_c())
        self._run_terminal()
        self._tick_plants(dt)
        self._sample_scope()
        self._flush_meshes()
        self._stream(dt)
        self._sky()
        self._push_light()
        self._hud()
        if self.cooldown > 0:
            self.cooldown -= dt
        if self.message_t > 0:
            self.message_t -= dt
        self._mouse_actions(dt)

    def _look(self, dt: float) -> None:
        assert self.flyer is not None and self.world is not None
        if self.encyclopedia:
            return
        up = self.world.up_at(self.flyer.pos)
        mx, my = apply_deadzone(self.mouse.velocity[0], self.mouse.velocity[1], deadzone=0.0)
        pad = self._gamepad()
        if pad is not None:
            mx += pad["yaw"] * 1.6 * dt * 60.0
            my += pad["pitch"] * 1.6 * dt * 60.0
        # Ursina reports mouse velocity in a window fraction. Scale to radians.
        # Sensitivity 90 is the previous fixed scale.
        scale = self.settings.mouse_sensitivity / 90.0
        yaw = -mx * math.radians(70) * scale
        pitch = my * math.radians(70) * scale
        self.flyer.look(yaw, pitch, up)

    def _move(self, dt: float) -> None:
        assert self.flyer is not None and self.world is not None
        keys = self.held_keys
        strafe = (1.0 if keys["d"] else 0.0) - (1.0 if keys["a"] else 0.0)
        forward = (1.0 if keys["w"] else 0.0) - (1.0 if keys["s"] else 0.0)
        vertical = (1.0 if keys["space"] else 0.0) - (1.0 if keys["shift"] or keys["control"] else 0.0)
        pad = self._gamepad()
        if pad is not None:
            strafe += pad["strafe"]
            forward += pad["forward"]
            if "radial_out" in pad["held"]:
                vertical += 1.0
            if "radial_in" in pad["held"]:
                vertical -= 1.0
        up = None if self.world.mode == "globe" else (0.0, 1.0, 0.0)
        if self.flyer.flying:
            self.flyer.integrate_fly(strafe, vertical, forward, dt, FLY_SPEED, self.world.inner_radius + 1.2, up)
        else:
            delta = self.flyer.integrate_walk(strafe, forward, dt, WALK_SPEED, GRAVITY, up)
            target = add(self.flyer.pos, delta)
            ground = self.world.support_radius(target, EYE_HEIGHT)
            if self.world.mode == "globe":
                radius = length(target)
                if ground is not None and radius <= ground:
                    self.flyer.vertical_speed = 0.0
                    target = mul(normalize(target), ground)
                self.flyer.relocate(target)
            else:
                if ground is not None and target[1] <= ground:
                    self.flyer.vertical_speed = 0.0
                    target = (target[0], ground, target[2])
                self.flyer.relocate_flat(target)

    def _aim_camera(self) -> None:
        assert self.flyer is not None and self.world is not None
        from panda3d.core import NodePath

        up = self.world.up_at(self.flyer.pos) if self.world.mode == "globe" else (0.0, 1.0, 0.0)
        forward = self.flyer.forward(up)
        eye = self.flyer.pos
        self.camera.position = self.Vec3(*eye)
        target = self.Vec3(*(eye[i] + forward[i] for i in range(3)))
        NodePath.look_at(self.camera, target, self.Vec3(*up))

    def _sim(self, dt: float) -> None:
        assert self.world is not None
        self.sim_acc += dt
        step = 1.0 / SIM_TICK_HZ
        while self.sim_acc >= step:
            self.sim_acc -= step
            self.world.tick_rc(step)
            self.world.circuit.tick()
            self._clock_cpu()
        for pos, comp in self.world.circuit.components.items():
            if comp.kind != "lamp":
                continue
            lit = self.world.circuit.lamp_on(pos)
            if self.lamp_cache.get(pos) != lit:
                self.lamp_cache[pos] = lit
                self.world.dirty_chunks.add(self.world.chunk_key(pos))

    def _sample_scope(self) -> None:
        if self.world is None or self._selected() != OSCILLOSCOPE:
            return
        hit = self._ray()
        if hit is None:
            return
        volts = self.world.analog.voltage.get(hit[0])
        if volts is None:
            return
        self.scope.sample(self.world.time_s, volts)

    def _instrument_line(self) -> str:
        if self.world is None:
            return ""
        sel = self._selected()
        hit = self._ray()
        if hit is None:
            return ""
        mat = self.world.get(hit[0])
        if sel == ELECTRON_MICROSCOPE:
            from magnum_opus.instruments import microscope

            return microscope(mat)
        if sel == MULTIMETER:
            from magnum_opus.instruments import multimeter

            return multimeter(self.world, hit[0])
        if sel == OSCILLOSCOPE:
            return self.scope.text()
        if sel == SPECTROMETER:
            from magnum_opus.instruments import spectrometer

            return spectrometer(mat)
        return ""

    def _tick_plants(self, dt: float) -> None:
        """Plants follow the sun clock. The body stays on wall-clock dt."""
        if self.world is None or not self.world.survival:
            return
        from magnum_opus.growth import light_fraction, tick_plant

        step = dt * self.world.time_scale
        if step <= 0.0:
            return
        up = self.world.up_at(self.flyer.pos) if self.flyer is not None else (0.0, 1.0, 0.0)
        light = light_fraction(up, sun_direction(self.world.time_s))
        for pos, mat in list(self.world.edits.items()):
            if mat == WHEAT:
                tick_plant(self.world, pos, step, light)

    def _eat_wheat(self, pos: tuple) -> None:
        from magnum_opus.growth import HARVEST_J, eat, stored_j

        if self.body is None or self.world is None:
            return
        got = eat(self.world, pos, self.body)
        if got <= 0.0:
            have = stored_j(self.world, pos)
            self._say(f"Wheat {have:.0f} / {HARVEST_J:.0f} J. It is not ripe.")
            return
        self._say(f"Ate {got / 1000.0:.1f} kJ. Store {self.body.energy_j / 1.0e6:.2f} MJ.")

    def _clock_cpu(self) -> None:
        """Each rising edge of an RC clock wired to the open terminal steps it.

        A fast RC can emit more edges than a frame should spend on the chip
        net. Four steps per tick is the cap; the rest are counted and named.
        """
        session = self.terminal_session
        pos = self.terminal_pos
        if session is None or pos is None or self.world is None:
            return
        edges = self.world.rc_edges_for(pos)
        if edges <= 0:
            return
        take = edges if edges < 4 else 4
        done = 0
        while done < take and not session.machine().halted:
            session.step_once(self.world, pos)
            done += 1
        if edges > take:
            self._say(f"RC clock rose {edges} times this tick; the CPU took {done}. A larger capacitor slows it.")

    def _flush_meshes(self) -> None:
        assert self.world is not None
        dirty = list(self.world.dirty_chunks)
        self.world.dirty_chunks.clear()
        for key in dirty:
            self._remesh(key)

    def _stream(self, dt: float) -> None:
        assert self.streamer is not None and self.flyer is not None and self.world is not None
        import time

        xyz = self.flyer.pos
        prev = self._stream_pos if self._stream_pos is not None else xyz
        self._stream_pos = xyz
        scale = 1.0 / dt if dt > 1.0e-4 else 0.0
        velocity = mul(sub(xyz, prev), scale)
        up = self.world.up_at(xyz) if self.world.mode == "globe" else (0.0, 1.0, 0.0)
        forward = self.flyer.forward(up)
        jobs = self.streamer.plan(xyz, forward, velocity)
        index = 0
        while index < len(jobs):
            key = jobs[index]
            if key not in self.chunks:
                self.streamer.request(key, score=float(index))
            index += 1
        for key in list(self.chunks):
            if self.streamer.should_unload(xyz, key):
                entity = self.chunks.pop(key)
                self.destroy(entity)
        started = time.perf_counter()
        while time.perf_counter() - started < UPLOAD_BUDGET_S:
            try:
                key = self.streamer.ready.get_nowait()
            except Exception:
                break
            if key[0] == "lod" and self._full_covers(key):
                continue
            if not self.streamer.should_unload(xyz, key):
                self._upload_cached(key)

    def _full_covers(self, lod_key: tuple) -> bool:
        _tag, face, cu, cv, _level = lod_key
        for key in self.chunks:
            if key and key[0] != "lod" and key[0] == face and key[1] == cu and key[2] == cv:
                return True
        return False

    def _run_terminal(self) -> None:
        if self.terminal_session is None or self.terminal_pos is None or self.world is None:
            return
        if self.terminal_session.running:
            self.terminal_session.run_slice(self.world, self.terminal_pos, steps=12)
            self._touch_terminal_lamps()
        self._refresh_terminal_ui()

    def _open_context(self) -> None:
        assert self.world is not None
        hit = self._ray()
        if hit is not None and self.world.get(hit[0]) == WHEAT:
            self._eat_wheat(hit[0])
            return
        if hit is not None and self.world.get(hit[0]) == WORKBENCH:
            if self.workbench_pos == hit[0]:
                self.workbench_pos = None
                self._say("Workbench closed")
            else:
                self.workbench_pos = hit[0]
                self._say("Workbench open. F3 packages the adder chip.")
            return
        if hit is not None and self.world.get(hit[0]) == FURNACE:
            self._smelt()
            return
        if hit is not None and self.world.get(hit[0]) == TERMINAL:
            if self.terminal_pos == hit[0]:
                self._close_terminal()
            else:
                self._open_terminal(hit[0])
            return
        if self.terminal_session is not None:
            self._close_terminal()
            return
        self.encyclopedia = not self.encyclopedia

    def _open_terminal(self, pos: tuple) -> None:
        assert self.world is not None
        data = self.world.device_data.get(pos, {})
        source = data.get("source", COUNTER_TO_LAMPS)
        self.terminal_pos = pos
        self.terminal_session = TerminalSession(source)
        self.terminal_session.cursor = int(data.get("cursor", len(source)))
        self.terminal_session.port_base = int(data.get("port_base", 0))
        if data.get("backend") == "chip":
            self.terminal_session.use_chip(self.library)
        self.mouse.locked = False
        self.encyclopedia = False
        if self.terminal_panel is None:
            self.terminal_panel = self.Entity(
                parent=self.camera.ui,
                model="quad",
                color=self.color.rgba(8, 16, 14, 230),
                scale=(1.15, 0.78),
                position=(0, 0.02),
                z=0,
            )
            self.terminal_text = self.Text(
                parent=self.camera.ui,
                text="",
                position=(-0.52, 0.36),
                scale=0.55,
                origin=(-0.5, 0.5),
                color=self.color.rgba(170, 255, 190, 255),
                z=-1,
            )
        self.terminal_panel.enabled = True
        self.terminal_text.enabled = True
        self._refresh_terminal_ui()

    def _close_terminal(self) -> None:
        self._store_terminal()
        self.terminal_pos = None
        self.terminal_session = None
        if self.terminal_panel is not None:
            self.terminal_panel.enabled = False
        if self.terminal_text is not None:
            self.terminal_text.enabled = False
        if not self.args.screenshot_dir:
            self.mouse.locked = True

    def _store_terminal(self) -> None:
        if self.world is None or self.terminal_pos is None or self.terminal_session is None:
            return
        self.world.device_data[self.terminal_pos] = {
            "source": self.terminal_session.source,
            "cursor": self.terminal_session.cursor,
            "port_base": self.terminal_session.port_base,
            "backend": self.terminal_session.backend,
        }

    def _refresh_terminal_ui(self) -> None:
        if self.terminal_text is not None and self.terminal_session is not None:
            self.terminal_text.text = self.terminal_session.panel_text()

    def _terminal_key(self, key: str) -> bool:
        session = self.terminal_session
        pos = self.terminal_pos
        assert session is not None and pos is not None and self.world is not None
        if key == "escape":
            self._close_terminal()
            return True
        if key in ("f5", "f9", "f8", "f12"):
            return False
        if key == "f3":
            session.assemble_and_load()
        elif key == "f6":
            session.step_once(self.world, pos)
            self._touch_terminal_lamps()
        elif key == "f7":
            session.running = not session.running
            session.message = "running" if session.running else "stopped"
        elif key == "f4":
            session.reset_cpu()
            self.world.terminal_masks[pos] = 0
            self._touch_terminal_lamps()
        elif key == "f10":
            if session.backend == "chip":
                session.use_emulator()
            else:
                session.use_chip(self.library)
            self._say(session.message)
        elif key == "f11":
            self._lockstep_terminal()
        elif key == "f1":
            session.source = COUNTER_TO_LAMPS
            session.cursor = len(session.source)
            session.running = False
        elif key == "f2":
            session.source = ADD_TWO_SWITCHES
            session.cursor = len(session.source)
            session.running = False
        elif key == "backspace":
            session.backspace()
        elif key == "enter":
            session.insert("\n")
        elif key == "space":
            session.insert(" ")
        elif key == "left arrow":
            session.move(-1)
        elif key == "right arrow":
            session.move(1)
        elif len(key) == 1 and key.isprintable():
            session.insert(key)
        elif key in ("minus", "semicolon", "colon", "period", "comma", "slash"):
            session.insert({"minus": "-", "semicolon": ";", "colon": ":", "period": ".", "comma": ",", "slash": "/"}[key])
        else:
            return False
        self._store_terminal()
        self._refresh_terminal_ui()
        return True

    def _touch_terminal_lamps(self) -> None:
        if self.world is None or self.terminal_pos is None:
            return
        self.world.dirty_chunks.add(self.world.chunk_key(self.terminal_pos))
        direction = 0
        while direction < 6:
            nxt = self.world.step(self.terminal_pos, direction)
            if nxt is not None:
                self.world.dirty_chunks.add(self.world.chunk_key(nxt))
            direction += 1

    def _probe_text(self, pos: tuple) -> str:
        assert self.world is not None
        volts = self.world.analog.voltage.get(pos)
        amps = self.world.analog.current.get(pos)
        power = self.world.analog.power.get(pos)
        if volts is not None or amps is not None or power is not None:
            return (
                f"probe  {volts or 0.0:.3f} V   {amps or 0.0:.4f} A   {power or 0.0:.4f} W"
                f"   ({self.world.sim_level})"
            )
        if self.world.get(pos) == CAPACITOR:
            from magnum_opus.analog import rc_half_period, series_resistor_ohms

            data = self.world.device_data.get(pos, {})
            farad = float(data.get("farad", 330.0e-6))
            volts = float(data.get("volts", 0.0))
            phase = "charging" if data.get("charging", 1) else "discharging"
            ohms = series_resistor_ohms(self.world, pos)
            if ohms is None:
                return f"capacitor  {farad * 1.0e6:.4g} µF  {volts:.2f} V  open, no series resistor"
            half = rc_half_period(ohms, farad, 1.0, 4.0, 5.0)
            return f"capacitor  {farad * 1.0e6:.4g} µF  {volts:.2f} V  {phase}  half {half * 1.0e3:.4g} ms"
        if self.world.circuit.components.get(pos) is not None:
            return "probe  digital block"
        return "probe  no circuit"

    def _tweak_resistor(self, factor: float) -> None:
        assert self.world is not None
        hit = self._ray()
        if hit is None:
            return
        if self.world.get(hit[0]) == RESISTOR:
            ohms = self.world.adjust_resistor(hit[0], factor)
            if ohms is not None:
                self._say(f"Resistor {ohms:g} ohm")
            return
        if self.world.get(hit[0]) == CAPACITOR:
            farad = self.world.adjust_capacitor(hit[0], factor)
            if farad is not None:
                self._say(f"Capacitor {farad * 1.0e6:.4g} µF")

    def _sky(self) -> None:
        assert self.world is not None and self.flyer is not None
        up = self.world.up_at(self.flyer.pos) if self.world.mode == "globe" else (0.0, 1.0, 0.0)
        elev = dot(sun_direction(self.world.time_s), up)
        # elev 1 = sun overhead, 0 = horizon, negative = night
        day = max(0.0, min(1.0, elev * 1.4 + 0.15))
        r = int(12 + 140 * day)
        g = int(18 + 170 * day)
        b = int(36 + 190 * day)
        self.window.color = self.color.rgb(r, g, b)
        try:
            from panda3d.core import Vec4

            clear = Vec4(r / 255.0, g / 255.0, b / 255.0, 1.0)
            self.application.base.setBackgroundColor(clear)
            if self.application.base.win is not None:
                self.application.base.win.setClearColor(clear)
        except Exception:
            pass

    def _bar(self) -> list[int]:
        if self.world is not None and self.world.survival:
            items = [mat for mat, count in self.inventory.counts.items() if count > 0]
            items.sort()
            return items[:9] if items else [AIR]
        return PALETTE_PAGES[self.page % len(PALETTE_PAGES)]

    def _selected(self) -> int:
        page = self._bar()
        if not page:
            return AIR
        return page[self.slot % len(page)]

    def _tool(self) -> int:
        mat = get_material(self._selected())
        if mat.category == "tool" and mat.id != PROBE:
            return mat.id
        return 0

    def _hud(self) -> None:
        if self.menu.screen != "play":
            self._refresh_menu()
            return
        assert self.world is not None and self.flyer is not None
        mat = get_material(self._selected())
        hours, minutes, _seconds = clock_hms(self.world.time_s)
        facing = DIR_NAMES[self._facing_preview()]
        mode_name = "survival" if self.world.survival else "creative"
        stock = ""
        if self.world.survival:
            stock = f"  x{self.inventory.count(mat.id)}"
        lines = [
            f"Magnum Opus  {mode_name}  {self.world.mode}  seed {self.world.seed}",
            f"day {day_of_year(self.world.time_s)}  {hours:02d}:{minutes:02d}  time x{self.world.time_scale:g}",
            f"holding {mat.name}{stock}   facing {facing}   roll {self.roll}",
        ]
        if self.help_on:
            lines.append("WASD fly  mouse look  LMB break  RMB place  1-9 bar  Tab page  E use  G survival")
            lines.append("F fly  F5 save  F9 load  F8 adder  F12 CPU street  -/= time  [ ] R or C")
        if self.workbench_pos is not None:
            lines.append("Workbench: F3 package adder  F6 register, PC, ALU  F7 save chip library")
        if self.shot_caption:
            lines.append(self.shot_caption)
        if self.world.survival and self.break_cell is not None and self.break_t > 0:
            lines.append(f"mining {self.break_t:.1f}s")
        if self.world.survival and self.body is not None:
            lines.append(
                f"air {self._air_c():.0f} C   body {self.body.temp_c:.1f} C   "
                f"store {self.body.hours_left():.1f} h"
            )
        lines.append(f"sim {self.world.sim_level}")
        if self._selected() == PROBE:
            hit = self._ray()
            if hit is not None:
                lines.append(self._probe_text(hit[0]))
        reading = self._instrument_line()
        if reading:
            lines.append(reading)
        if self.message_t > 0 and self.message:
            lines.append(self.message)
        if self.encyclopedia:
            lines.append("")
            lines.append(mat.name + "  " + mat.formula)
            lines.append(
                f"density {mat.density_kg_m3:g} kg/m3   resistivity {mat.resistivity_ohm_m:.3g} ohm·m   "
                f"melt {mat.melting_point_k if mat.melting_point_k else 'n/a'} K"
            )
            lines.append(mat.blurb)
        self.hud_text.text = "\n".join(lines)
        page = self._bar()
        i = 0
        while i < 9:
            if i < len(page):
                name = get_material(page[i]).name
                self.hud_labels[i].text = f"{i + 1}\n{name[:8]}"
                if i == self.slot % len(page):
                    self.hud_slots[i].color = self.color.rgba(240, 200, 80, 230)
                else:
                    self.hud_slots[i].color = self.color.rgba(20, 24, 28, 190)
            else:
                self.hud_labels[i].text = ""
                self.hud_slots[i].color = self.color.rgba(0, 0, 0, 0)
            i += 1

    def _facing_preview(self) -> int:
        assert self.flyer is not None and self.world is not None
        up = self.world.up_at(self.flyer.pos) if self.world.mode == "globe" else (0.0, 1.0, 0.0)
        forward = self.flyer.forward(up)
        cell = self.world.world_to_cell(self.flyer.pos)
        if cell is None:
            return 0
        return self.world.best_facing(cell, forward)

    def _mouse_actions(self, dt: float) -> None:
        place = bool(self.held_keys["right mouse"])
        destroy = bool(self.held_keys["left mouse"])
        pad = self._gamepad()
        if pad is not None:
            if trigger_down(pad["break_axis"]):
                destroy = True
            if trigger_down(pad["place_axis"]) and not self.trigger_prev["place"]:
                place = True
            self.trigger_prev["break"] = trigger_down(pad["break_axis"])
            self.trigger_prev["place"] = trigger_down(pad["place_axis"])
        if destroy:
            self._mine(dt)
        else:
            self.break_cell = None
            self.break_t = 0.0
        if place and self.cooldown <= 0:
            self._place()
            self.cooldown = 0.12

    def _ray(self):
        assert self.flyer is not None and self.world is not None
        up = self.world.up_at(self.flyer.pos) if self.world.mode == "globe" else (0.0, 1.0, 0.0)
        forward = self.flyer.forward(up)
        return self.world.raycast(self.flyer.pos, forward, max_dist=6.0, step_m=0.05)

    def _mine(self, dt: float) -> None:
        assert self.world is not None
        from magnum_opus.crafting import break_seconds

        hit = self._ray()
        if hit is None:
            self.break_cell = None
            self.break_t = 0.0
            return
        cell, _prev = hit
        mat = self.world.get(cell)
        if mat == AIR:
            return
        if not self.world.survival:
            if self.cooldown > 0:
                return
            self.inventory.give(mat, 1)
            self.world.set_block(cell, AIR)
            self.lamp_cache.pop(cell, None)
            self.cooldown = 0.12
            return
        if self.break_cell != cell:
            self.break_cell = cell
            self.break_t = 0.0
        self.break_t += dt
        if self.break_t < break_seconds(mat, self._tool(), True):
            return
        self.inventory.give(mat, 1)
        self.world.set_block(cell, AIR)
        self.lamp_cache.pop(cell, None)
        self.break_t = 0.0
        self.break_cell = None

    def _place(self) -> None:
        assert self.world is not None and self.flyer is not None
        hit = self._ray()
        if hit is None:
            return
        cell, prev = hit
        if self.world.get(cell) == SWITCH:
            self.world.toggle_switch_at(cell)
            self._say("Switch " + ("on" if (self.world.aux.get(cell, 0) >> 3) & 1 else "off"))
            return
        if prev is None:
            return
        prev_mat = self.world.get(prev)
        if prev_mat != AIR and not get_material(prev_mat).replaceable:
            return
        mat = self._selected()
        if get_material(mat).category == "tool":
            self._say("That is a tool. It stays in the bar and changes break time.")
            return
        if not self.inventory.can_place(mat):
            self._say("Empty hands. Survival has no stock yet.")
            return
        up = self.world.up_at(self.flyer.pos) if self.world.mode == "globe" else (0.0, 1.0, 0.0)
        forward = self.flyer.forward(up)
        facing = self.world.best_facing(prev, forward)
        kind = get_material(mat).circuit
        if kind == "wire":
            if facing in (0, 1):
                facing = 0
            elif facing in (2, 3):
                facing = 2
            else:
                facing = 4
        self.inventory.consume(mat)
        self.world.set_block(prev, mat, facing=facing, roll=self.roll, state=0)

    def _input(self, key: str) -> None:
        if self.menu.screen != "play":
            self._menu_key(key)
            return
        if self.terminal_session is not None and self._terminal_key(key):
            return
        if key in [str(i) for i in range(1, 10)]:
            self.slot = int(key) - 1
            return
        if key == "scroll up":
            self.slot = (self.slot - 1) % 9
        elif key == "scroll down":
            self.slot = (self.slot + 1) % 9
        elif key == "tab":
            self.page = (self.page + 1) % len(PALETTE_PAGES)
            self.slot = 0
        elif key == "r":
            self.roll = 0 if self.roll else 1
            self._say("Side input " + ("flipped" if self.roll else "default"))
        elif key == "f":
            assert self.flyer is not None
            self.flyer.flying = not self.flyer.flying
            self.flyer.vertical_speed = 0.0
            self._say("Flying" if self.flyer.flying else "Walking the surface")
        elif key == "g":
            assert self.world is not None
            self.world.survival = not self.world.survival
            self.inventory.creative = not self.world.survival
            self._say("Survival" if self.world.survival else "Creative")
        elif key == "f3" and self.workbench_pos is not None:
            self._package_chips("adder")
        elif key == "f4" and self.workbench_pos is not None:
            self._craft_next()
        elif key == "f6" and self.workbench_pos is not None:
            self._package_chips("cpu")
        elif key == "f7" and self.workbench_pos is not None:
            self._save_library()
        elif key == "e":
            self._open_context()
        elif key == "h":
            self.help_on = not self.help_on
        elif key == "escape":
            self._open_pause()
        elif key == "left mouse down" and not self.mouse.locked and not self.args.screenshot_dir:
            self.mouse.locked = True
        elif key in ("f5",):
            self._save()
        elif key in ("f9",):
            self._load()
        elif key in ("f8",):
            self._stamp()
        elif key in ("f12",):
            self._stamp_cpu()
        elif key in ("-", "minus"):
            self._scale_time(0.5)
        elif key in ("=", "equals", "+"):
            self._scale_time(2.0)
        elif key in ("[", "left bracket"):
            self._tweak_resistor(0.1)
        elif key in ("]", "right bracket"):
            self._tweak_resistor(10.0)
        self._gamepad_buttons(key)

    def _gamepad_buttons(self, key: str) -> None:
        # Ursina's gamepad module, when it loads, emits 'gamepad a' style keys.
        mapping = {
            "gamepad a": "radial_out",
            "gamepad b": "radial_in",
            "gamepad x": "toggle_fly",
            "gamepad y": "encyclopedia",
            "gamepad left shoulder": "hotbar_prev",
            "gamepad right shoulder": "hotbar_next",
            "gamepad dpad up": "time_faster",
            "gamepad dpad down": "time_slower",
            "gamepad start": "save",
            "gamepad back": "load",
        }
        action = mapping.get(key)
        if action:
            self._do_action(action)

    def _do_action(self, action: str) -> None:
        if action == "toggle_fly":
            self._input("f")
        elif action == "encyclopedia":
            self._open_context()
        elif action == "hotbar_prev":
            self.slot = (self.slot - 1) % 9
        elif action == "hotbar_next":
            self.slot = (self.slot + 1) % 9
        elif action == "time_faster":
            self._scale_time(2.0)
        elif action == "time_slower":
            self._scale_time(0.5)
        elif action == "save":
            self._save()
        elif action == "load":
            self._load()
        elif action == "palette_next":
            self.page = (self.page + 1) % len(PALETTE_PAGES)

    def _gamepad(self, dispatch: bool = True):
        if not self.settings.gamepad:
            return None
        try:
            from panda3d.core import InputDevice

            devices = self.application.base.devices.getDevices(InputDevice.DeviceClass.gamepad)
        except Exception:
            return None
        if not devices:
            return None
        pad = devices[0]

        def axis(name: str) -> float:
            try:
                found = pad.findAxis(getattr(InputDevice.Axis, name))
            except Exception:
                return 0.0
            if found is None:
                return 0.0
            return float(found.value)

        lx, ly = apply_deadzone(axis("left_x"), axis("left_y"))
        rx, ry = apply_deadzone(axis("right_x"), axis("right_y"))
        held = set()
        for button, action in GAMEPAD_BUTTONS.items():
            try:
                state = pad.findButton(getattr(InputDevice.Button, button))
            except Exception:
                continue
            if state is not None and getattr(state, "pressed", False):
                held.add(action)
        edges = held - self.pad_prev
        self.pad_prev = held
        if dispatch:
            for action in edges:
                self._do_action(action)
        return {
            "strafe": lx,
            "forward": ly,
            "yaw": rx,
            "pitch": -ry,
            "break_axis": max(0.0, axis("right_trigger")),
            "place_axis": max(0.0, axis("left_trigger")),
            "held": held,
            "edges": edges,
        }

    def _lockstep_terminal(self) -> None:
        from magnum_opus.chips import lockstep, measure_chip_cpu

        session = self.terminal_session
        if session is None:
            return
        ports = {index: int(session.machine().in_ports[index]) for index in range(6)}
        try:
            errors = lockstep(session.source, steps=64, ports=ports)
        except ValueError as exc:
            self._say(str(exc))
            session.message = str(exc)
            return
        if errors:
            session.message = errors[0]
            self._say(errors[0])
            return
        measured = measure_chip_cpu(steps=20)
        session.message = (
            f"lockstep matched  "
            f"{measured['steps_per_sec']:.0f} steps/s  "
            f"{int(measured['gates'])} gates"
        )
        self._say(session.message)

    def _craft_next(self) -> None:
        from magnum_opus.crafting import RECIPES, can_perform, perform

        crafts = [recipe for recipe in RECIPES if recipe.kind == "craft"]
        start = self.smelt_cursor % len(crafts)
        offset = 0
        while offset < len(crafts):
            recipe = crafts[(start + offset) % len(crafts)]
            if can_perform(self.inventory, recipe):
                perform(self.inventory, recipe)
                self.smelt_cursor = (start + offset + 1) % len(crafts)
                self._say(f"{recipe.name}: {recipe.note}")
                return
            offset += 1
        self._say("Workbench craft needs the gate blocks and a chip blank.")

    def _tick_furnaces(self, dt: float) -> None:
        from magnum_opus.crafting import finish_smelt, tick_smelt
        from magnum_opus.materials import FURNACE

        if self.world is None:
            return
        for pos, data in list(self.world.device_data.items()):
            if self.world.get(pos) != FURNACE or not data.get("recipe"):
                continue
            if tick_smelt(data, dt):
                recipe = finish_smelt(self.inventory, data)
                self._say(f"Furnace finished {recipe.name}")

    def _smelt(self) -> None:
        from magnum_opus.crafting import RECIPES, can_perform, smelt_seconds, start_smelt

        assert self.world is not None
        hit = self._ray()
        if hit is None:
            return
        pos = hit[0]
        device = self.world.device_data.setdefault(pos, {})
        if device.get("recipe"):
            need = float(device.get("need", 1.0))
            done = float(device.get("progress", 0.0))
            self._say(f"Burning {device['recipe']}: {done:.1f}/{need:.1f} s")
            return
        smelts = [recipe for recipe in RECIPES if recipe.kind == "smelt"]
        start = self.smelt_cursor % len(smelts)
        offset = 0
        while offset < len(smelts):
            recipe = smelts[(start + offset) % len(smelts)]
            if can_perform(self.inventory, recipe):
                start_smelt(self.inventory, recipe, device)
                self.smelt_cursor = (start + offset + 1) % len(smelts)
                self._say(f"Lit {recipe.name}, {smelt_seconds(recipe):.0f}s. {recipe.note}")
                return
            offset += 1
        self._say("Furnace needs the ore and the coal listed in the recipe.")

    def _package_chips(self, which: str) -> None:
        from magnum_opus.chips import builtin_library

        self.library = builtin_library()
        assert self.world is not None and self.workbench_pos is not None
        if which == "adder":
            self.world.device_data.setdefault(self.workbench_pos, {})["chip"] = "adder4"
            self._say("Packaged adder4 from four verified 1-bit adders, and alu8 from two of those.")
        else:
            self.world.device_data.setdefault(self.workbench_pos, {})["chip"] = "alu8"
            self._say("Library holds register8, pc, ram256, and alu8. F10 in a terminal runs the chip CPU.")

    def _save_library(self) -> None:
        from magnum_opus.chips import builtin_library

        library = self.library if self.library is not None else builtin_library()
        folder = Path(SAVE_DIR_NAME)
        folder.mkdir(exist_ok=True)
        path = folder / "chips.json"
        library.save(str(path))
        self._say(f"Chip library saved to {path}")

    def _air_c(self) -> float:
        """Air temperature in Celsius from latitude and height above the sea."""
        from magnum_opus.terrain import air_temperature_k, latitude_deg

        assert self.world is not None and self.flyer is not None
        pos = self.flyer.pos
        cell = self.world.world_to_cell(pos)
        if cell is None:
            lat = 0.0
            alt = 0.0
        else:
            lat = latitude_deg(cell[0], cell[1], cell[2], self.world.face_size, self.world.mode)
            sea = self.world.inner_radius + (self.world.sea_level + 1) * self.world.block_size
            alt = length(pos) - sea
        return air_temperature_k(lat, alt) - 273.15

    def _scale_time(self, factor: float) -> None:
        assert self.world is not None
        self.world.time_scale = max(1.0, min(self.world.time_scale * factor, 3600.0))
        if factor < 1 and self.world.time_scale < 1.05:
            self.world.time_scale = 1.0
        self._say(f"Time scale x{self.world.time_scale:g} (x1 is a real Earth day)")

    def _save(self) -> None:
        assert self.world is not None and self.flyer is not None
        folder = Path(SAVE_DIR_NAME)
        folder.mkdir(exist_ok=True)
        path = folder / DEFAULT_SAVE_NAME
        player = {
            "pos": list(self.flyer.pos),
            "heading": list(self.flyer.heading),
            "pitch": self.flyer.pitch,
            "flying": self.flyer.flying,
            "slot": self.slot,
            "page": self.page,
            "roll": self.roll,
        }
        if self.body is not None:
            player["energy_j"] = self.body.energy_j
            player["body_c"] = self.body.temp_c
        self.world.item_counts = dict(self.inventory.counts)
        path.write_bytes(dumps(self.world.to_state(player)))
        self._say(f"Saved {path}")

    def _load(self) -> None:
        path = Path(SAVE_DIR_NAME) / DEFAULT_SAVE_NAME
        if self.args.save:
            path = Path(self.args.save)
        if not path.exists():
            self._say("No save file yet")
            return
        try:
            state = loads(path.read_bytes())
        except SaveError as exc:
            self._say(str(exc))
            return
        # Rebuild the world from the file, then remesh.
        if self.streamer is not None:
            self.streamer.close()
        self.world, player = world_from_state(state)
        self.inventory.creative = not self.world.survival
        self.inventory.counts = dict(self.world.item_counts)
        for ent in list(self.chunks.values()):
            self.destroy(ent)
        self.chunks.clear()
        self.lamp_cache.clear()
        self.streamer = ChunkStreamer(
            self.world, self.tile_of, TILES_X, TILES_Y, self.lamp_tile, background=not self.args.screenshot_dir
        )
        self._apply_player(player)
        if self.flyer is not None:
            self._warm_view(self.flyer.pos, limit=16)
        self._say(f"Loaded {path}")

    def _apply_player(self, player: dict) -> None:
        if not player or self.flyer is None:
            return
        if "pos" in player:
            pos = tuple(player["pos"])
            heading = tuple(player.get("heading", self.flyer.heading))
            self.flyer.pos = pos  # type: ignore[assignment]
            self.flyer.heading = normalize(heading)
            self.flyer.pitch = float(player.get("pitch", self.flyer.pitch))
            self.flyer.flying = bool(player.get("flying", True))
        self.slot = int(player.get("slot", self.slot))
        self.page = int(player.get("page", self.page))
        self.roll = int(player.get("roll", self.roll))
        if self.body is not None and "energy_j" in player:
            self.body.energy_j = float(player["energy_j"])
            self.body.temp_c = float(player.get("body_c", self.body.temp_c))

    def _stamp(self) -> None:
        assert self.world is not None
        try:
            origin = find_stamp_origin(self.world, bits=4)
        except RuntimeError as exc:
            self._say(str(exc))
            return
        names = stamp_world(self.world, origin, bits=4)
        # 7+7 = 14 (binary 1110): three sum lamps on, carry lamp off.
        set_inputs(self.world.circuit, names, 4, a=7, b=7, cin=0)
        for pos in names.values():
            self.world.dirty_chunks.add(self.world.chunk_key(pos))
            if self.world.get(pos) == get_material_id_lamp():
                self.lamp_cache[pos] = self.world.circuit.lamp_on(pos)
        self._say("Stamped a 4-bit adder. Inputs A=7, B=7. Sum lamps should read 14.")

    def _stamp_cpu(self) -> None:
        assert self.world is not None and self.flyer is not None
        from magnum_opus.cpu_board import stamp_cpu_board

        up = self.world.up_at(self.flyer.pos) if self.world.mode == "globe" else (0.0, 1.0, 0.0)
        hit = self.world.raycast(add(self.flyer.pos, mul(up, 0.3)), mul(up, -1.0), max_dist=8.0, step_m=0.05)
        if hit is None or hit[1] is None:
            self._say("Stand on the ground to stamp the CPU street.")
            return
        layout = stamp_cpu_board(self.world, hit[1])
        self._say(
            "Stamped the chip CPU: decoder, ALU, register, PC, RAM, and 8 bus lamps. "
            "Open the terminal (E), F10 chip, F6 step. Lamps show accumulator bits."
        )
        for pos in layout["lamps"]:
            self.world.dirty_chunks.add(self.world.chunk_key(tuple(pos)))

    def _say(self, text: str) -> None:
        self.message = text
        self.message_t = 4.0

    # --- screenshots -----------------------------------------------------

    def _screenshot_frame(self) -> None:
        assert self.world is not None and self.flyer is not None
        folder = Path(self.args.screenshot_dir)
        folder.mkdir(parents=True, exist_ok=True)
        if self.frame == 1:
            self._hide_menu()
            self.menu.screen = "play"
            self.menu.stack = []
        if self.frame == 3:
            self._pose_wide()
        elif self.frame == 5:
            self._warm_plan(160)
            self._grab(folder / "globe.png")
        elif self.frame == 6:
            self._pose_surface()
        elif self.frame == 8:
            self._warm_view(self.flyer.pos, limit=40)
            self._warm_plan(80)
            self._grab(folder / "surface.png")
        elif self.frame == 9:
            self._stamp()
            self._flush_meshes()
            self._pose_adder()
        elif self.frame == 12:
            self._warm_view(self.flyer.pos, limit=40)
            self._grab(folder / "adder.png")
        elif self.frame == 14:
            self._pose_horizon()
        elif self.frame == 17:
            self._warm_plan(140)
            self._grab(folder / "horizon.png")
        elif self.frame == 18:
            self._pose_workbench()
        elif self.frame == 20:
            self._warm_plan(48)
            self._grab(folder / "workbench.png")
        elif self.frame == 21:
            self._pose_survival()
        elif self.frame == 23:
            self._warm_plan(48)
            self._grab(folder / "survival.png")
        elif self.frame == 24:
            self._pose_cpu_board()
        elif self.frame == 27:
            self._flush_meshes()
            self._warm_view(self.flyer.pos, limit=40)
            self._grab(folder / "cpu-board.png")
        elif self.frame == 28:
            self.menu.screen = "title"
            self.menu.stack = ["title"]
            self.menu.index = 0
            self._show_menu()
        elif self.frame == 30:
            self._write_menu_shot(folder / "title.png")
            self.menu.screen = "settings"
            self.menu.stack = ["title", "settings"]
            self.menu.index = 0
            self._show_menu()
        elif self.frame == 32:
            self._write_menu_shot(folder / "settings.png")
            self._hide_menu()
            self.menu.screen = "play"
            self.menu.stack = []
            self._pose_rc_clock()
        elif self.frame == 35:
            self._flush_meshes()
            self._warm_view(self.flyer.pos, limit=40)
            self._grab(folder / "rc-clock.png")
        elif self.frame == 36:
            self._pose_wheat()
        elif self.frame == 39:
            self._flush_meshes()
            self._warm_view(self.flyer.pos, limit=40)
            self._grab(folder / "wheat.png")
            print(f"wrote screenshots in {folder}")
            self.application.quit()
        self._aim_camera()
        self._sky()
        self._push_light()
        self._hud()
        if self.frame >= 28 and self.menu.screen in ("title", "settings"):
            self._refresh_menu()

    def _pose_wide(self) -> None:
        assert self.world is not None and self.flyer is not None
        eye, heading = self.world.spawn_pose()
        up = normalize(eye)
        # Same perch as the horizon shot, a little steeper so the ground fills the frame.
        self.flyer.pos = add(eye, mul(up, 30.0))
        self.flyer.heading = heading
        self.flyer.pitch = -0.5
        self.flyer.flying = True

    def _pose_surface(self) -> None:
        assert self.world is not None and self.flyer is not None
        eye, heading = self.world.spawn_pose()
        self.flyer.pos = eye
        self.flyer.heading = heading
        # Look down the slope so the curve of the ground fills the frame.
        self.flyer.pitch = -0.72
        self.shot_caption = ""

    def _pose_horizon(self) -> None:
        assert self.world is not None and self.flyer is not None
        eye, heading = self.world.spawn_pose()
        up = normalize(eye)
        # The limb of the 1024 m globe sits about 12° below the local horizontal
        # from this height. A steeper pitch only shows the ground at your feet.
        self.flyer.pos = add(eye, mul(up, 30.0))
        self.flyer.heading = heading
        self.flyer.pitch = -0.28
        self.flyer.flying = True
        self.shot_caption = "Distance LOD. Coarser rings run out to the limb; full blocks load as you arrive."

    def _pose_wheat(self) -> None:
        assert self.world is not None and self.flyer is not None
        from magnum_opus.growth import HARVEST_J
        from magnum_opus.materials import DIRT, WATER

        eye, _heading = self.world.spawn_pose()
        up = normalize(eye) if self.world.mode == "globe" else (0.0, 1.0, 0.0)
        hit = self.world.raycast(add(eye, mul(up, 0.3)), mul(up, -1.0), max_dist=8.0, step_m=0.05)
        if hit is None:
            self.shot_caption = "Wheat (no ground)."
            return
        soil = hit[0]
        air = self.world.step(soil, 4)
        side = self.world.step(air, 0) if air is not None else None
        if air is None or side is None:
            self.shot_caption = "Wheat ran off the shell."
            return
        self.world.set_block(soil, DIRT)
        self.world.set_block(air, WHEAT)
        self.world.set_block(side, WATER)
        self.world.device_data[air] = {"growth_j": HARVEST_J}
        center = self.world.cell_center(air)
        self.flyer.pos = add(center, mul(up, 2.4))
        self.flyer.heading = normalize(sub(self.world.cell_center(side), center))
        self.flyer.pitch = -0.8
        self.flyer.flying = True
        self.shot_caption = "Ripe wheat, 20 g, 304.6 kJ. Dirt under it, water on a face."

    def _pose_rc_clock(self) -> None:
        assert self.world is not None and self.flyer is not None
        from magnum_opus.materials import LAMP, WIRE

        eye, _heading = self.world.spawn_pose()
        up = normalize(eye) if self.world.mode == "globe" else (0.0, 1.0, 0.0)
        hit = self.world.raycast(add(eye, mul(up, 0.3)), mul(up, -1.0), max_dist=8.0, step_m=0.05)
        if hit is None or hit[1] is None:
            self.shot_caption = "RC clock (no ground under the spawn)."
            return
        origin = hit[1]
        # The CPU street occupies the first rows at spawn. Step aside so this
        # shot is the resistor, the capacitor, and its lamp.
        count = 0
        while count < 6:
            nxt = self.world.step(origin, 2)
            if nxt is None:
                break
            origin = nxt
            count += 1
        resistor = origin
        cap = self.world.step(origin, 0)
        wire = self.world.step(cap, 0) if cap is not None else None
        lamp = self.world.step(wire, 0) if wire is not None else None
        if cap is None or wire is None or lamp is None:
            self.shot_caption = "RC clock ran off the face."
            return
        # Capacitor faces back at the resistor, so that axis is the series R.
        self.world.set_block(resistor, RESISTOR, facing=0)
        self.world.set_block(cap, CAPACITOR, facing=1)
        self.world.set_block(wire, WIRE, facing=0)
        self.world.set_block(lamp, LAMP)
        back = self.world.step(resistor, 1)
        if back is None:
            back = resistor
        center = self.world.cell_center(back)
        end = self.world.cell_center(lamp)
        self.flyer.pos = add(center, mul(up, 3.4))
        self.flyer.heading = normalize(sub(end, center))
        self.flyer.pitch = -0.55
        self.flyer.flying = True
        self.shot_caption = "330 µF and 1 kΩ. The lamp is the relaxation clock, high while charging."

    def _pose_cpu_board(self) -> None:
        assert self.world is not None and self.flyer is not None
        from magnum_opus.cpu import LDI
        from magnum_opus.cpu_board import show_bus, stamp_cpu_board

        eye, _heading = self.world.spawn_pose()
        up = normalize(eye) if self.world.mode == "globe" else (0.0, 1.0, 0.0)
        hit = self.world.raycast(add(eye, mul(up, 0.3)), mul(up, -1.0), max_dist=8.0, step_m=0.05)
        if hit is None or hit[1] is None:
            self.shot_caption = "CPU street (no ground under the spawn)."
            return
        layout = stamp_cpu_board(self.world, hit[1])
        show_bus(self.world, layout, 0xA5, LDI)
        alu = self.world.cell_center(tuple(layout["alu"]))
        ram = self.world.cell_center(tuple(layout["ram"]))
        self.flyer.pos = add(alu, mul(up, 2.4))
        self.flyer.heading = normalize(sub(ram, alu))
        self.flyer.pitch = -0.45
        self.flyer.flying = True
        self.shot_caption = "Chip CPU street. Lamps are accumulator 0xA5 (low bit nearest)."

    def _pose_workbench(self) -> None:
        assert self.world is not None and self.flyer is not None
        from magnum_opus.materials import CHIP

        eye, heading = self.world.spawn_pose()
        self.flyer.pos = eye
        self.flyer.heading = heading
        self.flyer.pitch = -0.65
        self.flyer.flying = True
        up = normalize(eye) if self.world.mode == "globe" else (0.0, 1.0, 0.0)
        hit = self.world.raycast(add(eye, mul(up, 0.3)), mul(up, -1.0), max_dist=8.0, step_m=0.05)
        if hit is not None:
            _solid, air = hit
            if air is not None:
                self.world.set_block(air, WORKBENCH)
                self.workbench_pos = air
                nxt = self.world.step(air, 0)
                if nxt is not None:
                    self.world.set_block(nxt, FURNACE)
                side = self.world.step(air, 2)
                if side is not None:
                    self.world.set_block(side, CHIP)
        self._flush_meshes()
        self.shot_caption = "Chip workbench, furnace, and a packaged chip. F3 verifies and stores the adder."

    def _pose_survival(self) -> None:
        assert self.world is not None and self.flyer is not None
        from magnum_opus.materials import COAL, IRON_ORE, SAND, WOOD_PICK

        self.world.survival = True
        self.inventory.creative = False
        self.inventory.counts = {}
        self.inventory.give(IRON_ORE, 4)
        self.inventory.give(COAL, 6)
        self.inventory.give(SAND, 3)
        self.inventory.give(WOOD_PICK, 1)
        self.slot = 0
        if self.workbench_pos is not None:
            spot = self.world.step(self.workbench_pos, 1)
            for mat in (IRON_ORE, COAL, SAND):
                if spot is None:
                    break
                self.world.set_block(spot, mat)
                spot = self.world.step(spot, 1)
            self._flush_meshes()
        up = self.world.up_at(self.flyer.pos) if self.world.mode == "globe" else (0.0, 1.0, 0.0)
        self.flyer.pos = add(self.flyer.pos, mul(self.flyer.heading, -2.5))
        self.flyer.pos = add(self.flyer.pos, mul(up, 1.2))
        self.flyer.pitch = -0.55
        self.shot_caption = "Survival. Counts are real. The furnace turns ore and coal into metal, sand into silicon."

    def _pose_adder(self) -> None:
        assert self.world is not None and self.flyer is not None
        # Stand just outside a lit lamp if one exists, else the first placed lamp.
        target = None
        for pos, comp in self.world.circuit.components.items():
            if comp.kind == "lamp" and self.world.circuit.lamp_on(pos):
                target = pos
                break
        if target is None:
            for pos, comp in self.world.circuit.components.items():
                if comp.kind == "lamp":
                    target = pos
                    break
        if target is None:
            return
        center = self.world.cell_center(target)
        outward = self.world.up_at(center) if self.world.mode == "globe" else (0.0, 1.0, 0.0)
        # Step back along +U a few metres and outward, looking at the lamp.
        tangent = self.world.direction_vector(target, 0)
        eye = add(add(center, mul(outward, 6.5)), mul(tangent, -11.0))
        self.flyer.pos = eye
        self.flyer.heading = normalize(sub(center, eye))
        self.flyer.pitch = 0.0
        # Pull pitch so the look direction matches the vector to the lamp.
        up = self.world.up_at(eye) if self.world.mode == "globe" else (0.0, 1.0, 0.0)
        to_lamp = normalize(sub(center, eye))
        self.flyer.level_heading(up)
        horiz = normalize(self.flyer.level_heading(up))
        # Replace heading with the horizontal part of the view ray.
        flat = normalize((to_lamp[0] - up[0] * dot(to_lamp, up), to_lamp[1] - up[1] * dot(to_lamp, up), to_lamp[2] - up[2] * dot(to_lamp, up)))
        self.flyer.heading = flat
        self.flyer.pitch = math.asin(max(-1.0, min(1.0, dot(to_lamp, up))))

    def _grab(self, path: Path) -> None:
        from panda3d.core import Filename

        self.application.base.graphicsEngine.renderFrame()
        self.application.base.graphicsEngine.renderFrame()
        self.application.base.win.saveScreenshot(Filename.fromOsSpecific(str(path.resolve())))
        print("screenshot", path)


def get_material_id_lamp() -> int:
    from magnum_opus.materials import LAMP

    return LAMP


if __name__ == "__main__":
    sys.exit(main())
