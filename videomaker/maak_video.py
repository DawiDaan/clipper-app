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


STANDAARD_MODEL = "@cf/black-forest-labs/flux-1-schnell"


def cloudflare_aanvraag(model, prompt, s, w=1344, h=768):
    """Eén aanvraag naar Cloudflare Workers AI. Geeft (status, bytes of None, tekst)."""
    import requests
    url = f"https://api.cloudflare.com/client/v4/accounts/{s['cloudflare_account_id']}/ai/run/{model}"
    kop = {"Authorization": f"Bearer {s['cloudflare_token']}"}
    if "flux-1-schnell" in model:
        varianten = [("json", {"prompt": prompt[:2000], "steps": 8})]
    else:  # andere modellen: eerst met formaat, dan zonder, dan als formulier
        varianten = [("json", {"prompt": prompt[:2000], "width": w, "height": h}),
                     ("json", {"prompt": prompt[:2000]}),
                     ("form", {"prompt": prompt[:2000], "width": str(w), "height": str(h)})]
    r = None
    for soort, data in varianten:
        if soort == "json":
            r = requests.post(url, timeout=240, headers=kop, json=data)
        else:
            r = requests.post(url, timeout=240, headers=kop, files={k: (None, v) for k, v in data.items()})
        ondersteund = not (r.status_code == 400 and ("properties" in r.text or "multipart" in r.text.lower()
                                                     or "required" in r.text.lower()))
        if ondersteund:
            break
    if r.ok and r.headers.get("content-type", "").startswith("image"):
        return 200, r.content, ""
    if r.ok:
        res = r.json().get("result", r.json())
        img = res.get("image") if isinstance(res, dict) else None
        if img:
            return 200, base64.b64decode(img), ""
        return 500, None, f"geen beeld in antwoord: {r.text[:160]}"
    return r.status_code, None, r.text[:300]


def beeld_cloudflare(prompt, seed, pad, s, veilig=None, w=1344, h=768):
    model = s.get("cloudflare_model") or STANDAARD_MODEL
    for p in [prompt, veilig]:
        if not p:
            continue
        status, data, tekst = cloudflare_aanvraag(model, p, s, w, h)
        if data:
            pad.write_bytes(data)
            return True
        print(f"    status {status}: {tekst[:160]}")
        if status in (401, 403):
            sys.exit("Cloudflare-sleutel klopt niet. Controleer sleutels.json.")
        if status == 429 and "daily" in tekst:
            sys.exit("Gratis dagtegoed op. Draai na 01:00 hetzelfde commando opnieuw; klaar werk blijft bewaard.")
        if status != 400:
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
                ok = opnieuw(beeld_cloudflare, prompt, seed, pad, args.sleutels, veilig, w, h)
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
        elif uit and not re.search(r"[A-Za-z0-9]", stuk):  # los leesteken bij vorig woord
            uit[-1] = (uit[-1][0] + stuk.replace("*", ""), uit[-1][1])
        else:
            uit.append((stuk.replace("*", ""), False))
    return uit


async def tts_scene(tekst, stem, tempo, mp3, volledig=False):
    import edge_tts
    comm = edge_tts.Communicate(tekst, stem, rate=tempo, boundary="WordBoundary")
    tijden = []
    with open(mp3, "wb") as f:
        async for c in comm.stream():
            if c["type"] == "audio":
                f.write(c["data"])
            elif c["type"] == "WordBoundary":
                tijden.append((c["offset"] / 1e7, c["duration"] / 1e7, c["text"]) if volledig
                              else c["offset"] / 1e7)
    return tijden


def tts_met_pogingen(tekst, stem, tempo, mp3, pogingen=5, volledig=False):
    """Microsoft knipt de verbinding soms af bij veel aanvragen: wacht steeds langer en probeer opnieuw."""
    for poging in range(pogingen):
        try:
            tijden = asyncio.run(tts_scene(tekst, stem, tempo, mp3, volledig))
            if mp3.exists() and mp3.stat().st_size > 0:
                time.sleep(2)  # rustig aan, minder kans op blokkade
                return tijden
            raise RuntimeError("lege audio")
        except Exception as e:
            wacht = min(20 * (poging + 1), 180)
            print(f"    poging {poging + 1}: {str(e)[:90]} (wacht {wacht}s)")
            time.sleep(wacht)
    raise StemGeblokkeerd("Microsoft-stem niet bereikbaar")


class StemGeblokkeerd(Exception):
    pass


RESERVE_STEM = "@cf/deepgram/aura-1"
RESERVE_SPREKER = "orion"  # mannelijke vertellersstem


def tts_cloudflare(tekst, mp3, s):
    """Reservestem via Cloudflare Workers AI (betaald, geen IP-blokkade). Geen woordtijden."""
    import requests
    url = f"https://api.cloudflare.com/client/v4/accounts/{s['cloudflare_account_id']}/ai/run/{RESERVE_STEM}"
    kop = {"Authorization": f"Bearer {s['cloudflare_token']}"}
    for poging in range(5):
        try:
            r = requests.post(url, timeout=120, headers=kop,
                              json={"text": tekst, "speaker": RESERVE_SPREKER, "encoding": "mp3"})
            if r.ok and r.headers.get("content-type", "").startswith("audio"):
                mp3.write_bytes(r.content)
                return []
            if r.ok:
                res = r.json().get("result", r.json())
                data = res.get("audio") if isinstance(res, dict) else None
                if data:
                    mp3.write_bytes(base64.b64decode(data))
                    return []
            print(f"    reservestem poging {poging + 1}: {r.status_code} {r.text[:120]}")
        except Exception as e:
            print(f"    reservestem poging {poging + 1}: {str(e)[:100]}")
        time.sleep(10 * (poging + 1))
    sys.exit("Ook de reservestem (Cloudflare) werkt niet. Draai later opnieuw; klaar werk blijft bewaard.")


def stem_dienst(map_):
    """'edge' (Microsoft, gratis) of 'cloudflare' (reserve). Een video houdt overal dezelfde stem."""
    pad = map_ / "audio" / "dienst.txt"
    return pad.read_text().strip() if pad.exists() else "edge"


def spreek(tekst, mp3, story, map_):
    """Spreekt 1 tekst in met de stem van dit project (ook voor Shorts)."""
    if stem_dienst(map_) == "cloudflare":
        return tts_cloudflare(tekst, mp3, sleutels())
    return tts_met_pogingen(tekst, story.get("stem", "en-US-AndrewNeural"), story.get("tempo", "+5%"), mp3)


def naar_reservestem(map_):
    """Microsoft blokkeert: hele stem opnieuw met Cloudflare zodat de stem niet halverwege wisselt."""
    s = sleutels()
    if not s.get("cloudflare_token"):
        sys.exit("Microsoft-stem geblokkeerd en geen Cloudflare-sleutel. Draai later opnieuw.")
    audio = map_ / "audio"
    print("  Microsoft-stem geblokkeerd: hele stem opnieuw met reservestem (Cloudflare)")
    for f in list(audio.glob("*.wav")) + list(audio.glob("*.json")) + list(audio.glob("*.mp3")):
        f.unlink()
    (audio / "dienst.txt").write_text("cloudflare")


SCENES_PER_AANVRAAG = 10


def _letters(tekst):
    return re.sub(r"[^a-z0-9]", "", tekst.lower())


def stem_blok(scenes, nummers, audio, stem, tempo):
    """Spreekt meerdere scenes in 1 aanvraag in (veel minder kans op blokkade) en knipt
    het geluid per scene op de woordtijden. Geeft False als het knippen niet klopt."""
    teksten = [" ".join(w for w, _ in woorden_van(scenes[i]["tekst"])) for i in nummers]
    mp3, heel = audio / "blok.mp3", audio / "blok.wav"
    grenzen = tts_met_pogingen(" ".join(teksten), stem, tempo, mp3, volledig=True)
    run(["ffmpeg", "-y", "-v", "error", "-i", str(mp3), "-ar", "24000", "-ac", "1", str(heel)])
    mp3.unlink()
    # letterpositie waar elk woord van Microsoft begint
    pos, starts = 0, []
    for _, _, t in grenzen:
        starts.append(pos)
        pos += len(_letters(t))
    totaal = sum(len(_letters(t)) for t in teksten)
    if not grenzen or abs(pos - totaal) > max(3, totaal * 0.03):
        heel.unlink()
        return False

    def woord_op(letterpos):  # index van het Microsoft-woord dat deze letter bevat
        k = 0
        while k + 1 < len(starts) and starts[k + 1] <= letterpos:
            k += 1
        return k

    scene_start, eerste, p = [], [], 0
    for t in teksten:
        scene_start.append(p)
        eerste.append(woord_op(p))
        p += len(_letters(t))
    if len(set(eerste)) != len(eerste):
        heel.unlink()
        return False
    lengte = duur(heel)
    knip = [0.0]
    for k in range(1, len(nummers)):
        vorige = grenzen[eerste[k] - 1]
        knip.append((vorige[0] + vorige[1] + grenzen[eerste[k]][0]) / 2)
    knip.append(lengte)
    for k, i in enumerate(nummers):
        wav, tijd_json = audio / f"{i + 1:04d}.wav", audio / f"{i + 1:04d}.json"
        run(["ffmpeg", "-y", "-v", "error", "-i", str(heel), "-ss", f"{knip[k]:.3f}",
             "-to", f"{knip[k + 1]:.3f}", "-ar", "24000", "-ac", "1", str(wav)])
        lp, tijden = scene_start[k], []
        for w, _ in woorden_van(scenes[i]["tekst"]):
            if not _letters(w) and tijden:  # los leesteken: zelfde tijd als vorig woord
                tijden.append(tijden[-1])
                continue
            tijden.append(max(0.0, round(grenzen[woord_op(lp)][0] - knip[k], 3)))
            lp += len(_letters(w))
        tijd_json.write_text(json.dumps(tijden))
    heel.unlink()
    return True


def stem_in_blokken(story, audio, stem, tempo):
    scenes = story["scenes"]
    open_ = [i for i in range(len(scenes)) if not (audio / f"{i + 1:04d}.wav").exists()]
    blokken, huidig = [], []
    for i in open_:
        if huidig and (i != huidig[-1] + 1 or len(huidig) >= SCENES_PER_AANVRAAG):
            blokken.append(huidig)
            huidig = []
        huidig.append(i)
    if huidig:
        blokken.append(huidig)
    for b in blokken:
        print(f"  stem {b[0] + 1}-{b[-1] + 1}/{len(scenes)}")
        if not stem_blok(scenes, b, audio, stem, tempo):
            print("    knippen klopte niet, deze scenes los inspreken")


def maak_stem(story, map_, args):
    audio = map_ / "audio"
    audio.mkdir(exist_ok=True)
    stem = story.get("stem", "en-US-AndrewNeural")
    tempo = story.get("tempo", "+5%")
    if not args.test and stem_dienst(map_) == "edge":
        try:
            stem_in_blokken(story, audio, stem, tempo)
        except StemGeblokkeerd:
            naar_reservestem(map_)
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
                try:
                    tijden = spreek(schoon, mp3, story, map_)
                except StemGeblokkeerd:
                    naar_reservestem(map_)
                    return maak_stem(story, map_, args)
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


def maak_ondertitels(stukken, pad, w, h, staand, kop=None):
    grootte = int(h * (0.045 if staand else 0.055))
    marge = int(h * (0.30 if staand else 0.06))
    regels = [
        "[Script Info]", "ScriptType: v4.00+", f"PlayResX: {w}", f"PlayResY: {h}", "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, OutlineColour, BackColour, Bold, "
        "BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV",
        f"Style: Default,Arial Black,{grootte},{WIT},&H00000000&,&H80000000&,1,1,"
        f"{max(3, grootte // 12)},2,2,40,40,{marge}",
        f"Style: Kop,Arial Black,{int(h * 0.05)},{WIT},&H00000000&,&H00000000&,1,3,"
        f"{int(h * 0.012)},0,8,60,60,{int(h * 0.11)}", "",
        "[Events]", "Format: Layer, Start, End, Style, Text",
    ]
    if kop:  # vaste kop bovenin (Shorts): zwart blok, witte tekst, laatste woord geel
        w_ = kop.upper().split()
        tekst = " ".join(w_[:-1] + [f"{{\\c{GEEL}}}{w_[-1]}"]) if len(w_) > 1 else kop.upper()
        totaal = sum(x["duur"] for x in stukken)
        regels.append(f"Dialogue: 1,{ass_tijd(0)},{ass_tijd(totaal)},Kop,{tekst}")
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

def maak_clip(beeld, frames, i, w, h, uit, sfeer="tense"):
    """Beweging per sfeer: calm = langzaam, tense = normaal, action = snel + trillen, twist = klap-zoom + schok."""
    z = {"calm": 0.06, "tense": 0.10, "action": 0.16, "twist": 0.18}.get(sfeer, 0.10)
    midden_x, midden_y = "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"
    if sfeer == "twist":
        stoot = round(0.35 * FPS)
        zoom = f"1+{z}*min(on/{stoot},1)"
        x = f"{midden_x}+14*sin(on*2.9)*exp(-on/10)"
        y = f"{midden_y}+10*cos(on*3.3)*exp(-on/10)"
    else:
        beweging = i % 4
        if beweging == 0:    # inzoomen op midden
            zoom, x, y = f"1+{z}*on/{frames}", midden_x, midden_y
        elif beweging == 1:  # uitzoomen
            zoom, x, y = f"1+{z}-{z}*on/{frames}", midden_x, midden_y
        elif beweging == 2:  # schuiven naar rechts
            zoom, x, y = f"1+{z}", f"(iw-iw/zoom)*on/{frames}", midden_y
        else:                # schuiven naar links
            zoom, x, y = f"1+{z}", f"(iw-iw/zoom)*(1-on/{frames})", midden_y
        if sfeer == "action":  # trillende camera
            zoom = f"max({zoom},1.06)"
            x = f"{x}+7*sin(on*2.1)"
            y = f"{y}+5*cos(on*2.7)"
    vf = (f"scale={w * 2}:{h * 2}:force_original_aspect_ratio=increase,crop={w * 2}:{h * 2},"
          f"zoompan=z='{zoom}':x='{x}':y='{y}':d={frames}:s={w}x{h}:fps={FPS},format=yuv420p")
    run(["ffmpeg", "-y", "-v", "error", "-loop", "1", "-i", str(beeld), "-vf", vf,
         "-frames:v", str(frames), "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", str(uit)])


def monteer(story, map_, beelden, stukken, w, h, staand, uitnaam):
    clips = map_ / "clips"
    clips.mkdir(exist_ok=True)
    lijst, t = [], 0.0
    from geluid import sfeer_van
    sferen = [sfeer_van(sc) for sc in story["scenes"]]
    for i, (beeld, s) in enumerate(zip(beelden, stukken)):
        frames = round((t + s["duur"]) * FPS) - round(t * FPS)
        t += s["duur"]
        clip = clips / f"{i + 1:04d}_{w}x{h}_{frames}_{sferen[i]}.mp4"
        if not clip.exists() or clip.stat().st_mtime < Path(beeld).stat().st_mtime:
            print(f"  clip {i + 1}/{len(beelden)}")
            maak_clip(beeld, max(frames, 1), i, w, h, clip, sferen[i])
        lijst.append(f"file '{clip.name}'")
    (clips / "lijst.txt").write_text("\n".join(lijst) + "\n")
    run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", "lijst.txt",
         "-c", "copy", "../beeld.mp4"], cwd=clips)

    (map_ / "audio" / "lijst.txt").write_text("\n".join(f"file '{s['wav'].name}'" for s in stukken) + "\n")
    run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", "lijst.txt",
         "../stem.wav"], cwd=map_ / "audio")

    maak_ondertitels(stukken, map_ / "ondertitels.ass", w, h, staand, kop=story.get("kop") if staand else None)

    from geluid import maak_geluid
    print("  muziek en effecten")
    maak_geluid(map_ / "stem.wav", sferen, [s["duur"] for s in stukken], map_ / "geluid",
                story.get("titel", ""), map_ / "mix.wav")
    cmd = ["ffmpeg", "-y", "-v", "error", "-i", "beeld.mp4", "-i", "mix.wav", "-map", "0:v", "-map", "1:a"]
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
