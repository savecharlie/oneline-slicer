"""Our own gcode should play our own song.

Ivy: *"when you send your gcode for cursive it does the normal song."*

The A1's start/finish jingles are M1006 blocks sitting inside the machine
start/end gcode. Orca prints get ours because a post-processing script swaps
them; anything WE generate never runs Orca, so it shipped the stock Bambu tune.

But `machine.learn` lifts the header off a reference Orca file wholesale, so our
emitted gcode already carries the paired sound markers -- which means the fix is
the same swap `a1_jukebox/orca_post.py` does, applied to our own output. No
splicing at motion boundaries, no worrying about where the motors are free: the
blocks land exactly where Bambu already put theirs.

The server (`a1-jingle.service`, port 8422) picks the song at this moment with a
Haiku that reads Ivy's live sessions and won't repeat a recent artist.

**A print must never break because the music didn't work.** Every failure path
here returns the text unchanged.

See `~/projects/a1_jukebox/INTEGRATE.md`.
"""
import json
import re
import urllib.request

URL = "http://127.0.0.1:8422/pick"
START = re.compile(r"^;=+ *start printer sound *=+ *$", re.M)
END = re.compile(r"^;=+ *printer finish +sound *=+ *$", re.M)


def _swap(text, mark, body):
    """Replace what lies BETWEEN a matched pair of markers, keeping both."""
    hits = list(mark.finditer(text))
    if len(hits) < 2:
        return text, False
    return text[:hits[0].end()] + "\n" + body + "\n" + text[hits[1].start():], True


def pick(timeout=25):
    """-> dict from the jukebox, or None. Never raises."""
    try:
        with urllib.request.urlopen(URL, timeout=timeout) as r:
            d = json.loads(r.read().decode())
        return None if "error" in d else d
    except Exception:
        return None


def apply(text, timeout=25):
    """-> (gcode, name_or_None). Unchanged text if anything at all goes wrong."""
    d = pick(timeout)
    if not d:
        return text, None
    try:
        out, ok1 = _swap(text, START, d["start"])
        out, ok2 = _swap(out, END, d["end"])
        if not (ok1 or ok2):
            return text, None
        return out, d.get("name")
    except Exception:
        return text, None
