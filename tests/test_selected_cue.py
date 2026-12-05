"""Host REPL of the compiled frame table and CUE face for each selected image.

The preserved images and firmware/main/frames.bin are not rewritten.
"""

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "host"))
sys.path.insert(0, str(ROOT / "tools"))
import gen_frames
import gui_characters
import gui_packs
import mvp_host

CORE = ("idle", "listening", "thinking", "tilt", "speaking")

def fail(message):
    raise SystemExit(message)


def main():
    blob = gen_frames.OUT_BIN
    before = blob.read_bytes()
    before_ns = blob.stat().st_mtime_ns
    table = gen_frames.OUT_C.read_bytes()
    for character in gui_packs.APPROVED:
        path = gui_packs.image_path(character)
        if not path.is_file():
            continue
        image = gui_packs.read_approved(character)
        if "error" in image:
            fail(f"{character} approved image {image}")
        print(f"image {character} bytes={image['bytes']} sha256={image['sha256']} table={character}")
    out_root = ROOT / "host" / "build-cue"
    for character in gui_packs.APPROVED:
        folder = out_root / character
        folder.mkdir(parents=True, exist_ok=True)
        include_extra = character == "poteto"
        loops = gen_frames.collect_loops((character,), include_extra=include_extra)
        table_path = folder / "frame_table.c"
        gen_frames.write_table(loops, table_path)
        exe = folder / "cue_boot.exe"
        mvp_host.run_compile(
            "cl /nologo /O2 /std:c11 /I firmware\\main /I host "
            f"/Fo:host\\build-cue\\{character}\\ /Fe:host\\build-cue\\{character}\\cue_boot.exe "
            "host\\cue_boot.c firmware\\main\\schedule.c firmware\\main\\companion.c "
            f"host\\build-cue\\{character}\\frame_table.c"
        )
        proc = subprocess.run([str(exe)], cwd=str(ROOT), capture_output=True, check=False)
        out = proc.stdout.decode("utf-8", "replace")
        err = proc.stderr.decode("utf-8", "replace")
        if proc.returncode != 0:
            fail(f"{character} cue exit {proc.returncode} {err}")
        if f"boot {character} idle" not in out or f"cue character {character}" not in out:
            fail(f"{character} boot {out}")
        for state in CORE:
            if f"face {character} {state} {character}/{state}/" not in out:
                fail(f"{character} face {state} missing in {out}")
        if f"cue-speak {character} speaking {character}/speaking/" not in out:
            fail(f"{character} speak cue {out}")
        if f"cue-prepare {character} tilt {character}/tilt/" not in out:
            fail(f"{character} prepare cue {out}")
        if f"speaking-to-idle idle bubble answer" not in out:
            fail(f"{character} idle answer {out}")
        if character != "poteto" and "poteto/" in out:
            fail(f"{character} cue used poteto {out}")
        if character == "poteto":
            if "sel-smile poteto poteto/smile/f00.png" not in out:
                fail(f"smile not observable {out}")
            if "sel-emphasis poteto poteto/emphasis/f00.png" not in out:
                fail(f"emphasis not observable {out}")
        print(out.strip())
    if blob.read_bytes() != before or blob.stat().st_mtime_ns != before_ns:
        fail("frames.bin changed")
    if gen_frames.OUT_C.read_bytes() != table:
        fail("frame_table.c changed")
    from PIL import Image

    for stem in gui_characters.ORCA_AVATAR_IDS:
        if stem in gui_packs.APPROVED:
            continue
        preview = Image.open(ROOT / "assets" / "frames" / stem / "idle" / "f00.png")
        counts = {state: len(list((ROOT / "assets" / "frames" / stem / state).glob("f*.png"))) for state in CORE}
        print(f"preview {stem} {preview.size[0]}x{preview.size[1]} counts={counts} pack=preview-only")
        if preview.size == (480, 480):
            fail(f"{stem} was enlarged")
    print("selected cue ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
