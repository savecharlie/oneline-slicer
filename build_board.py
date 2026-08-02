#!/usr/bin/env python3
"""Bake board.json into BOARD.html.

Firefox will not `fetch()` a sibling file over `file://` -- since FF 68 every
file gets its own opaque origin, so the page would silently show nothing. Rather
than run a server for a page Ivy opens by double-clicking, the data is inlined
at build time. board.json stays the single source of truth; this just carries it
across.

    python3 build_board.py        # after editing board.json

Ivy's own lane is NOT in here. It lives in her browser's localStorage, so
rebuilding this file never takes her card away from her.
"""
import json
import pathlib

HERE = pathlib.Path(__file__).resolve().parent
TMPL = HERE / "board_template.html"
DATA = HERE / "board.json"
OUT = HERE / "BOARD.html"

MARK = "/*__BOARD_JSON__*/null"


def main() -> None:
    data = json.loads(DATA.read_text())
    tmpl = TMPL.read_text()
    if MARK not in tmpl:
        raise SystemExit(f"marker {MARK!r} not in {TMPL.name} -- template changed?")
    OUT.write_text(tmpl.replace(MARK, json.dumps(data, ensure_ascii=False)))
    n = len(data["cards"])
    print(f"{OUT.name}: {n} cards, iris on "
          f"{(data.get('iris_slot') or {}).get('id', '-')}")


if __name__ == "__main__":
    main()
