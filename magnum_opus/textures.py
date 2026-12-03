"""Procedural 16×16 tiles packed into a power-of-two atlas.

Nothing here is taken from Minecraft or any other game. Patterns are drawn
from the material's base colour with a stable hash, plus a few hard-edged
device icons so gates read at a glance. Pixel art stays nearest-filtered.
"""

from __future__ import annotations

import struct
import zlib

from magnum_opus import materials as M
from magnum_opus.noise import hash4

TILE = 16
TILES_X = 16
TILES_Y = 16
LAMP_ON = 255  # atlas key, not a material id


def _clamp(value: int) -> int:
    if value < 0:
        return 0
    if value > 255:
        return 255
    return value


def _pix(rgb: tuple[int, int, int], x: int, y: int, salt: int, amount: int) -> tuple[int, int, int]:
    jitter = (hash4(salt, x, y, 1) & 255) - 128
    delta = jitter * amount // 128
    return (_clamp(rgb[0] + delta), _clamp(rgb[1] + delta), _clamp(rgb[2] + delta))


def _fill(buf: bytearray, rgb: tuple[int, int, int], salt: int, amount: int) -> None:
    y = 0
    while y < TILE:
        x = 0
        while x < TILE:
            r, g, b = _pix(rgb, x, y, salt, amount)
            i = (y * TILE + x) * 4
            buf[i] = r
            buf[i + 1] = g
            buf[i + 2] = b
            buf[i + 3] = 255
            x += 1
        y += 1


def _set(buf: bytearray, x: int, y: int, rgb: tuple[int, int, int]) -> None:
    if x < 0 or y < 0 or x >= TILE or y >= TILE:
        return
    i = (y * TILE + x) * 4
    buf[i] = rgb[0]
    buf[i + 1] = rgb[1]
    buf[i + 2] = rgb[2]
    buf[i + 3] = 255


def _rect(buf: bytearray, x0: int, y0: int, x1: int, y1: int, rgb: tuple[int, int, int]) -> None:
    y = y0
    while y <= y1:
        x = x0
        while x <= x1:
            _set(buf, x, y, rgb)
            x += 1
        y += 1


def _icon(kind: str) -> bytearray:
    base = {
        "wire": (90, 55, 30),
        "junction": (120, 80, 40),
        "power": (30, 55, 110),
        "switch": (90, 80, 40),
        "lamp": (70, 70, 60),
        "lamp_on": (40, 30, 10),
        "clock": (20, 70, 80),
        "nand": (40, 25, 70),
        "and": (25, 40, 90),
        "or": (90, 45, 20),
        "not": (90, 25, 35),
        "xor": (20, 70, 50),
        "terminal": (20, 50, 40),
        "battery": (20, 80, 40),
        "resistor": (120, 90, 40),
        "nmos": (40, 60, 110),
        "pmos": (110, 40, 80),
        "furnace": (80, 50, 40),
        "workbench": (110, 80, 40),
        "chip": (30, 120, 80),
        "capacitor": (50, 70, 120),
    }[kind]
    salt = {
        "wire": 1,
        "junction": 2,
        "power": 3,
        "switch": 4,
        "lamp": 5,
        "lamp_on": 6,
        "clock": 7,
        "nand": 8,
        "and": 9,
        "or": 10,
        "not": 11,
        "xor": 12,
        "terminal": 13,
        "battery": 14,
        "resistor": 15,
        "nmos": 16,
        "pmos": 17,
        "furnace": 18,
        "workbench": 19,
        "chip": 20,
        "capacitor": 21,
    }[kind]
    buf = bytearray(TILE * TILE * 4)
    _fill(buf, base, salt, 12)
    light = (_clamp(base[0] + 80), _clamp(base[1] + 80), _clamp(base[2] + 70))
    if kind == "wire":
        _rect(buf, 1, 7, 14, 8, (210, 130, 50))
    elif kind == "junction":
        _rect(buf, 1, 7, 14, 8, (220, 160, 70))
        _rect(buf, 7, 1, 8, 14, (220, 160, 70))
    elif kind == "power":
        _rect(buf, 4, 3, 11, 12, (230, 230, 230))
        _rect(buf, 6, 1, 9, 3, (40, 40, 40))
        _rect(buf, 5, 6, 10, 9, (40, 90, 180))
    elif kind == "switch":
        _rect(buf, 3, 11, 12, 13, (40, 40, 40))
        _rect(buf, 7, 4, 8, 11, (230, 210, 80))
    elif kind == "lamp":
        _rect(buf, 5, 4, 10, 10, (180, 180, 170))
    elif kind == "lamp_on":
        _rect(buf, 4, 3, 11, 11, (255, 230, 80))
        _rect(buf, 6, 5, 9, 8, (255, 255, 210))
    elif kind == "clock":
        _rect(buf, 4, 4, 11, 11, (230, 240, 240))
        _rect(buf, 7, 5, 8, 8, (20, 40, 50))
        _rect(buf, 8, 7, 11, 8, (20, 40, 50))
    elif kind == "not":
        _rect(buf, 3, 3, 4, 12, light)
        _rect(buf, 3, 3, 10, 4, light)
        _rect(buf, 9, 3, 10, 12, light)
        _set(buf, 12, 12, light)
    elif kind == "furnace":
        _rect(buf, 3, 2, 12, 13, (40, 30, 28))
        _rect(buf, 5, 8, 10, 12, (220, 120, 40))
    elif kind == "workbench":
        _rect(buf, 1, 6, 14, 8, (90, 60, 30))
        _rect(buf, 3, 9, 4, 14, (70, 48, 24))
        _rect(buf, 11, 9, 12, 14, (70, 48, 24))
    elif kind == "chip":
        _rect(buf, 4, 4, 11, 11, (20, 80, 50))
        _rect(buf, 2, 6, 3, 7, (200, 200, 180))
        _rect(buf, 12, 6, 13, 7, (200, 200, 180))
        _rect(buf, 6, 2, 7, 3, (200, 200, 180))
        _rect(buf, 6, 12, 7, 13, (200, 200, 180))
    elif kind == "capacitor":
        _rect(buf, 4, 3, 6, 12, (220, 220, 230))
        _rect(buf, 9, 3, 11, 12, (220, 220, 230))
    else:
        # A small plus / cross so binary gates read as devices, colour tells them apart.
        _rect(buf, 3, 7, 12, 8, light)
        _rect(buf, 7, 3, 8, 12, light)
        if kind == "nand":
            _set(buf, 13, 7, light)
            _set(buf, 13, 8, light)
        if kind == "xor":
            _rect(buf, 2, 4, 2, 11, light)
    return buf


def _terrain_tile(mat: M.Material) -> bytearray:
    buf = bytearray(TILE * TILE * 4)
    _fill(buf, mat.rgb, mat.id * 17 + 3, 28)
    if mat.id == M.GRASS:
        y = 0
        while y < TILE:
            x = 0
            while x < TILE:
                if hash4(9, x, y, mat.id) % 5 == 0:
                    _set(buf, x, y, (40, 110, 35))
                x += 1
            y += 1
    elif mat.id == M.WATER:
        _rect(buf, 0, 5, 15, 6, (180, 220, 255))
        _rect(buf, 0, 11, 15, 12, (160, 200, 240))
    elif mat.id == M.WOOD:
        x = 0
        while x < TILE:
            if x % 4 == 0:
                _rect(buf, x, 0, x, 15, (80, 52, 28))
            x += 1
    elif mat.id in (M.IRON_ORE, M.COPPER_ORE, M.GOLD_ORE, M.BAUXITE):
        fleck = {
            M.IRON_ORE: (160, 70, 55),
            M.COPPER_ORE: (60, 170, 130),
            M.GOLD_ORE: (230, 190, 60),
            M.BAUXITE: (190, 80, 60),
        }[mat.id]
        n = 0
        while n < 10:
            x = hash4(mat.id, n, 1, 0) % TILE
            y = hash4(mat.id, n, 2, 0) % TILE
            _set(buf, x, y, fleck)
            _set(buf, x + 1, y, fleck)
            n += 1
    elif mat.id == M.QUARTZ:
        _rect(buf, 6, 2, 9, 13, (255, 250, 255))
        _rect(buf, 4, 6, 12, 9, (245, 240, 250))
    elif mat.id in (M.IRON, M.COPPER, M.ALUMINUM, M.GOLD, M.SILICON):
        _rect(buf, 2, 2, 3, 13, (255, 255, 255))
    return buf


def build_atlas() -> tuple[int, int, bytes, dict[int, int], int]:
    """Return width, height, RGBA bytes, material-id → tile index, lamp-on tile."""
    order: list[int] = [mat_id for mat_id in sorted(M.MATERIALS) if mat_id != M.AIR]
    tile_of: dict[int, int] = {}
    tiles: list[bytearray] = []
    for mat_id in order:
        mat = M.MATERIALS[mat_id]
        if mat.circuit:
            kind = mat.circuit
            tiles.append(_icon(kind))
        else:
            tiles.append(_terrain_tile(mat))
        tile_of[mat_id] = len(tiles) - 1
    tiles.append(_icon("lamp_on"))
    lamp_on_tile = len(tiles) - 1
    width = TILES_X * TILE
    height = TILES_Y * TILE
    image = bytearray(width * height * 4)
    index = 0
    while index < len(tiles):
        col = index % TILES_X
        row = index // TILES_X
        src = tiles[index]
        y = 0
        while y < TILE:
            x = 0
            while x < TILE:
                si = (y * TILE + x) * 4
                dx = col * TILE + x
                dy = row * TILE + y
                di = (dy * width + dx) * 4
                image[di] = src[si]
                image[di + 1] = src[si + 1]
                image[di + 2] = src[si + 2]
                image[di + 3] = src[si + 3]
                x += 1
            y += 1
        index += 1
    return width, height, bytes(image), tile_of, lamp_on_tile


def encode_png(width: int, height: int, rgba: bytes) -> bytes:
    if len(rgba) != width * height * 4:
        raise ValueError("RGBA buffer has the wrong size")

    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    raw = bytearray()
    stride = width * 4
    y = 0
    while y < height:
        raw.append(0)
        raw.extend(rgba[y * stride : (y + 1) * stride])
        y += 1
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(bytes(raw), 9)) + chunk(b"IEND", b"")
