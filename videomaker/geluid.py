"""Muziek en geluidseffecten onder de stem.

Muziek (zelf downloaden uit de YouTube Audiobibliotheek, mp3):
    muziek/rustig/    rustige stukken (bouwen, eten, rust)
    muziek/spannend/  spanning, dreiging
    muziek/actie/     achtervolging, gevecht, ramp
Effecten (optioneel, anders maakt het script er zelf een paar):
    effecten/dreun/   bij twists / schokkende onthullingen
    effecten/whoosh/  bij het begin van actie
Per scène bepaalt "sfeer" in story.json (calm / tense / action / twist) wat er klinkt.
"""
import random
from pathlib import Path

HIER = Path(__file__).resolve().parent
MUZIEK = HIER / "muziek"
EFFECTEN = HIER / "effecten"
AAN = False  # muziek en effecten uitgezet op verzoek; True = weer aan
MAP_MUZIEK = {"calm": "rustig", "tense": "spannend", "action": "actie", "twist": "spannend"}
MAP_EFFECT = {"twist": "dreun", "action": "whoosh"}
MIN_BLOK = 20.0       # muziek wisselt niet vaker dan om de 20 s
MUZIEK_VOLUME = 0.30  # wordt nog zachter gezet als de stem praat
EFFECT_VOLUME = 0.55
MAX_EFFECTEN = 40
AUDIO = ["-ar", "44100", "-ac", "2"]

SYNTH = {  # simpele ingebouwde effecten als er geen eigen bestanden zijn
    "dreun": "aevalsrc=exprs='0.9*sin(2*PI*(70*exp(-1.8*t))*t)*exp(-2.2*t)':s=44100:d=1.8",
    "whoosh": "anoisesrc=d=0.9:c=pink:a=0.5,highpass=f=400,lowpass=f=3500,afade=t=in:d=0.4,afade=t=out:st=0.45:d=0.45,volume=4",
}


def _run(cmd):
    from maak_video import run
    return run(cmd)


def _duur(pad):
    from maak_video import duur
    return duur(pad)


def sfeer_van(scene):
    s = str(scene.get("sfeer", "tense")).lower()
    return s if s in MAP_MUZIEK else "tense"


def _bestanden(map_):
    return sorted(p for p in map_.glob("*") if p.suffix.lower() in (".mp3", ".wav", ".m4a", ".ogg"))


def _effect(naam):
    eigen = _bestanden(EFFECTEN / naam)
    if eigen:
        return eigen
    auto = EFFECTEN / "_auto" / f"{naam}.wav"
    if not auto.exists():
        auto.parent.mkdir(parents=True, exist_ok=True)
        _run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", SYNTH[naam], *AUDIO, str(auto)])
    return [auto]


def _blokken(sferen, duren):
    """Opeenvolgende scènes met dezelfde muzieksoort samenvoegen; korte blokken bij de vorige."""
    blokken = []  # [soort, duur]
    for s, d in zip(sferen, duren):
        soort = MAP_MUZIEK[s]
        if blokken and (blokken[-1][0] == soort or blokken[-1][1] < MIN_BLOK):
            blokken[-1][1] += d
        else:
            blokken.append([soort, d])
    if len(blokken) > 1 and blokken[-1][1] < MIN_BLOK:
        blokken[-2][1] += blokken.pop()[1]
    return blokken


def _muziekbed(sferen, duren, werk, rnd):
    soorten = {s: _bestanden(MUZIEK / s) for s in ("rustig", "spannend", "actie")}
    alles = [p for v in soorten.values() for p in v]
    oud = next((p for p in [werk.parent / "muziek.mp3", HIER / "projecten" / "muziek.mp3"] if p.exists()), None)
    if not alles and oud:
        alles = [oud]
    if not alles:
        return None
    delen = []
    for k, (soort, d) in enumerate(_blokken(sferen, duren)):
        keuze = soorten.get(soort) or soorten.get("spannend") or alles
        track = rnd.choice(keuze)
        deel = werk / f"muziek_{k:02d}.wav"
        fade = min(1.5, d / 3)
        _run(["ffmpeg", "-y", "-v", "error", "-stream_loop", "-1", "-i", str(track), "-t", f"{d:.3f}",
              "-af", f"afade=t=in:d={fade:.2f},afade=t=out:st={d - fade:.3f}:d={fade:.2f}", *AUDIO, str(deel)])
        delen.append(deel)
    lijst = werk / "muziek_lijst.txt"
    lijst.write_text("".join(f"file '{p.resolve().as_posix()}'\n" for p in delen))
    bed = werk / "muziek_bed.wav"
    _run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(lijst), str(bed)])
    return bed


def maak_geluid(stem_wav, sferen, duren, werk, seed, uit):
    """Mixt stem + muziek + effecten naar `uit` (wav). Zonder muziek/effecten: alleen de stem."""
    werk.mkdir(parents=True, exist_ok=True)
    if not AAN:  # alleen de stem
        _run(["ffmpeg", "-y", "-v", "error", "-i", str(stem_wav), *AUDIO, str(uit)])
        return uit
    rnd = random.Random(seed)
    bed = _muziekbed(sferen, duren, werk, rnd)

    effecten, t, vorige = [], 0.0, None
    for s, d in zip(sferen, duren):
        naam = MAP_EFFECT.get(s)
        if naam and not (s == "action" and vorige == "action"):  # whoosh alleen bij begin van actie
            effecten.append((t, rnd.choice(_effect(naam))))
        vorige, t = s, t + d
    effecten = effecten[:MAX_EFFECTEN]

    cmd = ["ffmpeg", "-y", "-v", "error", "-i", str(stem_wav)]
    filters = [f"[0:a]aformat=sample_rates=44100:channel_layouts=stereo,asplit=2[stem][sc]"]
    mix = ["[stem]"]
    n = 1
    if bed:
        cmd += ["-i", str(bed)]
        filters.append(f"[{n}:a]volume={MUZIEK_VOLUME}[bed0]")
        filters.append("[bed0][sc]sidechaincompress=threshold=0.02:ratio=6:attack=20:release=500[bed]")
        mix.append("[bed]")
        n += 1
    else:
        filters.append("[sc]anullsink")
    for k, (tijd, pad) in enumerate(effecten):
        cmd += ["-i", str(pad)]
        ms = int(tijd * 1000)
        filters.append(f"[{n}:a]aformat=sample_rates=44100:channel_layouts=stereo,"
                       f"adelay={ms}|{ms},volume={EFFECT_VOLUME}[fx{k}]")
        mix.append(f"[fx{k}]")
        n += 1
    filters.append(f"{''.join(mix)}amix=inputs={len(mix)}:duration=first:normalize=0,alimiter=limit=0.95[uit]")
    cmd += ["-filter_complex", ";".join(filters), "-map", "[uit]", *AUDIO, str(uit)]
    _run(cmd)
    return uit
