"""Maakt een geanimeerde verhaalvideo van een story.json, alleen met gratis diensten.

- Beelden: Cloudflare Workers AI (gratis dagtegoed), Pollinations (met sleutel) of lokale Forge/A1111.
- Stem:    edge-tts (gratis Microsoft-stemmen, geen sleutel), met timing per woord.
- Montage: ffmpeg (zoom, ondertitels met gele kernwoorden, optionele muziek).

Gebruik:
    python maak_video.py projecten/zombie
    python maak_video.py projecten/zombie --staand          # 9:16 voor Shorts/TikTok
    python maak_video.py projecten/zombie --beelden lokaal  # eigen GPU via Forge/A1111
    python maak_video.py projecten/zombie --test            # zonder internet, nep-beelden en stilte
"""
import argparse
import asyncio
import base64
import json
import re
import shutil
import subprocess
import sys
import time
import urllib.parse
from pathlib import Path

FPS = 30
WOORDEN_PER_ONDERTITEL = 3
GEEL = "&H0000D7FF&"  # ASS-kleuren zijn BGR
WIT = "&H00FFFFFF&"


def run(cmd, cwd=None):
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit(f"Fout bij: {' '.join(map(str, cmd))}\n{r.stderr[-2000:]}")
    return r.stdout


def duur(pad):
    return float(run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                      "-of", "csv=p=0", str(pad)]).strip())


# ---------- beelden ----------

def beeld_prompt(story, scene):
    tekst = scene["beeld"]
    namen = [f"{n}: {o}" for n, o in story.get("personages", {}).items() if n.lower() in tekst.lower()]
    delen = [tekst]
    if namen:
        delen.append("Characters: " + "; ".join(namen))
    delen.append(story.get("stijl", ""))
    delen.append("no text, no letters, no watermark")
    return ". ".join(d for d in delen if d)


def sleutels():
    pad = Path(__file__).with_name("sleutels.json")
    return json.loads(pad.read_text(encoding="utf-8")) if pad.exists() else {}


class Geweigerd(Exception):
    pass


def opnieuw(functie, *a):
    for poging in range(5):
        try:
            if functie(*a):
                return True
        except Geweigerd:
            return False
        except Exception as e:  # netwerkfout: opnieuw proberen
            print(f"    poging {poging + 1}: {e}")
        time.sleep(10 * (poging + 1))
    return False


def beeld_cloudflare(prompt, seed, pad, s, veilig=None):
    import requests
    url = (f"https://api.cloudflare.com/client/v4/accounts/{s['cloudflare_account_id']}"
           "/ai/run/@cf/black-forest-labs/flux-1-schnell")
    for p in [prompt, veilig]:
        if not p:
            continue
        r = requests.post(url, timeout=180, headers={"Authorization": f"Bearer {s['cloudflare_token']}"},
                          json={"prompt": p[:2000], "steps": 8})
        if r.ok:
            pad.write_bytes(base64.b64decode(r.json()["result"]["image"]))
            return True
        print(f"    status {r.status_code}: {r.text[:160]}")
        if r.status_code in (401, 403):
            sys.exit("Cloudflare-sleutel klopt niet. Controleer sleutels.json.")
        if r.status_code == 429 and "daily" in r.text:
            sys.exit("Gratis dagtegoed op. Draai na 01:00 hetzelfde commando opnieuw; klaar werk blijft bewaard.")
        if r.status_code != 400:
            return False  # tijdelijk probleem: opnieuw proberen
        print("    geweigerd door filter, probeer eenvoudiger prompt")
    raise Geweigerd()


def beeld_pollinations(prompt, seed, w, h, pad, s):
    import requests
    url = ("https://gen.pollinations.ai/image/" + urllib.parse.quote(prompt) +
           f"?width={w}&height={h}&seed={seed}&nologo=true&model=flux")
    r = requests.get(url, timeout=180, headers={"Authorization": f"Bearer {s['pollinations_key']}"})
    if r.ok and r.headers.get("content-type", "").startswith("image"):
        pad.write_bytes(r.content)
        return True
    print(f"    status {r.status_code}: {r.text[:200]}")
    if r.status_code == 402:
        sys.exit("Pollinations-tegoed op. Gebruik Cloudflare (zie README).")
    return False


def beeld_lokaal(prompt, seed, w, h, pad, url):
    import requests
    r = requests.post(url.rstrip("/") + "/sdapi/v1/txt2img", timeout=600, json={
        "prompt": prompt, "negative_prompt": "text, letters, watermark, realistic photo, blurry",
        "seed": seed, "width": w, "height": h, "steps": 25, "cfg_scale": 6})
    if not r.ok:
        print(f"    lokale generator gaf status {r.status_code}")
        return False
    pad.write_bytes(base64.b64decode(r.json()["images"][0]))
    return True


def beeld_test(i, w, h, pad):
    kleur = ["0x6b8e23", "0x8b5a2b", "0x4682b4", "0xb8860b", "0x556b2f"][i % 5]
    run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", f"color=c={kleur}:s={w}x{h}",
         "-f", "lavfi", "-i", f"testsrc=s={w // 3}x{h // 3}", "-filter_complex",
         "[0][1]overlay=(W-w)/2:(H-h)/2", "-frames:v", "1", str(pad)])
    return True


def maak_beelden(story, map_, args, w, h):
    beelden = map_ / "beelden"
    beelden.mkdir(exist_ok=True)
    basis_seed = int(story.get("seed", 1234))
    paden, vorige = [], None
    for i, scene in enumerate(story["scenes"]):
        bestaand = sorted(beelden.glob(f"{i + 1:04d}.*"))
        pad = bestaand[0] if bestaand else beelden / f"{i + 1:04d}.jpg"
        if not pad.exists():
            print(f"  beeld {i + 1}/{len(story['scenes'])}")
            seed = basis_seed + i
            prompt = beeld_prompt(story, scene)
            if args.test:
                ok = beeld_test(i, w, h, pad)
            elif args.beelden == "lokaal":
                pad = pad.with_suffix(".png")
                ok = opnieuw(beeld_lokaal, prompt, seed, w, h, pad, args.sd_url)
            elif args.beelden == "cloudflare":
                veilig = f"family friendly children's cartoon. {scene['beeld']}. {story.get('stijl', '')}"
                ok = opnieuw(beeld_cloudflare, prompt, seed, pad, args.sleutels, veilig)
            else:
                ok = opnieuw(beeld_pollinations, prompt, seed, w, h, pad, args.sleutels)
            if not ok:
                if vorige is None:
                    sys.exit("Eerste beeld mislukt. Probeer later opnieuw; klaar werk blijft bewaard.")
                print("    mislukt, vorig beeld wordt hergebruikt (zet later zelf een beeld in de map)")
                pad = vorige
        paden.append(pad)
        vorige = pad
    return paden


# ---------- stem ----------

def woorden_van(tekst):
    """Splitst tekst in woorden; *woord* = geel kernwoord."""
    uit = []
    for stuk in re.findall(r"\*[^*]+\*|\S+", tekst):
        if stuk.startswith("*") and stuk.endswith("*") and len(stuk) > 2:
            uit += [(w, True) for w in stuk[1:-1].split()]
        else:
            uit.append((stuk.replace("*", ""), False))
    return uit


async def tts_scene(tekst, stem, tempo, mp3):
    import edge_tts
    comm = edge_tts.Communicate(tekst, stem, rate=tempo, boundary="WordBoundary")
    tijden = []
    with open(mp3, "wb") as f:
        async for c in comm.stream():
            if c["type"] == "audio":
                f.write(c["data"])
            elif c["type"] == "WordBoundary":
                tijden.append(c["offset"] / 1e7)
    return tijden


def maak_stem(story, map_, args):
    audio = map_ / "audio"
    audio.mkdir(exist_ok=True)
    stem = story.get("stem", "en-US-AndrewNeural")
    tempo = story.get("tempo", "+5%")
    resultaat = []
    for i, scene in enumerate(story["scenes"]):
        woorden = woorden_van(scene["tekst"])
        schoon = " ".join(w for w, _ in woorden)
        wav = audio / f"{i + 1:04d}.wav"
        tijd_json = audio / f"{i + 1:04d}.json"
        if not wav.exists():
            print(f"  stem {i + 1}/{len(story['scenes'])}")
            if args.test:
                run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "anullsrc=r=24000:cl=mono",
                     "-t", f"{0.4 * len(woorden) + 0.3:.2f}", str(wav)])
                tijden = []
            else:
                mp3 = audio / f"{i + 1:04d}.mp3"
                for poging in range(4):
                    try:
                        tijden = asyncio.run(tts_scene(schoon, stem, tempo, mp3))
                        break
                    except Exception as e:
                        print(f"    poging {poging + 1}: {e}")
                        time.sleep(5 * (poging + 1))
                else:
                    sys.exit("Stem maken mislukt. Draai opnieuw; klaar werk blijft bewaard.")
                run(["ffmpeg", "-y", "-v", "error", "-i", str(mp3), "-ar", "24000", "-ac", "1", str(wav)])
                mp3.unlink()
            tijd_json.write_text(json.dumps(tijden))
        tijden = json.loads(tijd_json.read_text()) if tijd_json.exists() else []
        d = duur(wav)
        if len(tijden) != len(woorden):  # geen bruikbare timing: verdeel op woordlengte
            totaal = sum(len(w) + 2 for w, _ in woorden)
            t, tijden = 0.1, []
            for w, _ in woorden:
                tijden.append(t)
                t += (d - 0.3) * (len(w) + 2) / totaal
        resultaat.append({"wav": wav, "duur": d, "woorden": woorden, "tijden": tijden})
    return resultaat


# ---------- ondertitels ----------

def ass_tijd(t):
    h, rest = divmod(max(t, 0), 3600)
    m, s = divmod(rest, 60)
    return f"{int(h)}:{int(m):02d}:{s:05.2f}"


def maak_ondertitels(stukken, pad, w, h, staand):
    grootte = int(h * (0.045 if staand else 0.055))
    marge = int(h * (0.30 if staand else 0.06))
    regels = [
        "[Script Info]", "ScriptType: v4.00+", f"PlayResX: {w}", f"PlayResY: {h}", "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, OutlineColour, BackColour, Bold, "
        "BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV",
        f"Style: Default,Arial Black,{grootte},{WIT},&H00000000&,&H80000000&,1,1,"
        f"{max(3, grootte // 12)},2,2,40,40,{marge}", "",
        "[Events]", "Format: Layer, Start, End, Style, Text",
    ]
    start = 0.0
    for s in stukken:
        n = len(s["woorden"])
        for g in range(0, n, WOORDEN_PER_ONDERTITEL):
            groep = s["woorden"][g:g + WOORDEN_PER_ONDERTITEL]
            b = start + s["tijden"][g]
            e = start + (s["tijden"][g + WOORDEN_PER_ONDERTITEL] if g + WOORDEN_PER_ONDERTITEL < n else s["duur"])
            tekst = " ".join((f"{{\\c{GEEL}}}{wd.upper()}{{\\c{WIT}}}" if geel else wd.upper())
                             for wd, geel in groep)
            regels.append(f"Dialogue: 0,{ass_tijd(b)},{ass_tijd(e)},Default,{tekst}")
        start += s["duur"]
    pad.write_text("\n".join(regels) + "\n", encoding="utf-8")


# ---------- montage ----------

def maak_clip(beeld, frames, i, w, h, uit):
    z = 0.10  # 10% zoom per scène
    beweging = i % 4
    if beweging == 0:    # inzoomen op midden
        zoom = f"1+{z}*on/{frames}"
        x, y = "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"
    elif beweging == 1:  # uitzoomen
        zoom = f"1+{z}-{z}*on/{frames}"
        x, y = "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"
    elif beweging == 2:  # schuiven naar rechts
        zoom = f"1+{z}"
        x, y = f"(iw-iw/zoom)*on/{frames}", "ih/2-(ih/zoom/2)"
    else:                # schuiven naar links
        zoom = f"1+{z}"
        x, y = f"(iw-iw/zoom)*(1-on/{frames})", "ih/2-(ih/zoom/2)"
    vf = (f"scale={w * 2}:{h * 2}:force_original_aspect_ratio=increase,crop={w * 2}:{h * 2},"
          f"zoompan=z='{zoom}':x='{x}':y='{y}':d={frames}:s={w}x{h}:fps={FPS},format=yuv420p")
    run(["ffmpeg", "-y", "-v", "error", "-loop", "1", "-i", str(beeld), "-vf", vf,
         "-frames:v", str(frames), "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", str(uit)])


def monteer(story, map_, beelden, stukken, w, h, staand, uitnaam):
    clips = map_ / "clips"
    clips.mkdir(exist_ok=True)
    lijst, t = [], 0.0
    for i, (beeld, s) in enumerate(zip(beelden, stukken)):
        frames = round((t + s["duur"]) * FPS) - round(t * FPS)
        t += s["duur"]
        clip = clips / f"{i + 1:04d}_{w}x{h}_{frames}.mp4"
        if not clip.exists() or clip.stat().st_mtime < Path(beeld).stat().st_mtime:
            print(f"  clip {i + 1}/{len(beelden)}")
            maak_clip(beeld, max(frames, 1), i, w, h, clip)
        lijst.append(f"file '{clip.name}'")
    (clips / "lijst.txt").write_text("\n".join(lijst) + "\n")
    run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", "lijst.txt",
         "-c", "copy", "../beeld.mp4"], cwd=clips)

    (map_ / "audio" / "lijst.txt").write_text("\n".join(f"file '{s['wav'].name}'" for s in stukken) + "\n")
    run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", "lijst.txt",
         "../stem.wav"], cwd=map_ / "audio")

    maak_ondertitels(stukken, map_ / "ondertitels.ass", w, h, staand)

    muziek = next((p for p in [map_ / "muziek.mp3", map_.parent / "muziek.mp3"] if p.exists()), None)
    cmd = ["ffmpeg", "-y", "-v", "error", "-i", "beeld.mp4", "-i", "stem.wav"]
    if muziek:
        cmd += ["-stream_loop", "-1", "-i", str(muziek.resolve()), "-filter_complex",
                "[2:a]volume=0.12[m];[1:a][m]amix=inputs=2:duration=first:dropout_transition=0[a]",
                "-map", "0:v", "-map", "[a]"]
    else:
        cmd += ["-map", "0:v", "-map", "1:a"]
    cmd += ["-vf", "ass=ondertitels.ass", "-c:v", "libx264", "-preset", "medium", "-crf", "20",
            "-c:a", "aac", "-b:a", "192k", "-shortest", uitnaam]
    run(cmd, cwd=map_)


def main():
    p = argparse.ArgumentParser(description="Maak een verhaalvideo van story.json")
    p.add_argument("map", help="projectmap met story.json")
    p.add_argument("--staand", action="store_true", help="9:16 (Shorts/TikTok) i.p.v. 16:9")
    p.add_argument("--beelden", choices=["auto", "cloudflare", "pollinations", "lokaal"], default="auto")
    p.add_argument("--sd-url", default="http://127.0.0.1:7860", help="adres van Forge/A1111")
    p.add_argument("--test", action="store_true", help="zonder internet: nep-beelden en stilte")
    args = p.parse_args()

    if not shutil.which("ffmpeg"):
        sys.exit("ffmpeg ontbreekt. Installeer met: winget install ffmpeg")
    args.sleutels = sleutels()
    if args.beelden == "auto" and not args.test:
        if args.sleutels.get("cloudflare_token") and args.sleutels.get("cloudflare_account_id"):
            args.beelden = "cloudflare"
        elif args.sleutels.get("pollinations_key"):
            args.beelden = "pollinations"
        else:
            sys.exit("Geen beelddienst ingesteld. Vul sleutels.json in (zie README, stap Cloudflare).")
    map_ = Path(args.map)
    story = json.loads((map_ / "story.json").read_text(encoding="utf-8"))
    w, h = (1080, 1920) if args.staand else (1920, 1080)
    gw, gh = (768, 1344) if args.staand else (1344, 768)  # generatie-formaat, wordt opgeschaald

    print(f"1/3 beelden ({len(story['scenes'])} scènes)")
    beelden = maak_beelden(story, map_, args, gw, gh)
    print("2/3 stem")
    stukken = maak_stem(story, map_, args)
    print("3/3 montage")
    naam = re.sub(r"[^\w-]+", "_", story.get("titel", "video")).strip("_") or "video"
    uit = f"{naam}{'_staand' if args.staand else ''}.mp4"
    monteer(story, map_, beelden, stukken, w, h, args.staand, uit)
    print(f"Klaar: {map_ / uit}  ({sum(s['duur'] for s in stukken):.0f} s)")


if __name__ == "__main__":
    main()
