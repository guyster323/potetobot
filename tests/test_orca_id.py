"""Stable Orca ids. Display names stay on the label. No chat id is stored."""

import sys
from pathlib import Path

HOST = Path(__file__).resolve().parents[1] / "host"
sys.path.insert(0, str(HOST))

import gui_providers

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "host" / "gui_page.html").read_text(encoding="utf-8")

BOTS = [
    {"id": "953ef127-b440-45e1-ab4c-90b1116afc55", "name": "It'sMe"},
    {"id": "poteto-id-1", "name": "Poteto"},
]


def fail(message):
    raise SystemExit(message)


def main():
    top = gui_providers.choose_bot("", BOTS)
    if top != BOTS[0]["id"]:
        fail(f"first run {top}")
    if gui_providers.migrate_bot_id("", BOTS) != "":
        fail("empty settings were filled")
    if gui_providers.migrate_bot_id("Poteto", BOTS) != "poteto-id-1":
        fail("name was not migrated")
    if gui_providers.migrate_bot_id(BOTS[0]["id"], BOTS) != BOTS[0]["id"]:
        fail("id was rewritten")
    if gui_providers.migrate_bot_id("It'sMe", BOTS) != BOTS[0]["id"]:
        fail("It'sMe name was not migrated")
    if gui_providers.migrate_bot_id("Missing", BOTS) is not None:
        fail("unknown name was accepted")
    if "input.value = bot.id" not in PAGE or "bot.name === settings.botId" in PAGE:
        fail("radio still stores the display name")
    if 'bot.name === "It\'sMe"' not in PAGE and "It'sMe" not in PAGE:
        fail("first run does not look for It'sMe")
    if "chatId" in PAGE and "settings.chatId" in PAGE:
        fail("settings store a chat id")
    print("first run selects the top It'sMe id")
    print("stored names migrate to stable ids")
    print("orca id path ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
