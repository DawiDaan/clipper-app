"""Maakt een losse verhaal-Short (±40 s): een eigen kort verhaal met twist, staande beelden,
1-2 grote woorden in het midden en af en toe een gesplitst beeld (boven/onder).

Gebruik:
    python maak_verhaal_short.py projecten/short_test --schrijf        # verhaal laten schrijven + video maken
    python maak_verhaal_short.py projecten/short_test --schrijf --onderwerp "a boy and his grandpa"
    python maak_verhaal_short.py projecten/short_test                  # bestaande short.json opnieuw maken
    python maak_verhaal_short.py projecten/short_test --schrijf --test # zonder internet (nep-beelden, stilte)
Resultaat: short.mp4 en short.json (titel, beschrijving, tags) in de projectmap.
"""
import argparse
import json
import re
import shutil
import subprocess
import sys
from argparse import Namespace
from pathlib import Path

import maak_video as mv

W, H = 1080, 1920
HALF = H // 2
STIJL = ("2D animated cartoon illustration, simple cute characters with round heads and big expressive eyes, "
         "soft colorful cel shading, detailed cozy backgrounds, atmospheric lighting (rain, streetlights, "
         "warm windows), clean outlines, modern animated storytelling style")

PROMPT = """You write ONE short animated story for YouTube Shorts / TikTok (about 40 seconds when spoken).
It must be an ORIGINAL story (do not retell a known story or another creator's video).
{onderwerp}
GOAL: people stop scrolling in the first second, watch until the end, feel something, and comment.

STORY RULES
- 100-125 words in total, 16-22 scenes. Each scene is ONE short sentence (3-9 words) that is spoken.
- Third person narrator, past tense, very simple English, short punchy sentences.
- Scene 1 is the hook: a shocking or intriguing first line (e.g. "He crashed his brother's car on purpose.").
- Build up: a problem, a wrong choice or a mystery, consequences, then a TWIST near the end that changes
  how you see the whole story (often emotional: family, friendship, a sacrifice, a secret).
- Final scene: a short line that hits hard or makes people want to comment. No "follow for more".
- Mark 1 key word per scene with *asterisks* (it turns yellow).
- Family friendly: no gore, no blood, no weapons aimed at people.

IMAGES
- "beeld": one vivid image description per scene (who, where, what they do, emotion, camera: close-up / wide / from above).
- Same main characters every scene; describe them in "personages" (age, hair, clothes, colors) and use their names in "beeld".
- Change place or camera often (street, inside a house, a letter close-up, a face close-up ...).
- 2 or 3 scenes are a SPLIT SCREEN that contrasts two moments or two people (e.g. top: girl sleeping happily, bottom: old man sleeping in the cold).
  For those scenes add "beeld2" (the bottom image); "beeld" is then the top image.
- "sfeer" per scene: calm | tense | action | twist (twist = the big reveal moments).

JSON FORMAT (only JSON, exactly these keys):
{{
  "titel": "short curiosity title, max 60 chars",
  "stijl": "{stijl}",
  "personages": {{"Name": "description", "Name2": "description"}},
  "stem": "en-US-AndrewNeural",
  "tempo": "+8%",
  "scenes": [{{"tekst": "sentence with *keyword*", "beeld": "...", "sfeer": "tense"}},
             {{"tekst": "...", "beeld": "top image", "beeld2": "bottom image", "sfeer": "twist"}}],
  "youtube": {{"titel": "curiosity title max 70 chars, max 1 emoji", "beschrijving": "1-2 sentences + a question + 4 hashtags incl #shorts",
              "tags": ["10 tags"]}},
  "reactie": "one short question for the comments"
}}"""


def json_uit(tekst):
    tekst = re.sub(r"^```(json)?|```$", "", tekst.strip(), flags=re.M).strip()
    return json.loads(tekst[tekst.find("{"):tekst.rfind("}") + 1])


def controleer(story):
    for k in ["titel", "personages", "scenes", "youtube"]:
        if k not in story:
            return f"key '{k}' missing"
    sc = story["scenes"]
    if not 12 <= len(sc) <= 26:
        return f"{len(sc)} scenes, need 16-22"
    if any(not s.get("tekst") or not s.get("beeld") for s in sc):
        return "scene without tekst or beeld"
    woorden = sum(len(s["tekst"].split()) for s in sc)
    if not 80 <= woorden <= 150:
        return f"{woorden} words, need 100-125"
    return None


def schrijf(onderwerp=""):
    claude = shutil.which("claude")
    if not claude:
        sys.exit("Claude Code niet gevonden (typ 1 keer 'claude' om in te loggen).")
    regel = f"TOPIC: {onderwerp}" if onderwerp else "Pick a fresh, surprising everyday-life topic yourself."
    prompt = PROMPT.format(onderwerp=regel, stijl=STIJL)
    fout = ""
    for poging in range(3):
        extra = f"\n\nYour previous attempt was rejected: {fout}. Fix that." if fout else ""
        r = subprocess.run([claude, "-p"], input=prompt + extra, capture_output=True, text=True,
                           encoding="utf-8", timeout=900)
        try:
            story = json_uit(r.stdout)
            fout = controleer(story)
        except Exception as e:
            fout = f"no valid JSON ({e})"
        if not fout:
            story["stijl"] = story.get("stijl") or STIJL
            return story
        print(f"  verhaal poging {poging + 1} afgekeurd: {fout}")
    sys.exit("Claude gaf 3x geen bruikbaar verhaal.")


# ---------- ondertitels: 1-2 grote woorden in het midden, met 'pop' ----------

def ondertitels(stukken, pad):
    grootte = int(H * 0.068)
    regels = [
        "[Script Info]", "ScriptType: v4.00+", f"PlayResX: {W}", f"PlayResY: {H}", "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, OutlineColour, BackColour, Bold, "
        "BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV",
        f"Style: Groot,Arial Black,{grootte},{mv.WIT},&H00000000&,&H90000000&,1,1,"
        f"{int(grootte * 0.11)},3,5,60,60,0", "",
        "[Events]", "Format: Layer, Start, End, Style, Text",
    ]
    start = 0.0
    for s in stukken:
        woorden, tijden, n = s["woorden"], s["tijden"], len(s["woorden"])
        g = 0
        while g < n:
            # 2 woorden samen, behalve als een van beide lang is
            stap = 1 if len(woorden[g][0]) > 7 or (g + 1 < n and len(woorden[g + 1][0]) > 7) else 2
            groep = woorden[g:g + stap]
            b = start + tijden[g]
            e = start + (tijden[g + stap] if g + stap < n else s["duur"])
            tekst = " ".join((f"{{\\c{mv.GEEL}}}{w}{{\\c{mv.WIT}}}" if geel else w) for w, geel in groep)
            pop = "{\\fscx70\\fscy70\\t(0,90,\\fscx108\\fscy108)\\t(90,150,\\fscx100\\fscy100)}"
            regels.append(f"Dialogue: 0,{mv.ass_tijd(b)},{mv.ass_tijd(e)},Groot,{pop}{tekst}")
            g += stap
        start += s["duur"]
    pad.write_text("\n".join(regels) + "\n", encoding="utf-8")


# ---------- montage ----------

def split_clip(boven, onder, frames, i, uit, sfeer):
    """Twee beelden boven elkaar met een witte streep ertussen."""
    a, b = uit.with_name(uit.stem + "_a.mp4"), uit.with_name(uit.stem + "_b.mp4")
    mv.maak_clip(boven, frames, i, W, HALF, a, sfeer)
    mv.maak_clip(onder, frames, i + 1, W, HALF, b, sfeer)
    mv.run(["ffmpeg", "-y", "-v", "error", "-i", str(a), "-i", str(b), "-filter_complex",
            "[0:v][1:v]vstack=2,drawbox=x=0:y=ih/2-5:w=iw:h=10:color=white:t=fill,format=yuv420p",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", str(uit)])
    a.unlink()
    b.unlink()


def main():
    p = argparse.ArgumentParser()
    p.add_argument("map")
    p.add_argument("--schrijf", action="store_true", help="nieuw verhaal laten schrijven door Claude Code")
    p.add_argument("--onderwerp", default="", help="optioneel onderwerp, in het Engels")
    p.add_argument("--test", action="store_true")
    args = p.parse_args()
    if not shutil.which("ffmpeg"):
        sys.exit("ffmpeg ontbreekt. Installeer met: winget install ffmpeg")

    map_ = Path(args.map)
    map_.mkdir(parents=True, exist_ok=True)
    js = map_ / "short.json"
    if args.schrijf or not js.exists():
        print("verhaal schrijven met Claude Code")
        story = schrijf(args.onderwerp)
        js.write_text(json.dumps(story, indent=1, ensure_ascii=False), encoding="utf-8")
        for oud in ["beelden", "beelden1", "beelden2", "audio", "clips"]:
            shutil.rmtree(map_ / oud, ignore_errors=True)
    story = json.loads(js.read_text(encoding="utf-8"))
    print(f"verhaal: {story['titel']} ({len(story['scenes'])} scenes)")

    s = mv.sleutels()
    dienst = "cloudflare" if s.get("cloudflare_token") else "pollinations"
    a = Namespace(test=args.test, beelden=dienst, sleutels=s, sd_url="http://127.0.0.1:7860")

    print("1/3 beelden")
    beelden = mv.maak_beelden(story, map_, a, 768, 1344)
    split = [i for i, sc in enumerate(story["scenes"]) if sc.get("beeld2")]
    onder = {}
    if split:  # onderste helften van de gesplitste beelden, in hun eigen map
        st2 = dict(story, scenes=[dict(story["scenes"][i], beeld=story["scenes"][i]["beeld2"]) for i in split])
        b2 = mv.maak_beelden(st2, map_, a, 1152, 1024, "beelden2")
        st1 = dict(story, scenes=[story["scenes"][i] for i in split])
        b1 = mv.maak_beelden(st1, map_, a, 1152, 1024, "beelden1")  # bovenste helft ook liggend
        onder = dict(zip(split, b2))
        for i, pad in zip(split, b1):
            beelden[i] = pad

    print("2/3 stem")
    stukken = mv.maak_stem(story, map_, a)

    print("3/3 montage")
    from geluid import sfeer_van
    clips = map_ / "clips"
    clips.mkdir(exist_ok=True)
    lijst, t = [], 0.0
    for i, (beeld, stuk) in enumerate(zip(beelden, stukken)):
        frames = max(round((t + stuk["duur"]) * mv.FPS) - round(t * mv.FPS), 1)
        t += stuk["duur"]
        sfeer = sfeer_van(story["scenes"][i])
        clip = clips / f"{i + 1:04d}_{frames}_{sfeer}{'_split' if i in onder else ''}.mp4"
        if not clip.exists():
            print(f"  clip {i + 1}/{len(beelden)}")
            if i in onder:
                split_clip(beeld, onder[i], frames, i, clip, sfeer)
            else:
                mv.maak_clip(beeld, frames, i, W, H, clip, sfeer)
        lijst.append(f"file '{clip.name}'")
    (clips / "lijst.txt").write_text("\n".join(lijst) + "\n")
    mv.run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", "lijst.txt",
            "-c", "copy", "../beeld.mp4"], cwd=clips)
    (map_ / "audio" / "lijst.txt").write_text("\n".join(f"file '{x['wav'].name}'" for x in stukken) + "\n")
    mv.run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", "lijst.txt",
            "-af", "apad=pad_dur=0.8", "../stem.wav"], cwd=map_ / "audio")
    ondertitels(stukken, map_ / "ondertitels.ass")
    mv.run(["ffmpeg", "-y", "-v", "error", "-i", "beeld.mp4", "-i", "stem.wav", "-vf", "ass=ondertitels.ass",
            "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-c:a", "aac", "-b:a", "192k",
            "-shortest", "short.mp4"], cwd=map_)
    print(f"Klaar: {map_ / 'short.mp4'} ({t:.0f} s)")
    yt = story.get("youtube", {})
    print(f"Titel: {yt.get('titel', story['titel'])}")


if __name__ == "__main__":
    main()
