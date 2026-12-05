"""Draw native five-state sheets. This does not resize avatar WebP files.

A1 is a new 480x480 drawing in the A1 palette and can be packed.
B1, I1, E1, R3, and T1 are 160 preview sheets, not 480 board loops.
Grok is drawn in the poteto palette. It is not a copy of a poteto PNG.
Sunny extras are shifts and turns of the existing Sunny frames. f00 stays put.
"""

import hashlib
import shutil
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
FRAMES = ROOT / "assets" / "frames"
CORE = ("idle", "listening", "thinking", "tilt", "speaking")
AMOUNT = (0.2, 0.58, 1.0)


def fail(message):
    raise SystemExit(message)


def sx(canvas, value):
    return int(round(value * canvas / 480))


def blob(draw, canvas, cx, cy, rx, ry, fill):
    draw.ellipse(
        [sx(canvas, cx - rx), sx(canvas, cy - ry), sx(canvas, cx + rx), sx(canvas, cy + ry)],
        fill=fill,
    )


def face(draw, canvas, cx, cy, state, frame, ink, scale=1.0):
    amount = AMOUNT[frame]
    grow = 1 + (0.32 if state == "listening" else 0) * amount
    eye = 16 * scale * grow
    gap = 34 * scale
    pupil_dy = -8 * scale * amount if state == "thinking" else 0
    for sign in (-1, 1):
        ex = cx + sign * gap
        blob(draw, canvas, ex, cy, eye, eye * 1.08, (255, 255, 255))
        blob(draw, canvas, ex, cy + pupil_dy, eye * 0.46, eye * 0.5, ink)
        blob(
            draw,
            canvas,
            ex - eye * 0.28,
            cy - eye * 0.28 + pupil_dy,
            eye * 0.16,
            eye * 0.16,
            (255, 255, 255),
        )
    mouth_w = 18 * scale
    mouth_h = 7 * scale
    if state == "speaking":
        mouth_h = 8 * scale + 18 * scale * amount
    blob(draw, canvas, cx, cy + 36 * scale, mouth_w, mouth_h, (96, 48, 52))


def bob_of(state, frame):
    if state == "idle":
        return (0, 8, 0)[frame]
    if state == "listening":
        return -int(22 * AMOUNT[frame])
    return 0


def penguin(draw, canvas, colors, state, frame):
    dy = bob_of(state, frame)
    lift = int(28 * AMOUNT[frame]) if state == "listening" else 0
    blob(draw, canvas, 240, 278 + dy, 148, 168, colors["body"])
    blob(draw, canvas, 240, 312 + dy, 96, 118, colors["belly"])
    blob(draw, canvas, 112, 308 + dy - lift, 40, 72, colors["flipper"])
    blob(draw, canvas, 368, 308 + dy - lift, 40, 72, colors["flipper"])
    face(draw, canvas, 240, 250 + dy, state, frame, colors["ink"], 1.05)
    beak_h = 14 + (22 if state == "speaking" else 0) * AMOUNT[frame]
    blob(draw, canvas, 240, 308 + dy, 16, beak_h, colors["beak"])


def turtle(draw, canvas, colors, state, frame):
    dy = bob_of(state, frame)
    reach = int(18 * AMOUNT[frame]) if state == "listening" else 0
    blob(draw, canvas, 236, 286 + dy, 168, 108, colors["outline"])
    blob(draw, canvas, 236, 280 + dy, 154, 96, colors["body"])
    blob(draw, canvas, 196, 228 + dy, 118, 74, colors["outline"])
    blob(draw, canvas, 196, 222 + dy, 104, 60, colors["shell"])
    blob(draw, canvas, 352 + reach, 268 + dy, 52, 42, colors["outline"])
    blob(draw, canvas, 356 + reach, 266 + dy, 42, 34, colors["body"])
    for leg in ((150, 348), (230, 356), (300, 350)):
        blob(draw, canvas, leg[0], leg[1] + dy, 30, 16, colors["outline"])
    face(draw, canvas, 360 + reach, 262 + dy, state, frame, colors["ink"], 0.72)


def monkey(draw, canvas, colors, state, frame):
    dy = bob_of(state, frame)
    blob(draw, canvas, 132, 210 + dy, 48, 48, colors["fur"])
    blob(draw, canvas, 348, 210 + dy, 48, 48, colors["fur"])
    blob(draw, canvas, 146, 214 + dy, 28, 28, colors["inner"])
    blob(draw, canvas, 334, 214 + dy, 28, 28, colors["inner"])
    blob(draw, canvas, 240, 270 + dy, 150, 156, colors["fur"])
    blob(draw, canvas, 240, 292 + dy, 108, 112, colors["face"])
    face(draw, canvas, 240, 286 + dy, state, frame, colors["ink"], 1.0)


def narwhal(draw, canvas, colors, state, frame):
    dy = bob_of(state, frame)
    amount = AMOUNT[frame]
    horn = int(16 * amount) if state == "listening" else 0
    blob(draw, canvas, 118, 300 + dy, 36, 22, colors["body"])
    blob(draw, canvas, 230, 286 + dy, 130, 100, colors["body"])
    blob(draw, canvas, 318, 250 + dy, 78, 70, colors["face"])
    draw.polygon(
        [
            (sx(canvas, 340), sx(canvas, 210 + dy)),
            (sx(canvas, 392 + horn), sx(canvas, 132 + dy - horn)),
            (sx(canvas, 368), sx(canvas, 228 + dy)),
        ],
        fill=colors["horn"],
    )
    face(draw, canvas, 324, 258 + dy, state, frame, colors["ink"], 0.85)


def slug(draw, canvas, colors, state, frame):
    dy = bob_of(state, frame)
    amount = AMOUNT[frame]
    sway = int(20 * amount) if state == "listening" else 0
    blob(draw, canvas, 240, 300 + dy, 150, 90, colors["back"])
    blob(draw, canvas, 240, 328 + dy, 132, 70, colors["belly"])
    for side, origin in ((-1, 188), (1, 292)):
        top = 168 + dy - sway
        draw.line(
            [(sx(canvas, origin), sx(canvas, 250 + dy)), (sx(canvas, origin + side * 10), sx(canvas, top))],
            fill=colors["antenna"],
            width=max(2, sx(canvas, 8)),
        )
        blob(draw, canvas, origin + side * 10, top, 14, 14, colors["antenna"])
    face(draw, canvas, 240, 300 + dy, state, frame, colors["ink"], 0.9)


ORCA = (
    {
        "id": "A1",
        "canvas": 480,
        "draw": penguin,
        "colors": {
            "body": (47, 79, 122),
            "belly": (250, 243, 224),
            "flipper": (30, 58, 96),
            "beak": (232, 164, 122),
            "ink": (24, 32, 48),
        },
    },
    {
        "id": "B1",
        "canvas": 160,
        "draw": penguin,
        "colors": {
            "body": (18, 122, 128),
            "belly": (214, 242, 220),
            "flipper": (10, 86, 96),
            "beak": (232, 170, 150),
            "ink": (8, 40, 48),
        },
    },
    {
        "id": "I1",
        "canvas": 160,
        "draw": turtle,
        "colors": {
            "body": (242, 214, 150),
            "shell": (46, 122, 78),
            "outline": (122, 84, 42),
            "ink": (20, 72, 64),
        },
    },
    {
        "id": "E1",
        "canvas": 160,
        "draw": monkey,
        "colors": {
            "fur": (122, 72, 42),
            "face": (250, 236, 214),
            "inner": (92, 52, 36),
            "ink": (48, 28, 18),
        },
    },
    {
        "id": "R3",
        "canvas": 160,
        "draw": narwhal,
        "colors": {
            "body": (168, 140, 196),
            "face": (250, 236, 196),
            "horn": (236, 214, 170),
            "ink": (72, 48, 96),
        },
    },
    {
        "id": "T1",
        "canvas": 160,
        "draw": slug,
        "colors": {
            "back": (72, 84, 96),
            "belly": (250, 236, 214),
            "antenna": (48, 56, 64),
            "ink": (24, 28, 32),
        },
    },
)


def grok_star(draw, canvas, cx, cy, radius, fill):
    points = [
        (cx, cy - radius),
        (cx + radius * 0.28, cy - radius * 0.28),
        (cx + radius, cy),
        (cx + radius * 0.28, cy + radius * 0.28),
        (cx, cy + radius),
        (cx - radius * 0.28, cy + radius * 0.28),
        (cx - radius, cy),
        (cx - radius * 0.28, cy - radius * 0.28),
    ]
    draw.polygon([(sx(canvas, x), sx(canvas, y)) for x, y in points], fill=fill)


def draw_grok(canvas, state, frame):
    pose = "idle" if state == "tilt" else state
    amount = AMOUNT[frame]
    image = Image.new("RGB", (canvas, canvas), (0, 0, 0))
    draw = ImageDraw.Draw(image)
    dy = bob_of(pose, frame)
    blob(draw, canvas, 236, 132 + dy, 92, 52, (36, 30, 40))
    blob(draw, canvas, 312, 154 + dy, 40, 30, (36, 30, 40))
    blob(draw, canvas, 240, 176 + dy, 78, 86, (244, 198, 168))
    grow = 1 + (0.18 if pose == "listening" else 0) * amount
    pupil_dy = -6 * amount if pose == "thinking" else 0
    for center in (198, 282):
        blob(draw, canvas, center, 174 + dy, 30 * grow, 30 * grow, (36, 32, 30))
        blob(draw, canvas, center, 174 + dy, 22 * grow, 22 * grow, (226, 234, 238))
        blob(draw, canvas, center, 176 + dy + pupil_dy, 8, 8, (36, 32, 30))
        blob(draw, canvas, center - 6, 168 + dy + pupil_dy, 3, 3, (255, 255, 255))
    draw.rectangle(
        [sx(canvas, 226), sx(canvas, 170 + dy), sx(canvas, 254), sx(canvas, 178 + dy)],
        fill=(36, 32, 30),
    )
    mouth_h = 8 + (18 if pose == "speaking" else 0) * amount
    blob(draw, canvas, 240, 214 + dy, 16, mouth_h, (110, 48, 52))
    blob(draw, canvas, 240, 328 + dy, 74, 86, (240, 196, 52))
    draw.rectangle(
        [sx(canvas, 176), sx(canvas, 338 + dy), sx(canvas, 304), sx(canvas, 402 + dy)],
        fill=(128, 82, 46),
    )
    grok_star(draw, canvas, 240, 368 + dy, 16, (250, 236, 180))
    if pose == "thinking":
        steam_y = 78 - int(16 * amount)
        blob(draw, canvas, 300, steam_y + dy, 10, 8, (220, 220, 224))
        blob(draw, canvas, 322, steam_y - 16 + dy, 8, 6, (220, 220, 224))
    if state == "tilt":
        image = image.rotate((-5, -11, -16)[frame], resample=Image.NEAREST, fillcolor=(0, 0, 0))
    return image


def draw_orca(spec, state, frame):
    canvas = spec["canvas"]
    pose = "idle" if state == "tilt" else state
    image = Image.new("RGB", (canvas, canvas), (0, 0, 0))
    draw = ImageDraw.Draw(image)
    spec["draw"](draw, canvas, spec["colors"], pose, frame)
    if state == "tilt":
        image = image.rotate((-5, -11, -16)[frame], resample=Image.NEAREST, fillcolor=(0, 0, 0))
    return image


def write_sheet(character, canvas_expected, painter):
    root = FRAMES / character
    if character == "poteto" or character == "sunny":
        fail(f"refusing to redraw {character}")
    if root.exists():
        for path in root.rglob("*.png"):
            path.unlink()
    for state in CORE:
        folder = root / state
        folder.mkdir(parents=True, exist_ok=True)
        for frame in range(3):
            image = painter(state, frame)
            if image.size != (canvas_expected, canvas_expected):
                fail(f"{character} {state} is {image.size}")
            image.save(folder / f"f0{frame}.png")


def shift_frame(source, dy, angle):
    image = Image.open(source).convert("RGB")
    if image.size != (480, 480):
        fail(f"{source} is {image.size}")
    if angle:
        image = image.rotate(angle, resample=Image.BICUBIC, fillcolor=(0, 0, 0))
    if dy:
        moved = Image.new("RGB", (480, 480), (0, 0, 0))
        moved.paste(image, (0, dy))
        image = moved
    return image


def write_sunny_motion():
    sunny = FRAMES / "sunny"
    idle0 = sunny / "idle" / "f00.png"
    idle1 = sunny / "idle" / "f01.png"
    listening = sunny / "listening" / "f00.png"
    thinking = sunny / "thinking" / "f00.png"
    before = {path: hashlib.sha256(path.read_bytes()).hexdigest() for path in (idle0, idle1, listening, thinking)}
    tilt = sunny / "tilt"
    tilt.mkdir(parents=True, exist_ok=True)
    for path in tilt.glob("*.png"):
        path.unlink()
    shift_frame(idle0, 0, -8).save(tilt / "f00.png")
    shutil.copyfile(idle1, tilt / "f01.png")
    shift_frame(idle0, 0, 8).save(tilt / "f02.png")
    shift_frame(listening, -12, 0).save(sunny / "listening" / "f01.png")
    shift_frame(listening, -22, 0).save(sunny / "listening" / "f02.png")
    shift_frame(thinking, -8, -4).save(sunny / "thinking" / "f01.png")
    shift_frame(thinking, -8, 4).save(sunny / "thinking" / "f02.png")
    after = {path: hashlib.sha256(path.read_bytes()).hexdigest() for path in before}
    if after != before:
        fail("sunny source frame changed")
    for folder in ("idle", "listening", "thinking", "tilt", "speaking"):
        count = len(list((sunny / folder).glob("f*.png")))
        if count < 2:
            fail(f"sunny {folder} has {count} frames")


def main():
    for spec in ORCA:
        write_sheet(spec["id"], spec["canvas"], lambda state, frame, spec=spec: draw_orca(spec, state, frame))
        print(f"drew {spec['id']} {spec['canvas']}")
    write_sheet("grok", 480, lambda state, frame: draw_grok(480, state, frame))
    print("drew grok 480")
    write_sunny_motion()
    print("sunny motion kept f00")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
