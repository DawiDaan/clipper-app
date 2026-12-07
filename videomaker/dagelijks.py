"""Dagelijkse run: nieuw verhaal (Claude Code) -> video -> thumbnail -> YouTube (ingepland).

Gebruik:
    python dagelijks.py                  # volledige run
    python dagelijks.py --geen-upload    # alles behalve uploaden
    python dagelijks.py --publiceer 16:30
De geplande taak (installeer_taak.ps1) draait dit elke dag om 10:05.
"""
import argparse
import datetime as dt
import json
import re
import shutil
import subprocess
import sys
import traceback
from pathlib import Path

HIER = Path(__file__).resolve().parent
PROJECTEN = HIER / "projecten"
ONDERWERPEN = HIER / "onderwerpen.txt"
LOG = HIER / "logboek.txt"
MIN_WOORDEN, MAX_WOORDEN = 1250, 1450  # ±7 minuten bij deze stem

STIJL = ("2D cartoon illustration, stick figure characters with big round white heads and thin black "
         "line bodies, expressive faces, highly detailed painted backgrounds, cinematic lighting, "
         "dramatic shadows, rich atmospheric colors, depth and scale, clean black outlines, webcomic style")

VERHAAL_PROMPT = """You write scripts for a YouTube channel with animated survival stories (like "100 Days Surviving on a Frozen Island").
Answer ONLY with one valid JSON object. Do not use tools, do not create files, no markdown, no explanation.

Topics already used (pick something clearly different, new setting and new danger):
{gebruikt}

THE STORY
- Pick a fresh, gripping topic in this genre, e.g. "100 Days ..." survival/adventure in an extreme place or situation.
- Told in second person ("you") with two friends. The three characters each have one bold visual trait (colored beanie/cap/bandana). "You" is also a named character for the images.
- Length: {min_w}-{max_w} words in total (about 7 minutes). Every scene is ONE sentence of 6-14 words. That means about 140-160 scenes.
- Real tension: a strong hook in the first 3 sentences, then escalating danger. Every minute something unexpected happens (a twist, a betrayal, a failure, an injury, a hard choice). Mistakes have consequences. Danger must feel truly dangerous.
- Show progress too (building, upgrading, smart solutions), so viewers feel the "day by day" growth. Mention day numbers regularly.
- End with an exciting climax and a real CLIFFHANGER that sets up a part 2.
- The VERY LAST scene must ask the viewer if they want to know what happens next, e.g. "Do you want to know what happens next? Let me know in the comments!"
- Simple English words, short punchy sentences. Mark 1-3 key words per scene with *asterisks* (they turn yellow in the subtitles).

THE IMAGES ("beeld", English)
- Describe exactly what we see: place, action, character names, facial expressions, camera angle (wide shot, close-up, low angle...), lighting and mood.
- Dangerous moments must LOOK dangerous: dark, red/orange glow, huge threatening creature or disaster close to the camera, terrified faces, dramatic sky.
- Calm moments: warm light, cozy, satisfying details. No text or letters in images. Nothing gory.

JSON FORMAT (exactly these keys):
{{
  "titel": "100 Days ... (max 60 chars)",
  "stijl": "{stijl}",
  "personages": {{"Name1": "stick figure with round white head and <trait>", "Name2": "...", "Name3": "..."}},
  "stem": "en-US-AndrewNeural",
  "tempo": "+5%",
  "thumbnail": {{"beeld": "the most dramatic dangerous moment, close and big, low angle", "regel1": "100 DAYS", "regel2": "2-3 WORDS"}},
  "youtube": {{
    "titel": "catchy YouTube title with 1-2 emojis (max 90 chars)",
    "beschrijving": "3 short exciting paragraphs + a question for the comments + 'Subscribe for part 2!' + 5 hashtags",
    "tags": ["15 relevant tags"]
  }},
  "scenes": [{{"tekst": "sentence with *keyword*", "beeld": "image description"}}]
}}"""


def log(tekst):
    regel = f"[{dt.datetime.now():%Y-%m-%d %H:%M}] {tekst}"
    print(regel, flush=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(regel + "\n")


def run_stap(args):
    r = subprocess.run([sys.executable, *args], cwd=HIER)
    if r.returncode != 0:
        raise RuntimeError(f"stap mislukt: {' '.join(args)}")


# ---------- verhaal ----------

def json_uit(tekst):
    tekst = re.sub(r"^```(json)?|```$", "", tekst.strip(), flags=re.M).strip()
    begin, eind = tekst.find("{"), tekst.rfind("}")
    return json.loads(tekst[begin:eind + 1])


def controleer(story):
    for k in ["titel", "personages", "scenes", "youtube", "thumbnail"]:
        if k not in story:
            return f"sleutel '{k}' ontbreekt"
    for s in story["scenes"]:
        if not s.get("tekst") or not s.get("beeld"):
            return "scène zonder tekst of beeld"
    woorden = sum(len(s["tekst"].split()) for s in story["scenes"])
    if woorden < MIN_WOORDEN:
        return f"te kort ({woorden} woorden)"
    return None


def schrijf_verhaal():
    claude = shutil.which("claude")
    if not claude:
        raise RuntimeError("Claude Code niet gevonden. Installeer: npm install -g @anthropic-ai/claude-code, "
                           "en log één keer in met: claude")
    gebruikt = ONDERWERPEN.read_text(encoding="utf-8").strip() if ONDERWERPEN.exists() else ""
    prompt = VERHAAL_PROMPT.format(gebruikt=gebruikt or "(none yet)", min_w=MIN_WOORDEN,
                                   max_w=MAX_WOORDEN, stijl=STIJL)
    fout = ""
    for poging in range(3):
        extra = f"\n\nYour previous attempt was rejected: {fout}. Fix that." if fout else ""
        r = subprocess.run([claude, "-p"], input=prompt + extra, capture_output=True, text=True,
                           encoding="utf-8", timeout=1200)
        try:
            story = json_uit(r.stdout)
            fout = controleer(story)
        except Exception as e:
            fout = f"no valid JSON ({e}); {r.stderr[-300:]}"
        if not fout:
            story["stijl"] = story.get("stijl") or STIJL
            return story
        log(f"verhaal poging {poging + 1} afgekeurd: {fout}")
    raise RuntimeError("Claude gaf 3x geen bruikbaar verhaal")


# ---------- youtube ----------

def publicatietijd(hhmm):
    uur, minuut = map(int, hhmm.split(":"))
    lokaal = dt.datetime.now().astimezone()
    doel = lokaal.replace(hour=uur, minute=minuut, second=0, microsecond=0)
    doel = max(doel, lokaal + dt.timedelta(minutes=20))  # te laat? dan zo snel mogelijk
    return doel.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), doel


def upload(video, thumb, meta, publish_at):
    from youtube_login import youtube_dienst
    from googleapiclient.http import MediaFileUpload
    yt = youtube_dienst()
    body = {
        "snippet": {"title": meta["titel"][:100], "description": meta["beschrijving"][:4900],
                    "tags": meta.get("tags", [])[:30], "categoryId": "1",
                    "defaultLanguage": "en", "defaultAudioLanguage": "en"},
        "status": {"privacyStatus": "private", "publishAt": publish_at,
                   "selfDeclaredMadeForKids": False},
    }
    req = yt.videos().insert(part="snippet,status", body=body,
                             media_body=MediaFileUpload(str(video), chunksize=8 * 1024 * 1024, resumable=True))
    antwoord = None
    while antwoord is None:
        status, antwoord = req.next_chunk()
        if status:
            print(f"  upload {int(status.progress() * 100)}%", flush=True)
    vid = antwoord["id"]
    if thumb and thumb.exists():
        try:
            yt.thumbnails().set(videoId=vid, media_body=MediaFileUpload(str(thumb))).execute()
        except Exception as e:
            log(f"thumbnail niet gezet (kanaal geverifieerd?): {e}")
    return vid


def opruimen(map_):
    """Tussenbestanden weg; video, thumbnail en story.json blijven."""
    for naam in ["beelden", "audio", "clips"]:
        shutil.rmtree(map_ / naam, ignore_errors=True)
    for naam in ["beeld.mp4", "stem.wav", "ondertitels.ass"]:
        (map_ / naam).unlink(missing_ok=True)
    log("tussenbestanden opgeruimd")


# ---------- hoofdprogramma ----------

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--geen-upload", action="store_true")
    p.add_argument("--publiceer", default="16:30", help="tijd van publicatie (vandaag)")
    p.add_argument("--test", action="store_true", help="nep-beelden en stilte (geen Cloudflare)")
    args = p.parse_args()

    vandaag = dt.date.today().isoformat()
    bestaand = sorted(PROJECTEN.glob(f"{vandaag}_*"))
    if bestaand:  # eerdere run van vandaag afmaken
        map_ = bestaand[0]
        story = json.loads((map_ / "story.json").read_text(encoding="utf-8"))
        log(f"verder met {map_.name}")
    else:
        log("verhaal schrijven met Claude Code")
        story = schrijf_verhaal()
        slug = re.sub(r"[^a-z0-9]+", "-", story["titel"].lower()).strip("-")[:40]
        map_ = PROJECTEN / f"{vandaag}_{slug}"
        map_.mkdir(parents=True)
        (map_ / "story.json").write_text(json.dumps(story, indent=1, ensure_ascii=False), encoding="utf-8")
        with open(ONDERWERPEN, "a", encoding="utf-8") as f:
            f.write(f"- {story['titel']}\n")
        woorden = sum(len(s["tekst"].split()) for s in story["scenes"])
        log(f"verhaal: {story['titel']} ({len(story['scenes'])} scènes, {woorden} woorden)")

    if (map_ / "geupload.txt").exists():
        log("vandaag al geüpload, klaar")
        return

    log("video maken")
    t = ["--test"] if args.test else []
    run_stap(["maak_video.py", str(map_), *t])
    log("thumbnail maken")
    run_stap(["maak_thumbnail.py", str(map_), "--aantal", "1", *t])

    naam = re.sub(r"[^\w-]+", "_", story.get("titel", "video")).strip("_") or "video"
    video, thumb = map_ / f"{naam}.mp4", map_ / "thumbnail_1.jpg"
    if args.geen_upload:
        log(f"klaar zonder upload: {video}")
        return

    publish_at, lokaal = publicatietijd(args.publiceer)
    log(f"uploaden, publicatie om {lokaal:%H:%M}")
    vid = upload(video, thumb, story["youtube"], publish_at)
    (map_ / "geupload.txt").write_text(f"https://youtu.be/{vid}\n{publish_at}\n")
    opruimen(map_)
    log(f"klaar: https://youtu.be/{vid} (publiek om {lokaal:%H:%M})")


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        log(f"FOUT: {e}")
        with open(LOG, "a", encoding="utf-8") as f:
            traceback.print_exc(file=f)
        sys.exit(1)
