"""Losse korte Shorts (25-35 s): elk een eigen spannend verhaaltje dat eindigt op een cliffhanger
en "Want part 2? Comment!". Wordt gebruikt door dagelijks.py zolang LANGE_VIDEOS = False.

Deel 2 komt er:
  - als jij een link (youtu.be/...) van een Short in vervolg.txt zet (1 per regel), of
  - vanzelf als een Short van de laatste 4 dagen minstens VERVOLG_MIN_VIEWS views heeft.
Deel 2 vervangt dan de eerste Short van die dag.
"""
import datetime as dt
import json
import re
import shutil
import subprocess

import dagelijks as d

# Shorts per dag: nr -> (publicatietijd, thema)
KORT_SLOTS = {1: ("12:00", ""), 2: ("17:00", "zombies"), 3: ("20:00", "")}
MIN_WOORDEN, MAX_WOORDEN = 65, 95       # ±25-35 seconden
VERVOLG_MIN_VIEWS = 200                  # vanaf zoveel views komt er vanzelf een deel 2
VERVOLG_BESTAND = d.HIER / "vervolg.txt"


def einde(deel):
    return f"Want part {deel + 1}? Comment!"

KORT_PROMPT = """You write ONE script for a YouTube Short (25-35 seconds) for an animated survival-story channel.
Answer ONLY with one valid JSON object. Do not use tools, do not create files, no markdown, no explanation.
{thema}
Topics already used (pick something clearly different):
{gebruikt}

THE STORY
- ONE short, self-contained story with ONE storyline. First person ("I"), past tense, simple English, short punchy sentences.
- {min_w}-{max_w} words in total, 11-16 scenes, every scene ONE sentence of 4-10 words.
- Scene 1 is the HOOK: a shocking, specific first line that makes people stop scrolling, e.g.
  "I heard knocking from inside the frozen lake." / "The plane landed, but the pilot was gone."
- Then: the problem/danger appears -> tension rises fast (every scene makes it worse) -> the story stops on a
  CLIFFHANGER at the peak of danger, outcome completely unresolved (a shocking reveal or an impossible situation).
- The VERY LAST scene is exactly: "{einde}"
- Two characters at most besides the narrator. Each has one bold visual trait (colored beanie/cap/bandana).
- Mark 1 key word per scene with *asterisks* (it turns yellow). Family friendly, scary but nothing gory.

IMAGES ("beeld", English): exactly what we see: place, action, character names, facial expression, camera
(close-up / wide / low angle), lighting. Danger must LOOK dangerous. No text or letters in the image.
"sfeer" per scene: calm | tense | action | twist (twist = the shocking lines, always the cliffhanger line).

JSON FORMAT (exactly these keys):
{{
  "titel": "curiosity title, max 60 chars",
  "kop": "text shown at the top the whole time, max 4 words, e.g. DON'T OPEN THAT DOOR",
  "stijl": "{stijl}",
  "personages": {{"Name1": "stick figure with round white head and <trait>", "Name2": "..."}},
  "stem": "en-US-AndrewNeural",
  "tempo": "+8%",
  "reactie": "one short question for the comments",
  "youtube": {{"titel": "curiosity title max 70 chars, max 1 emoji, no hashtags",
              "beschrijving": "1-2 exciting sentences + a question for the comments + 4 hashtags",
              "tags": ["10-15 tags"]}},
  "scenes": [{{"tekst": "sentence with *keyword*", "beeld": "image description", "sfeer": "tense"}}]
}}"""

VERVOLG_TEKST = """THIS IS PART {deel}: continue the story below EXACTLY where it stopped (the very next second).
Same narrator, same characters (copy "personages" unchanged), same place.
Scene 1 is a 1-sentence hook that reminds viewers where we are, e.g. "The door was open, and it was already inside."
Resolve the old cliffhanger in the first half, then build to a NEW, even bigger cliffhanger.
"titel" and youtube "titel" must end with "(Part {deel})".
PREVIOUS PART:
{vorige}
"""


def controleer(story, deel=1):
    for k in ["titel", "kop", "personages", "scenes", "youtube"]:
        if k not in story:
            return f"key '{k}' missing"
    sc = story["scenes"]
    if any(not s.get("tekst") or not s.get("beeld") for s in sc):
        return "scene without tekst or beeld"
    woorden = sum(len(s["tekst"].split()) for s in sc)
    if not MIN_WOORDEN - 10 <= woorden <= MAX_WOORDEN + 10:
        return f"{woorden} words, need {MIN_WOORDEN}-{MAX_WOORDEN}"
    if f"part {deel + 1}" not in sc[-1]["tekst"].lower():
        return f'last scene must be "{einde(deel)}"'
    return None


def schrijf_kort(thema="", vorige=None):
    claude = shutil.which("claude")
    if not claude:
        raise RuntimeError("Claude Code niet gevonden (typ 1 keer 'claude' om in te loggen)")
    gebruikt = d.ONDERWERPEN.read_text(encoding="utf-8").strip() if d.ONDERWERPEN.exists() else ""
    extra = d.THEMA_TEKST.get(thema, "").replace("Title example", "Example")
    deel = 1
    if vorige:
        deel = int(vorige.get("deel", 1)) + 1
        tekst = "\n".join(s["tekst"] for s in vorige["scenes"])
        extra = VERVOLG_TEKST.format(deel=deel, vorige=json.dumps(
            {"titel": vorige["titel"], "personages": vorige["personages"], "verhaal": tekst}, ensure_ascii=False))
    prompt = KORT_PROMPT.format(thema=extra, gebruikt=gebruikt[-4000:] or "(none yet)", min_w=MIN_WOORDEN,
                                max_w=MAX_WOORDEN, einde=einde(deel), stijl=d.STIJL)
    fout = ""
    for poging in range(3):
        nog = f"\n\nYour previous attempt was rejected: {fout}. Fix that." if fout else ""
        r = subprocess.run([claude, "-p"], input=prompt + nog, capture_output=True, text=True,
                           encoding="utf-8", timeout=900)
        try:
            story = d.json_uit(r.stdout)
            fout = controleer(story, deel)
        except Exception as e:
            fout = f"no valid JSON ({e}); {r.stderr[-300:]}"
        if not fout:
            story["stijl"] = story.get("stijl") or d.STIJL
            story["deel"] = deel
            if vorige:
                story["personages"] = vorige["personages"]
                story["seed"] = vorige.get("seed", 1234)
            return story
        d.log(f"verhaal poging {poging + 1} afgekeurd: {fout}")
    raise RuntimeError("Claude gaf 3x geen bruikbaar verhaal")


# ---------- deel 2 kiezen ----------

def _alle_shorts():
    """(projectmap, staat) van alle geüploade losse Shorts."""
    uit = []
    for st in sorted(d.PROJECTEN.glob("*_k*_*/geupload.json")):
        staat = json.loads(st.read_text())
        if staat.get("short"):
            uit.append((st.parent, staat))
    return uit


def kies_vervolg():
    """Geeft de projectmap van de Short die een vervolg krijgt, of None."""
    shorts = _alle_shorts()
    al_vervolgd = {staat.get("vervolg_van") for _, staat in shorts}
    per_id = {staat["short"]: m for m, staat in shorts}

    # 1. door jou gevraagd (vervolg.txt)
    if VERVOLG_BESTAND.exists():
        regels = VERVOLG_BESTAND.read_text(encoding="utf-8").split()
        for i, regel in enumerate(regels):
            vid = re.sub(r".*(?:youtu\.be/|shorts/|v=)", "", regel.strip())[:11]
            if vid in per_id and vid not in al_vervolgd:
                VERVOLG_BESTAND.write_text("\n".join(regels[:i] + regels[i + 1:]) + "\n", encoding="utf-8")
                d.log(f"deel 2 op verzoek: https://youtu.be/{vid}")
                return per_id[vid]

    # 2. vanzelf: best scorende Short van de laatste 4 dagen
    grens = (dt.date.today() - dt.timedelta(days=4)).isoformat()
    kandidaten = [s["short"] for m, s in shorts if m.name[:10] >= grens and s["short"] not in al_vervolgd]
    if not kandidaten:
        return None
    try:
        from youtube_login import youtube_dienst
        res = youtube_dienst().videos().list(part="statistics", id=",".join(kandidaten[:50])).execute()
    except Exception as e:
        d.log(f"views ophalen mislukt: {e}")
        return None
    views = {v["id"]: int(v["statistics"].get("viewCount", 0)) for v in res.get("items", [])}
    beste = max(views, key=views.get, default=None)
    if beste and views[beste] >= VERVOLG_MIN_VIEWS:
        d.log(f"deel 2 omdat de Short {views[beste]} views heeft: https://youtu.be/{beste}")
        return per_id[beste]
    return None


def link_in_deel1(vorige_id, nieuw_id, titel):
    """Zet in de beschrijving van het vorige deel een link naar het nieuwe deel."""
    try:
        from youtube_login import heeft_extra, youtube_dienst
        if not heeft_extra():
            return
        yt = youtube_dienst()
        v = yt.videos().list(part="snippet", id=vorige_id).execute()["items"][0]
        sn = v["snippet"]
        sn["description"] = f"▶ NEXT PART: https://youtube.com/shorts/{nieuw_id}\n\n" + sn.get("description", "")
        yt.videos().update(part="snippet", body={"id": vorige_id, "snippet": {
            k: sn[k] for k in ["title", "description", "categoryId", "tags", "defaultLanguage"] if k in sn}}).execute()
    except Exception as e:
        d.log(f"link naar {titel} in vorig deel mislukt: {e}")


# ---------- 1 Short maken en uploaden ----------

def maak_kort(nr, args, vervolg_map=None):
    tijd, thema = KORT_SLOTS[nr]
    vandaag = dt.date.today().isoformat()
    bestaand = sorted(d.PROJECTEN.glob(f"{vandaag}_k{nr}_*"))
    if bestaand:
        map_ = bestaand[0]
        story = json.loads((map_ / "story.json").read_text(encoding="utf-8"))
        d.log(f"verder met {map_.name}")
    else:
        vorige = None
        if vervolg_map:
            vorige = json.loads((vervolg_map / "story.json").read_text(encoding="utf-8"))
            d.log(f"Short {nr}: deel {int(vorige.get('deel', 1)) + 1} van '{vorige['titel']}'")
        else:
            d.log(f"Short {nr}: verhaal schrijven met Claude Code" + (" (zombies)" if thema else ""))
        story = schrijf_kort(thema, vorige)
        slug = re.sub(r"[^a-z0-9]+", "-", story["titel"].lower()).strip("-")[:40]
        map_ = d.PROJECTEN / f"{vandaag}_k{nr}_{slug}"
        map_.mkdir(parents=True)
        (map_ / "story.json").write_text(json.dumps(story, indent=1, ensure_ascii=False), encoding="utf-8")
        with open(d.ONDERWERPEN, "a", encoding="utf-8") as f:
            f.write(f"- {story['titel']}\n")
        woorden = sum(len(s["tekst"].split()) for s in story["scenes"])
        d.log(f"verhaal: {story['titel']} ({len(story['scenes'])} scenes, {woorden} woorden)")

    staat_pad = map_ / "geupload.json"
    staat = json.loads(staat_pad.read_text()) if staat_pad.exists() else {}
    if vervolg_map and "vervolg_van" not in staat:
        staat["vervolg_van"] = json.loads((vervolg_map / "geupload.json").read_text())["short"]
    if staat.get("klaar"):
        d.log(f"Short {nr} van vandaag al geupload")
        return

    naam = re.sub(r"[^\w-]+", "_", story.get("titel", "video")).strip("_") or "video"
    video = map_ / f"{naam}_staand.mp4"
    if not video.exists():
        d.log("Short maken")
        d.run_stap(["maak_video.py", str(map_), "--staand", *(["--test"] if args.test else [])])
    if args.geen_upload:
        staat_pad.write_text(json.dumps(staat, indent=1))
        d.log(f"klaar zonder upload: {video}")
        return

    yt = story["youtube"]
    beschrijving = yt.get("beschrijving", "")
    if staat.get("vervolg_van"):
        beschrijving = f"◀ PREVIOUS PART: https://youtube.com/shorts/{staat['vervolg_van']}\n\n{beschrijving}"
    meta = {"titel": f"{yt.get('titel', story['titel'])[:90]} #shorts",
            "beschrijving": f"{beschrijving}\n\n#shorts #survival #story #animation",
            "tags": yt.get("tags", [])}
    publish_at, lokaal = d.publicatietijd(tijd)
    d.log(f"Short {nr} uploaden, publiek om {lokaal:%H:%M}")
    staat["short"] = d.upload(video, meta, publish_at)
    staat["publiek"] = publish_at
    staat_pad.write_text(json.dumps(staat, indent=1))
    if staat.get("vervolg_van"):
        link_in_deel1(staat["vervolg_van"], staat["short"], story["titel"])
    staat["klaar"] = True
    staat_pad.write_text(json.dumps(staat, indent=1))
    d.opruimen(map_)
    d.log(f"Short {nr} klaar: https://youtube.com/shorts/{staat['short']} (publiek om {tijd})")


def alle_korte(args):
    fouten = []
    vervolg = None
    if not args.geen_upload and not sorted(
            d.PROJECTEN.glob(f"{dt.date.today().isoformat()}_k1_*")):
        vervolg = kies_vervolg()
    for nr in ([args.slot] if args.slot else sorted(KORT_SLOTS)):
        try:
            maak_kort(nr, args, vervolg if nr == 1 else None)
        except Exception as e:
            d.log(f"FOUT (Short {nr}): {e}")
            import traceback
            with open(d.LOG, "a", encoding="utf-8") as f:
                traceback.print_exc(file=f)
            fouten.append(nr)
    return fouten
