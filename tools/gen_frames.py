"""Pack worker PNGs into the shared frame table and the firmware RLE blob."""

import struct
import sys
from pathlib import Path

try:
    from PIL import Image
except ImportError:
    import subprocess

    subprocess.check_call([sys.executable, "-m", "pip", "install", "pillow"])
    from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
FRAMES = ROOT / "assets" / "frames"
OUT_C = ROOT / "firmware" / "main" / "frame_table.c"
OUT_BIN = ROOT / "firmware" / "main" / "frames.bin"

CHARACTERS = ("poteto", "sunny", "grok", "A1")
FACTORY_CHARACTERS = ("poteto", "sunny")
CORE_PACKS = frozenset({"grok", "A1"})
CORE_STATES = ("idle", "listening", "thinking", "tilt", "speaking")
EXPRESSIONS = (
    "idle",
    "listening",
    "thinking",
    "speaking",
    "tilt",
    "breath",
    "emphasis",
    "smile",
    "happy",
    "surprised",
    "sleepy",
    "dizzy",
    "wink",
)
# The all-character blob still omits these. A selected poteto pack may add
# them when free bytes cover one existing loop. They are the on-disk art,
# not a procedural blink, and they are never scaled up from an icon.
SKIP_LOOPS = frozenset({("poteto", "emphasis"), ("poteto", "smile")})
EXTRA_LOOPS = frozenset({("poteto", "smile"), ("poteto", "emphasis")})
CANVAS = 480
BYTES_PER_PIXEL = 2
DMA_STRIP_ROWS = 24
# One full-frame decode buffer in PSRAM, and the existing 24-row internal DMA strip.
PSRAM_FRAME_BYTES = CANVAS * CANVAS * BYTES_PER_PIXEL
INTERNAL_DMA_BYTES = CANVAS * DMA_STRIP_ROWS * BYTES_PER_PIXEL
# Bytes of potetobot.bin that are not frames.bin. The factory partition is
# 8388608 bytes, so the largest blob that still links is factory minus this
# overhead. Measured 2026-11-24 from potetobot.bin 7518928 minus frames.bin 7199282.
FIRMWARE_RESERVE_BYTES = 319646
PARTITIONS = ROOT / "firmware" / "partitions.csv"


def rgb565(r, g, b):
    return ((r & 0xF8) << 8) | ((g & 0xFC) << 3) | (b >> 3)


def encode_rle(pixels):
    parts = []
    index = 0
    total = len(pixels)
    while index < total:
        black = pixels[index] == 0
        run = 1
        limit = min(total - index, 0x7FFF)
        while run < limit and (pixels[index + run] == 0) == black:
            if not black and run >= 0x7FFF:
                break
            run += 1
        if black:
            parts.append(struct.pack("<H", 0x8000 | run))
        else:
            parts.append(struct.pack("<H", run))
            for value in pixels[index : index + run]:
                parts.append(struct.pack("<H", value))
        index += run
    return b"".join(parts)


def load_frame(path):
    image = Image.open(path).convert("RGB")
    if image.size != (CANVAS, CANVAS):
        raise SystemExit(f"{path} is {image.size[0]}x{image.size[1]}, expected {CANVAS}x{CANVAS}")
    pixels = []
    for r, g, b in image.getdata():
        pixels.append(rgb565(r, g, b))
    return pixels


def factory_app_bytes():
    for raw in PARTITIONS.read_text(encoding="utf-8").splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        parts = [part.strip() for part in line.split(",")]
        if len(parts) >= 5 and parts[0] == "factory" and parts[1] == "app":
            return int(parts[4], 0)
    raise SystemExit(f"{PARTITIONS} has no factory app partition")


def frame_blob_budget():
    reserve = FIRMWARE_RESERVE_BYTES
    factory = factory_app_bytes()
    if reserve <= 0 or reserve >= factory:
        raise SystemExit(f"firmware reserve {reserve} does not fit factory {factory}")
    return factory - reserve


def enforce_budget(blob_size):
    if CANVAS != 480 or BYTES_PER_PIXEL != 2:
        raise SystemExit("canvas stays 480 and pixels stay RGB565")
    if DMA_STRIP_ROWS != 24 or INTERNAL_DMA_BYTES != CANVAS * 24 * BYTES_PER_PIXEL:
        raise SystemExit("internal DMA strip stays 24 rows")
    if PSRAM_FRAME_BYTES != CANVAS * CANVAS * BYTES_PER_PIXEL:
        raise SystemExit("PSRAM decode buffer stays one 480x480 RGB565 frame")
    budget = frame_blob_budget()
    if blob_size > budget:
        raise SystemExit(f"frames.bin is {blob_size} bytes, budget is {budget} bytes")
    return budget


def frame_files(character, expression, include_extra=False):
    pair = (character, expression)
    if pair in SKIP_LOOPS and not (include_extra and pair in EXTRA_LOOPS):
        return []
    folder = FRAMES / character / expression
    if not folder.is_dir():
        return []
    files = sorted(folder.glob("f*.png"))
    return files


def expressions_for(character, include_extra):
    del include_extra
    if character in CORE_PACKS:
        return list(CORE_STATES)
    return list(EXPRESSIONS)


def collect_loops(characters, include_extra=False):
    loops = []
    for character in characters:
        for expression in expressions_for(character, include_extra):
            files = frame_files(character, expression, include_extra=include_extra)
            if character in CORE_PACKS and not files:
                raise SystemExit(f"{character}/{expression} has no 480 frames")
            payloads = []
            rels = []
            for path in files:
                rel = f"{character}/{expression}/{path.name}"
                payload = encode_rle(load_frame(path))
                payloads.append(payload)
                rels.append(rel)
            loops.append((character, expression, rels, payloads))
    return loops


def build_blob(loops):
    dir_size = 8
    for _character, _expression, rels, _payloads in loops:
        dir_size += 16 + 16 + 4 + (8 * len(rels))
    payload_offset = dir_size
    directory = bytearray()
    directory += struct.pack("<IH", 0x31525450, len(loops))
    directory += struct.pack("<H", 0)
    cursor = payload_offset
    payload_blob = bytearray()
    for character, expression, rels, payloads in loops:
        name_c = character.encode("ascii")[:15]
        name_e = expression.encode("ascii")[:15]
        directory += name_c + b"\0" * (16 - len(name_c))
        directory += name_e + b"\0" * (16 - len(name_e))
        directory += struct.pack("<HH", len(rels), 0)
        for payload in payloads:
            directory += struct.pack("<II", cursor, len(payload))
            cursor += len(payload)
            payload_blob += payload
    if len(directory) != dir_size:
        raise SystemExit(f"directory size {len(directory)} != planned {dir_size}")
    for character, expression, _rels, _payloads in loops:
        if len(expression) > 15 or len(character) > 15:
            raise SystemExit(f"{character}/{expression} exceeds the 16-byte name field")
    blob = directory + payload_blob
    enforce_budget(len(blob))
    return bytes(blob)


def directory_rows(blob):
    if len(blob) < 8 or blob[:4] != b"PTR1":
        raise SystemExit("frames blob magic")
    loops = struct.unpack_from("<H", blob, 4)[0]
    offset = 8
    rows = []
    for _index in range(loops):
        if offset + 36 > len(blob):
            raise SystemExit("frames blob directory")
        character = blob[offset : offset + 16].split(b"\0", 1)[0].decode("ascii")
        expression = blob[offset + 16 : offset + 32].split(b"\0", 1)[0].decode("ascii")
        count = struct.unpack_from("<H", blob, offset + 32)[0]
        payload = 0
        frame = offset + 36
        for _frame in range(count):
            if frame + 8 > len(blob):
                raise SystemExit("frames blob frame")
            _data_off, data_len = struct.unpack_from("<II", blob, frame)
            payload += data_len
            frame += 8
        rows.append(
            {
                "character": character,
                "expression": expression,
                "count": count,
                "payload": payload,
            }
        )
        offset = frame
    return rows


def fullest_loop_bytes(blob):
    rows = directory_rows(blob)
    if not rows:
        raise SystemExit("frames blob has no loops")
    return max(row["payload"] for row in rows)


def extra_allowed(character):
    """Smile and emphasis pack when free app bytes cover the fullest loop.

    A procedural blink is rejected. The 4KB Orca icons are not enlarged into
    this loop. Blink stays out even if a folder appears.
    """
    if character != "poteto":
        return False
    if (FRAMES / character / "blink").exists():
        return False
    if not frame_files(character, "smile", include_extra=True):
        return False
    if not frame_files(character, "emphasis", include_extra=True):
        return False
    plain = build_blob(collect_loops((character,), include_extra=False))
    free = factory_app_bytes() - (FIRMWARE_RESERVE_BYTES + len(plain))
    bar = fullest_loop_bytes(OUT_BIN.read_bytes())
    return free >= bar


def pack_character(character, include_extra=None):
    if character not in CHARACTERS:
        raise SystemExit(f"unknown character {character}")
    if include_extra is None:
        include_extra = extra_allowed(character)
    return build_blob(collect_loops((character,), include_extra=include_extra))


def write_table(loops, path):
    lines = []
    lines.append("#include <string.h>")
    lines.append("")
    lines.append("typedef struct {")
    lines.append("    const char *character;")
    lines.append("    const char *expression;")
    lines.append("    int count;")
    lines.append("    const char *const *paths;")
    lines.append("} poteto_packed_loop_t;")
    lines.append("")
    for character, expression, rels, _payloads in loops:
        symbol = f"k_{character}_{expression}"
        if rels:
            joined = ", ".join(c_string(rel) for rel in rels)
            lines.append(f"static const char *const {symbol}[] = {{{joined}}};")
        else:
            lines.append(f"static const char *const {symbol}[] = {{0}};")
    lines.append("")
    lines.append("static const poteto_packed_loop_t k_loops[] = {")
    for character, expression, rels, _payloads in loops:
        symbol = f"k_{character}_{expression}"
        lines.append(
            f'    {{{c_string(character)}, {c_string(expression)}, {len(rels)}, {symbol}}},'
        )
    lines.append("};")
    lines.append("")
    lines.append("int poteto_frame_count(const char *character, const char *expression) {")
    lines.append("    size_t i;")
    lines.append("    for (i = 0; i < sizeof(k_loops) / sizeof(k_loops[0]); i++) {")
    lines.append("        if (strcmp(k_loops[i].character, character) == 0 &&")
    lines.append("            strcmp(k_loops[i].expression, expression) == 0) {")
    lines.append("            return k_loops[i].count;")
    lines.append("        }")
    lines.append("    }")
    lines.append("    return -1;")
    lines.append("}")
    lines.append("")
    lines.append("const char *poteto_frame_path(const char *character, const char *expression, int index) {")
    lines.append("    size_t i;")
    lines.append("    for (i = 0; i < sizeof(k_loops) / sizeof(k_loops[0]); i++) {")
    lines.append("        if (strcmp(k_loops[i].character, character) == 0 &&")
    lines.append("            strcmp(k_loops[i].expression, expression) == 0) {")
    lines.append("            if (index < 0 || index >= k_loops[i].count) {")
    lines.append("                return 0;")
    lines.append("            }")
    lines.append("            return k_loops[i].paths[index];")
    lines.append("        }")
    lines.append("    }")
    lines.append("    return 0;")
    lines.append("}")
    lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8")


def c_string(text):
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'


def write_loops(loops):
    blob = build_blob(loops)
    budget = frame_blob_budget()
    OUT_BIN.parent.mkdir(parents=True, exist_ok=True)
    OUT_BIN.write_bytes(blob)
    write_table(loops, OUT_C)
    packed = sum(len(rels) for _character, _expression, rels, _payloads in loops)
    names = []
    for character, _expression, _rels, _payloads in loops:
        if character not in names:
            names.append(character)
    print(
        f"packed {packed} frames into {OUT_BIN} ({OUT_BIN.stat().st_size} bytes), "
        f"budget {budget} bytes, characters {','.join(names)}"
    )
    return blob


def write_factory():
    """Factory table: poteto and sunny, with poteto smile and emphasis omitted."""
    return write_loops(collect_loops(FACTORY_CHARACTERS, include_extra=False))


def write_selected(character):
    """One character. Poteto keeps smile and emphasis; every other id stays plain."""
    if character not in CHARACTERS:
        raise SystemExit(f"unknown character {character}")
    return write_loops(collect_loops((character,), include_extra=character == "poteto"))


def write_peer_table():
    # The peer can talk to any provisioned board, while each app embeds one pack.
    table = ROOT / "host" / "build" / "peer_frame_table.c"
    table.parent.mkdir(parents=True, exist_ok=True)
    loops = []
    for character in CHARACTERS:
        for expression in expressions_for(character, include_extra=False):
            paths = frame_files(character, expression, include_extra=character == "poteto")
            relatives = [path.relative_to(FRAMES).as_posix() for path in paths]
            loops.append((character, expression, relatives, []))
    write_table(loops, table)


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    if not args:
        write_selected("poteto")
        return 0
    if args == ["--factory"]:
        write_factory()
        return 0
    if args == ["--peer-table"]:
        write_peer_table()
        return 0
    if len(args) == 2 and args[0] == "--character":
        write_selected(args[1])
        return 0
    raise SystemExit("usage: gen_frames.py [--factory | --character NAME | --peer-table]")


if __name__ == "__main__":
    main()
