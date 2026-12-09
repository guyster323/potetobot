"""Make a Linux-runnable copy of host/peer_main.c by stubbing the driver check."""
import pathlib
import sys

src = pathlib.Path(sys.argv[1]).read_text(encoding="utf-8")
needle = "static int grok_bot_is_driving(void) {"
if needle not in src:
    sys.exit("could not patch grok_bot_is_driving")
src = src.replace(needle, needle + "\n    return 1;", 1)
pathlib.Path(sys.argv[2]).write_text(src, encoding="utf-8", newline="")
