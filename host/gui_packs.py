"""Approved application images used by both the web catalog and installer."""

import hashlib
import re
import sys
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import gen_frames

APP_LIMIT = 8388608
CORE = gen_frames.CORE_STATES
PATH_RE = re.compile(rb"(poteto|sunny|grok|A1)/[a-z]+/f\d+\.png")
APPROVED = {
    "poteto": (6416528, "67a49bddd8957a29b5716116e52ef6b4da2dbe07f4d111f5e284940d8b282483", "selected"),
    "sunny": (5711648, "13835f7f7f8ad9e43700c3c121d8203d7a6de8830eba4f196d68f2405086fb3d", "sunny"),
    "A1": (2858560, "f54b6c2ecb78fe41b33c7690531e56c1e200131e6c09671e6195f4cbe856a785", "a1"),
    "grok": (1751264, "c83cddf5aec3e631723732373730bfa2eac8a48cbedc02b56d112c0dc1428859", "grok"),
}


def release_path(character):
    return ROOT / "firmware" / "packs" / character / "potetobot.bin"


def image_path(character):
    path = release_path(character)
    if path.exists():
        return path
    return ROOT / "firmware" / f"build-{APPROVED[character][2]}" / path.name


def image_expressions(character, data):
    runtime = {item.decode("ascii") for item in PATH_RE.findall(data)}
    if runtime != {character} or len(data) > APP_LIMIT:
        return None
    expressions = {}
    start = 0
    while (index := data.find(b"PTR1", start)) >= 0:
        start = index + 4
        try:
            rows = gen_frames.directory_rows(data[index:])
        except (SystemExit, UnicodeDecodeError):
            continue
        if any(row["character"] != character for row in rows):
            return None
        for row in rows:
            name = row["expression"]
            expressions[name] = expressions.get(name, 0) + row["count"]
    if any(not expressions.get(state) or f"{character}/{state}/f00.png".encode("ascii") not in data for state in CORE):
        return None
    return expressions


def read_approved(character):
    if character not in APPROVED:
        return {"error": "character pack"}
    path = image_path(character)
    size, pinned_digest, _legacy_dir = APPROVED[character]
    try:
        with path.open("rb") as image:
            data = image.read(APP_LIMIT + 1)
    except OSError:
        return {"error": "approved image changed"}
    digest = hashlib.sha256(data).hexdigest()
    if len(data) != size or digest != pinned_digest or len(data) > APP_LIMIT:
        return {"error": "approved image changed", "bytes": len(data), "sha256": digest}
    expressions = image_expressions(character, data)
    if expressions is None:
        return {"error": "ptr1"}
    return {
        "path": path.relative_to(ROOT).as_posix(),
        "absolute": str(path),
        "bytes": len(data),
        "sha256": digest,
        "expressions": expressions,
    }


@lru_cache(maxsize=len(APPROVED))
def _catalog_approval(character, path, stamp, pinned):
    return "error" not in read_approved(character)


def uploadable_ids():
    available = set()
    for character, pinned in APPROVED.items():
        path = image_path(character)
        try:
            stat = path.stat()
        except OSError:
            continue
        stamp = stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns
        if _catalog_approval(character, path, stamp, pinned):
            available.add(character)
    return available
