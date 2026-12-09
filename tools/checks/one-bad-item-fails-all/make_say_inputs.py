"""Write SAY lines with 165 and 166 Hangul characters, each followed by a SEL command."""
from pathlib import Path
import sys

d = Path(sys.argv[1])
prefix = "SAY v1 answer "
for n, name in ((165, "say_165.txt"), (166, "say_166.txt")):
    body = prefix + ("가" * n) + "\nSEL v1 poteto speaking\n"
    (d / name).write_bytes(body.encode("utf-8"))
