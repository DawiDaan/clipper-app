"""Maakt 2 staande Shorts uit een project (hergebruikt beelden en stem van de lange video).

Gebruik:
    python maak_shorts.py projecten/<map>
    python maak_shorts.py projecten/<map> --test
Resultaat: short1.mp4, short2.mp4 in de projectmap.
"""
import argparse
import json
import sys
from argparse import Namespace
from pathlib import Path

import maak_video as mv

W, H = 1080, 1920
EIND_DUUR = 2.0
MAX_DUUR = 55.0


def segmenten(story):
    n = len(story["scenes"])
    uit = []
    for s in story.get("shorts", [])[:2]:
        try:
            a, b = int(s["start"]), int(s["eind"])
        except (KeyError, ValueError, TypeError):
            continue
        if 0 <= a < b < n:
            uit.append((a, b))
    if not uit:
        uit = [(0, min(14, n - 1)), (n // 2, min(n // 2 + 14, n - 1))]
    return uit


def maak_short(map_, beelden, stukken, a, b, nr):
    d = map_ / f"short{nr}"
    d.mkdir(exist_ok=True)
    sel = list(range(a, b + 1))
    while len(sel) > 3 and sum(stukken[i]["duur"] for i in sel) + EIND_DUUR > MAX_DUUR:
        sel.pop()

    stil = d / "einde.wav"
    mv.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "anullsrc=r=24000:cl=mono",
            "-t", str(EIND_DUUR), str(stil)])
    einde = {"wav": stil, "duur": EIND_DUUR, "tijden": [0, 0, 0, 1, 1],
             "woorden": [("FULL", True), ("STORY", True), ("ON", False), ("MY", False), ("CHANNEL", True)]}
    st = [stukken[i] for i in sel] + [einde]
    bl = [beelden[i] for i in sel] + [beelden[sel[-1]]]

    lijst, t = [], 0.0
    for k, (beeld, s) in enumerate(zip(bl, st)):
        frames = round((t + s["duur"]) * mv.FPS) - round(t * mv.FPS)
        t += s["duur"]
        clip = d / f"{k:03d}.mp4"
        mv.maak_clip(beeld, max(frames, 1), k, W, H, clip)
        lijst.append(f"file '{clip.name}'")
    (d / "lijst.txt").write_text("\n".join(lijst) + "\n")
    mv.run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", "lijst.txt",
            "-c", "copy", "beeld.mp4"], cwd=d)
    (d / "audio.txt").write_text(
        "\n".join(f"file '{Path(s['wav']).resolve().as_posix()}'" for s in st) + "\n")
    mv.run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", "audio.txt",
            "stem.wav"], cwd=d)
    mv.maak_ondertitels(st, d / "ondertitels.ass", W, H, True)
    mv.run(["ffmpeg", "-y", "-v", "error", "-i", "beeld.mp4", "-i", "stem.wav", "-vf", "ass=ondertitels.ass",
            "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-c:a", "aac", "-b:a", "192k",
            "-shortest", f"../short{nr}.mp4"], cwd=d)
    return map_ / f"short{nr}.mp4", t


def main():
    p = argparse.ArgumentParser()
    p.add_argument("map")
    p.add_argument("--test", action="store_true")
    args = p.parse_args()
    map_ = Path(args.map)
    story = json.loads((map_ / "story.json").read_text(encoding="utf-8"))

    s = mv.sleutels()
    dienst = "cloudflare" if s.get("cloudflare_token") else "pollinations"
    a = Namespace(test=args.test, beelden=dienst, sleutels=s, sd_url="http://127.0.0.1:7860")
    beelden = mv.maak_beelden(story, map_, a, 1344, 768)  # al gemaakt: wordt hergebruikt
    stukken = mv.maak_stem(story, map_, a)

    for nr, (begin, eind) in enumerate(segmenten(story), 1):
        print(f"  short {nr}: scènes {begin + 1}-{eind + 1}")
        pad, duur = maak_short(map_, beelden, stukken, begin, eind, nr)
        print(f"  klaar: {pad} ({duur:.0f} s)")


if __name__ == "__main__":
    sys.exit(main())
