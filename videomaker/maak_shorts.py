"""Maakt staande Shorts uit een project (hergebruikt beelden en stem van de lange video).

Opbouw (om kijkers binnen te halen):
  1. Hook (±2 s): het spannendste beeld + een schokkende zin ("This is the moment ...").
  2. Het spannende stuk uit het verhaal, eindigt op de engste zin, zonder afloop.
  3. Slotzin: "... Full story on my channel!"
  Bovenin staat de hele tijd een korte kop (bv. "DAY 41: THEY GOT IN").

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
from geluid import maak_geluid, sfeer_van

W, H = 1080, 1920
EIND_DUUR = 2.0
MAX_DUUR = 45.0  # korter = meer mensen kijken tot het einde
SLOT = "Full story on my channel!"


SPANNEND = ("twist", "action")


def _sfeer(story, i):
    return str(story["scenes"][i].get("sfeer", "")).lower()


def _naar_spannend_einde(story, b, n):
    """Schuif het einde naar de dichtstbijzijnde twist/action-scène (max 4 scènes verder of terug)."""
    if _sfeer(story, b) in SPANNEND:
        return b
    for stap in range(1, 5):
        for kandidaat in (b + stap, b - stap):
            if 0 < kandidaat < n - 1 and _sfeer(story, kandidaat) in SPANNEND:
                return kandidaat
    return b


def segmenten(story):
    """2 Shorts op spannende momenten; eindigen altijd op een twist/action-scène als die er is."""
    n = len(story["scenes"])
    uit = []
    for s in story.get("shorts", [])[:2]:
        try:
            a, b = int(s["start"]), int(s["eind"])
        except (KeyError, ValueError, TypeError):
            continue
        if 0 <= a < b < n - 1:
            b = _naar_spannend_einde(story, b, n)
            a = min(a, b - 8)  # minstens ±9 scènes zodat het verhaal te volgen is
            uit.append((max(a, 0), b))
    if len(uit) < 2:  # zelf de spannendste momenten zoeken: twists, verspreid over het verhaal
        twists = [i for i in range(15, n - 2) if _sfeer(story, i) == "twist"]
        twists = twists or [i for i in range(15, n - 2) if _sfeer(story, i) == "action"]
        for t in twists:
            if all(abs(t - b) > 25 for _, b in uit):
                uit.append((max(t - 12, 0), t))
            if len(uit) == 2:
                break
    if not uit:
        uit = [(n // 3 - 12, n // 3), (2 * n // 3 - 12, 2 * n // 3)]
    return [(max(0, a), min(b, n - 1)) for a, b in uit[:2] if min(b, n - 1) > max(0, a)] or [(0, n - 1)]


def _info(story, nr):
    shorts = story.get("shorts") or []
    return shorts[nr - 1] if len(shorts) >= nr else {}


def gesproken(tekst, d, naam, story, test, geel_woorden=()):
    """Spreekt een losse zin in met dezelfde stem als de video."""
    woorden = [(w, w.strip("!.,?").lower() in geel_woorden) for w in tekst.split()]
    wav = d / f"{naam}.wav"
    tijden = []
    if test:
        mv.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "anullsrc=r=24000:cl=mono",
                "-t", f"{0.35 * len(woorden) + 0.5:.2f}", str(wav)])
    else:
        mp3 = d / f"{naam}.mp3"
        tijden = mv.spreek(tekst, mp3, story, d.parent)
        mv.run(["ffmpeg", "-y", "-v", "error", "-i", str(mp3), "-af", "apad=pad_dur=0.4",
                "-ar", "24000", "-ac", "1", str(wav)])
    duur = mv.duur(wav)
    if len(tijden) != len(woorden):
        tijden = [i * (duur - 0.4) / len(woorden) for i in range(len(woorden))]
    return {"wav": wav, "duur": duur, "woorden": woorden, "tijden": tijden}


def hook_stuk(story, d, nr, test):
    """Eerste 2 seconden: schokkende zin die nieuwsgierig maakt."""
    tekst = _info(story, nr).get("hook") or "This is the moment everything went wrong."
    return gesproken(tekst, d, "hook", story, test, ("moment", "wrong", "never", "dead", "alone"))


def slot_stuk(story, d, nr, test):
    """Uitgesproken slotzin, eindigt altijd met 'Full story on my channel!'."""
    tekst = _info(story, nr).get("slotzin") or SLOT
    if "full story on my channel" not in tekst.lower():
        tekst = f"{tekst.rstrip()} {SLOT}"
    return gesproken(tekst, d, "einde", story, test, ("full", "story", "channel"))


def kop_van(story, nr):
    info = _info(story, nr)
    kop = info.get("kop") or " ".join((info.get("titel") or story.get("titel", "")).split()[:4])
    return kop[:32]


def maak_short(story, map_, beelden, stukken, a, b, nr, test):
    d = map_ / f"short{nr}"
    d.mkdir(exist_ok=True)
    hook = hook_stuk(story, d, nr, test)
    einde = slot_stuk(story, d, nr, test)
    sel = list(range(a, b + 1))
    while len(sel) > 3 and sum(stukken[i]["duur"] for i in sel) + hook["duur"] + einde["duur"] > MAX_DUUR:
        sel.pop(0)  # van voren inkorten: het spannende einde blijft
    # hook toont het spannendste beeld (het einde) als voorproefje, met klap-zoom
    st = [hook] + [stukken[i] for i in sel] + [einde]
    bl = [beelden[sel[-1]]] + [beelden[i] for i in sel] + [beelden[sel[-1]]]
    sf = ["twist"] + [sfeer_van(story["scenes"][i]) for i in sel] + ["twist"]

    lijst, t = [], 0.0
    for k, (beeld, s) in enumerate(zip(bl, st)):
        frames = round((t + s["duur"]) * mv.FPS) - round(t * mv.FPS)
        t += s["duur"]
        clip = d / f"{k:03d}.mp4"
        mv.maak_clip(beeld, max(frames, 1), k, W, H, clip, sf[k])
        lijst.append(f"file '{clip.name}'")
    (d / "lijst.txt").write_text("\n".join(lijst) + "\n")
    mv.run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", "lijst.txt",
            "-c", "copy", "beeld.mp4"], cwd=d)
    (d / "audio.txt").write_text(
        "\n".join(f"file '{Path(s['wav']).resolve().as_posix()}'" for s in st) + "\n")
    mv.run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", "audio.txt",
            "stem.wav"], cwd=d)
    mv.maak_ondertitels(st, d / "ondertitels.ass", W, H, True, kop=kop_van(story, nr))
    maak_geluid(d / "stem.wav", sf, [x["duur"] for x in st], d / "geluid", f"short{nr}", d / "mix.wav")
    mv.run(["ffmpeg", "-y", "-v", "error", "-i", "beeld.mp4", "-i", "mix.wav", "-vf", "ass=ondertitels.ass",
            "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-c:a", "aac", "-b:a", "192k",
            "-shortest", f"../short{nr}.mp4"], cwd=d)
    return map_ / f"short{nr}.mp4", t


def main():
    p = argparse.ArgumentParser()
    p.add_argument("map")
    p.add_argument("--test", action="store_true")
    p.add_argument("--aantal", type=int, default=2)
    args = p.parse_args()
    map_ = Path(args.map)
    story = json.loads((map_ / "story.json").read_text(encoding="utf-8"))

    s = mv.sleutels()
    dienst = "cloudflare" if s.get("cloudflare_token") else "pollinations"
    a = Namespace(test=args.test, beelden=dienst, sleutels=s, sd_url="http://127.0.0.1:7860")
    beelden = mv.maak_beelden(story, map_, a, 1344, 768)  # al gemaakt: wordt hergebruikt
    stukken = mv.maak_stem(story, map_, a)

    for nr, (begin, eind) in enumerate(segmenten(story)[:args.aantal], 1):
        print(f"  short {nr}: scènes {begin + 1}-{eind + 1}")
        pad, duur = maak_short(story, map_, beelden, stukken, begin, eind, nr, args.test)
        print(f"  klaar: {pad} ({duur:.0f} s)")


if __name__ == "__main__":
    sys.exit(main())
