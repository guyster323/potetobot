"""Check source packs and any separately provisioned approved application images."""

import sys
from tempfile import TemporaryDirectory
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "host"))
import gui_onboard
import gui_packs

from gui_packs import gen_frames

LIMIT = 8388608
CORE = ("idle", "listening", "thinking", "tilt", "speaking")


def fail(message):
    raise SystemExit(message)


def names(blob):
    return {row["character"] for row in gen_frames.directory_rows(blob)}


def expressions(blob, character):
    return {row["expression"] for row in gen_frames.directory_rows(blob) if row["character"] == character}


def counts(blob, character):
    return {
        row["expression"]: row["count"]
        for row in gen_frames.directory_rows(blob)
        if row["character"] == character
    }


def main():
    blob_path = gen_frames.OUT_BIN
    before = blob_path.read_bytes()
    before_mtime = blob_path.stat().st_mtime_ns
    table_path = gen_frames.OUT_C
    table_before = table_path.read_bytes()
    blink_dir = gen_frames.FRAMES / "poteto" / "blink"
    if blink_dir.exists():
        fail(f"blink frames are present at {blink_dir}")
    all_rows = gen_frames.directory_rows(before)
    all_names = {row["character"] for row in all_rows}
    if all_names != {"poteto"}:
        fail(f"selected source names {all_names}")
    poteto_rows = [row for row in all_rows if row["character"] == "poteto"]
    smile_row = next(row for row in poteto_rows if row["expression"] == "smile")
    emphasis_row = next(row for row in poteto_rows if row["expression"] == "emphasis")
    if smile_row["count"] != 5 or emphasis_row["count"] != 3:
        fail(f"selected table image source smile={smile_row['count']} emphasis={emphasis_row['count']}")
    grok = gen_frames.pack_character("grok")
    a1 = gen_frames.pack_character("A1")
    if names(grok) != {"grok"} or names(a1) != {"A1"}:
        fail(f"new pack names grok {names(grok)} A1 {names(a1)}")
    for blob, who in ((grok, "grok"), (a1, "A1")):
        got = counts(blob, who)
        for state in CORE:
            if got.get(state, 0) < 3:
                fail(f"{who} {state} count {got.get(state)}")
    try:
        gen_frames.pack_character("B1")
    except SystemExit:
        pass
    else:
        fail("B1 preview was packed")
    if "blink" in {row["expression"] for row in all_rows}:
        fail("default blob contains blink")
    bar = gen_frames.fullest_loop_bytes(before)
    plain = gen_frames.pack_character("poteto", include_extra=False)
    sunny = gen_frames.pack_character("sunny", include_extra=True)
    if names(plain) != {"poteto"} or names(sunny) != {"sunny"}:
        fail(f"pack names poteto {names(plain)} sunny {names(sunny)}")
    if "sunny" in names(plain) or "poteto" in names(sunny):
        fail("pack mixed characters")
    if "blink" in expressions(sunny, "sunny"):
        fail("sunny pack contains blink")
    sunny_counts = counts(sunny, "sunny")
    for state, least in (("idle", 2), ("listening", 3), ("thinking", 3), ("tilt", 3), ("speaking", 4)):
        if sunny_counts.get(state, 0) < least:
            fail(f"sunny {state} count {sunny_counts.get(state)}")
    if sunny_counts.get("smile", 0) < 1:
        fail("sunny smile missing")
    free_plain = LIMIT - (gen_frames.FIRMWARE_RESERVE_BYTES + len(plain))
    slack = free_plain >= bar
    extra = gen_frames.pack_character("poteto", include_extra=True)
    blink_added = "blink" in expressions(extra, "poteto")
    if blink_added:
        fail("blink was packed after the style check rejected a procedural blink")
    if names(extra) != {"poteto"}:
        fail(f"extra pack names {names(extra)}")
    if "blink" in expressions(plain, "poteto") or "blink" in expressions(extra, "poteto"):
        fail("poteto pack contains blink")
    if slack:
        if "smile" not in expressions(extra, "poteto") or "emphasis" not in expressions(extra, "poteto"):
            fail(f"slack missed smile/emphasis {expressions(extra, 'poteto')}")
        smile_count = next(row["count"] for row in gen_frames.directory_rows(extra) if row["expression"] == "smile")
        emphasis_count = next(row["count"] for row in gen_frames.directory_rows(extra) if row["expression"] == "emphasis")
        if smile_count < 2 or emphasis_count < 2:
            fail(f"transition frames smile={smile_count} emphasis={emphasis_count}")
    else:
        if "smile" in expressions(extra, "poteto") or "emphasis" in expressions(extra, "poteto"):
            fail("extra loops packed without slack")
    after = blob_path.read_bytes()
    if after != before or blob_path.stat().st_mtime_ns != before_mtime:
        fail("frames.bin changed")
    if table_path.read_bytes() != table_before:
        fail("frame_table.c changed")
    if before != extra:
        fail("default firmware blob differs from the generated Poteto pack")
    with TemporaryDirectory() as temp:
        generated_table = Path(temp) / "frame_table.c"
        loops = gen_frames.collect_loops(("poteto",), include_extra=True)
        gen_frames.write_table(loops, generated_table)
        if generated_table.read_text(encoding="utf-8") != table_path.read_text(encoding="utf-8"):
            fail("default firmware frame table differs from the generated Poteto table")
    for ident, blob in (("poteto", extra), ("sunny", sunny), ("A1", a1), ("grok", grok)):
        if not all(counts(blob, ident).get(state, 0) for state in CORE):
            fail(f"{ident} voice expression missing")
        print(f"frames {ident} bytes={len(blob)} budget={gen_frames.frame_blob_budget()}")

    from PIL import Image

    a1_frame = Image.open(ROOT / "assets" / "frames" / "A1" / "idle" / "f00.png").convert("RGB")
    a1_icon = Image.open(ROOT / "assets" / "avatars" / "A1.webp").convert("RGB").resize((480, 480))
    if a1_frame.size != (480, 480) or list(a1_frame.getdata()) == list(a1_icon.getdata()):
        fail("A1 board frame is not a native 480 drawing")
    grok_idle = (ROOT / "assets" / "frames" / "grok" / "idle" / "f00.png").read_bytes()
    for poteto_frame in (ROOT / "assets" / "frames" / "poteto").rglob("*.png"):
        if poteto_frame.read_bytes() == grok_idle:
            fail(f"grok copied {poteto_frame.name}")
    for stem in ("B1", "I1", "E1", "R3", "T1"):
        preview = Image.open(ROOT / "assets" / "frames" / stem / "idle" / "f00.png")
        if preview.size == (480, 480):
            fail(f"{stem} preview is a 480 loop")
        for state in CORE:
            count = len(list((ROOT / "assets" / "frames" / stem / state).glob("f*.png")))
            if count < 3:
                fail(f"{stem} {state} count {count}")
    for ident in ("poteto", "sunny", "A1", "grok"):
        uploaded = gui_onboard.dry_run_upload(gui_onboard.fresh_choice(), True, ident)
        if uploaded.get("ok") is not True or uploaded.get("openedPort") is not False or uploaded.get("virtual") is not True:
            fail(f"{ident} virtual upload {uploaded}")
        if uploaded.get("wire") != f"FLASH ok {ident} {uploaded.get('bytes')}":
            fail(f"{ident} wire {uploaded.get('wire')}")
        if uploaded.get("verified") is not True or uploaded.get("holder") != "voice":
            fail(f"{ident} handoff {uploaded}")
        path = gui_packs.image_path(ident)
        if path.is_file() or "--approved" in sys.argv:
            image = gui_packs.read_approved(ident)
            if "error" in image or image["bytes"] > LIMIT:
                fail(f"{ident} approved application {image}")
            print(f"approved {ident} bytes={image['bytes']} sha256={image['sha256']} path={image['path']}")
    for ident in ("B1", "I1", "E1", "R3", "T1"):
        blocked = gui_onboard.dry_run_upload(gui_onboard.fresh_choice(), True, ident)
        if blocked.get("ok") is not False or blocked.get("error") != "character pack" or blocked.get("openedPort") is not False:
            fail(f"{ident} preview upload {blocked}")
        print(f"upload {ident} preview=yes virtual openedPort={blocked.get('openedPort')} error={blocked.get('error')}")
    print("character pack ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
