"""Dagelijkse run: verhaal (Claude Code) -> video -> YouTube (ingepland).

NU (LANGE_VIDEOS = False): alleen losse korte Shorts, zie korte_shorts.py (3 per dag: 12:00, 17:00 zombie, 20:00).
Lange video's terug? Zet LANGE_VIDEOS = True.

Gebruik:
    python dagelijks.py                  # volledige run
    python dagelijks.py --geen-upload    # alles behalve uploaden
    python dagelijks.py --slot 2         # alleen de 2e video van vandaag
    python dagelijks.py --reacties       # reactie plaatsen onder video's die net publiek zijn
Per dag 2 video's (SLOTS): 1 = 20:00 normaal onderwerp, 2 = 18:00 zombieverhaal; elk 1 Short (21:00 en 19:00).
De geplande taken (installeer_taak.ps1): 10:05 de run, 18:20 en 20:20 de reacties.
"""
import argparse
import datetime as dt
import json
import re
import shutil
import subprocess
import time
import sys
import traceback
from pathlib import Path

HIER = Path(__file__).resolve().parent
PROJECTEN = HIER / "projecten"
ONDERWERPEN = HIER / "onderwerpen.txt"
LOG = HIER / "logboek.txt"
LANGE_VIDEOS = False  # False = alleen losse korte Shorts (korte_shorts.py) tot er meer abonnees zijn
MIN_WOORDEN, MAX_WOORDEN = 1650, 1850  # ±8-9 minuten bij deze stem
# per dag 2 video's: (publicatietijd, met Shorts?)
SLOTS = {1: ("20:00", True), 2: ("18:00", True)}
# video 2 is elke dag een zombieverhaal, video 1 een normaal onderwerp
ZOMBIE_ELKE = 1
THEMA_TEKST = {
    "zombies": ("THEME FOR THIS STORY: ZOMBIE APOCALYPSE. Every zombie story must feel new: a different place "
                "(e.g. cruise ship, hospital, school, mall, prison, plane, snowy town, island, skyscraper), "
                "a different twist on the zombies (fast, smart, hiding, mutating, only active at night, ...) "
                "and a different main goal. Zombies must be scary but cartoon-style, nothing gory. "
                "Title example: \"What If a Zombie Outbreak Started on Your Cruise Ship?\""),
}
SHORT_TIJD = {1: (0, "21:00"), 2: (0, "19:00")}  # per video 1 Short: (dagen later, tijd)
PLAYLIST = "100 Days Survival Stories"

STIJL = ("2D cartoon illustration, stick figure characters with big round white heads and thin black "
         "line bodies, expressive faces, highly detailed painted backgrounds, cinematic lighting, "
         "dramatic shadows, rich atmospheric colors, depth and scale, clean black outlines, webcomic style")

VERHAAL_PROMPT = """You write scripts for a YouTube channel with animated survival stories (like "100 Days Surviving on a Frozen Island").
Answer ONLY with one valid JSON object. Do not use tools, do not create files, no markdown, no explanation.

Topics already used (pick something clearly different, new setting and new danger):
{gebruikt}

THE STORY
- Pick a fresh, gripping topic: a survival/adventure in an extreme place or situation (often "for 100 days", but other time spans or situations are fine).
- OPENING (exactly this structure): scene 1 asks the viewer a question that starts with "What would you do if ..." (the extreme situation, e.g. "What would you do if you were stranded on an erupting volcano island for 100 days?"). Scene 2-3: the narrator answers that he lived through it, e.g. "I lived through it." / "This is my story." Then the story continues seamlessly.
- After the opening, tell the story in FIRST PERSON ("I", "we") as a true-sounding experience, with two friends. The three characters each have one bold visual trait (colored beanie/cap/bandana). The narrator ("I") also has a name, used only in the image descriptions.
- Length: {min_w}-{max_w} words in total (about 8-9 minutes). Every scene is ONE sentence of 6-14 words. That means about 170-200 scenes.
- Real tension: the opening question is the hook, then escalating danger. Every minute something unexpected happens (a twist, a betrayal, a failure, an injury, a hard choice). Mistakes have consequences. Danger must feel truly dangerous.
- Show progress too (building, upgrading, smart solutions), so viewers feel the "day by day" growth. Mention day numbers regularly.
- End with an exciting climax and a BRUTAL CLIFFHANGER that sets up a part 2 (see below).

CLIFFHANGERS (most important part, they decide if people watch part 2 and the full video)
- Stop at the PEAK of danger, mid-action, with the outcome completely unresolved. Never after the danger is over.
- The last story sentence must be a shocking reveal or an impossible situation, e.g.: a trusted friend is the traitor; the rescuers are the real threat; the thing they ran from is already inside; someone they thought was dead is standing behind them; the map shows they were never on the island they thought.
- Plant small hints earlier in the story so the final twist feels earned.
- Bad (never do this): "And then everything changed." / "But our journey was not over yet." / a calm ending. Good: "I turned around, and Jace was holding the knife."
- Also use mini-cliffhangers every 1-2 minutes inside the story (a sound in the dark, a missing friend, a broken tool) that pay off shortly after.
- The VERY LAST scene must ask the viewer if they want to know what happens next, e.g. "Do you want to know what happens next? Let me know in the comments!"
- Simple English words, short punchy sentences. Mark 1-3 key words per scene with *asterisks* (they turn yellow in the subtitles).

THE IMAGES ("beeld", English)
- Describe exactly what we see: place, action, character names, facial expressions, camera angle (wide shot, close-up, low angle...), lighting and mood.
- Dangerous moments must LOOK dangerous: dark, red/orange glow, huge threatening creature or disaster close to the camera, terrified faces, dramatic sky.
- Calm moments: warm light, cozy, satisfying details. No text or letters in images. Nothing gory.

THE MOOD ("sfeer" per scene, drives music, sound effects and camera movement)
- "calm": building, eating, resting, small wins. "tense": suspense, danger approaching, sounds in the dark.
- "action": running, fighting, disasters happening right now. "twist": the exact sentence of a shocking reveal or sudden event (use sparingly, max ~10 per story; the final cliffhanger line is always "twist").

THE THUMBNAIL AND TITLE (this decides if people click)
- Thumbnail image: extreme close-up of the main character's TERRIFIED face in the foreground, with ONE huge, clear danger right behind (giant creature, wall of lava, tsunami...). Strong colors, low angle. Text: regel1 "WHAT IF...", regel2 max 3 words.
- YouTube title: MUST start with "What If", e.g. "What If You Were Stranded on a Volcano Island for 100 Days?". Max 70 characters, max 1 emoji.
- "titel" (internal) also starts with "What If".

THE SHORTS (2 vertical clips cut from the story, 8-12 consecutive scenes each (max ~40 seconds), start/eind are 0-based scene indexes)
Goal: a stranger scrolling past must stop in the first second, watch to the end, and NEED to see the full video.
- Pick the 2 MOST EXCITING moments of the story (NOT the opening, NOT the final cliffhanger): e.g. an attack, a chase, a disaster, a betrayal.
- Each short starts 1-2 scenes before the danger becomes clear (so it makes sense on its own) and ENDS EXACTLY on the scariest/most shocking line (a scene with sfeer "twist" or "action"), before the outcome is revealed.
- The two shorts must not overlap and should be far apart in the story. Put the MOST exciting one first (only the first may be used).
- "hook": the FIRST spoken line (max 12 words, first person, present tense) that makes people stop scrolling. Shocking, specific, and it must NOT reveal the outcome. Good: "This is the moment I realized the zombies could climb." / "I had ten seconds before the ice cracked under me." / "My best friend just locked me outside with them." Bad (vague): "This was scary."
- "kop": text shown at the top the whole time, max 4 words, CAPS feeling, e.g. "DAY 41: THEY GOT IN" / "DON'T OPEN THAT DOOR".
- A curiosity title (max 70 chars, no hashtags) and a spoken "slotzin": one short line that makes the cliffhanger worse + "Full story on my channel!", e.g. "And that was not even the worst part. Full story on my channel!"

THE COMMENT
- "reactie": one short question for the viewers that invites answers, e.g. "What day would YOU have died? 💀"

JSON FORMAT (exactly these keys):
{{
  "titel": "What If ... (max 60 chars)",
  "stijl": "{stijl}",
  "personages": {{"Name1": "stick figure with round white head and <trait>", "Name2": "...", "Name3": "..."}},
  "stem": "en-US-AndrewNeural",
  "tempo": "+5%",
  "thumbnail": {{"beeld": "extreme close-up terrified face + one huge danger behind", "regel1": "WHAT IF...", "regel2": "MAX 3 WORDS"}},
  "shorts": [{{"start": 0, "eind": 10, "titel": "...", "hook": "...", "kop": "MAX 4 WORDS", "slotzin": "... Full story on my channel!"}}, {{"start": 0, "eind": 0, "titel": "...", "hook": "...", "kop": "...", "slotzin": "... Full story on my channel!"}}],
  "reactie": "question for the comments",
  "youtube": {{
    "titel": "What If ... ? (max 70 chars)",
    "beschrijving": "3 short exciting paragraphs + a question for the comments + 'Subscribe for part 2!' + 5 hashtags",
    "tags": ["15 relevant tags"]
  }},
  "scenes": [{{"tekst": "sentence with *keyword*", "beeld": "image description", "sfeer": "calm|tense|action|twist"}}]
}}"""


def log(tekst):
    regel = f"[{dt.datetime.now():%Y-%m-%d %H:%M}] {tekst}"
    print(regel, flush=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(regel + "\n")


def run_stap(args, pogingen=3):
    """Netwerkfouten (stem, beelden) zijn vaak tijdelijk: wacht en ga verder waar hij was."""
    for poging in range(pogingen):
        r = subprocess.run([sys.executable, *args], cwd=HIER)
        if r.returncode == 0:
            return
        if poging < pogingen - 1:
            log(f"stap mislukt, over 10 min opnieuw (poging {poging + 2}/{pogingen})")
            time.sleep(600)
    raise RuntimeError(f"stap mislukt: {' '.join(args)}")


# ---------- verhaal ----------

def json_uit(tekst):
    tekst = re.sub(r"^```(json)?|```$", "", tekst.strip(), flags=re.M).strip()
    begin, eind = tekst.find("{"), tekst.rfind("}")
    return json.loads(tekst[begin:eind + 1])


def controleer(story):
    for k in ["titel", "personages", "scenes", "youtube", "thumbnail", "shorts", "reactie"]:
        if k not in story:
            return f"sleutel '{k}' ontbreekt"
    for s in story["scenes"]:
        if not s.get("tekst") or not s.get("beeld"):
            return "scène zonder tekst of beeld"
    if not story["youtube"].get("titel", "").lower().startswith("what if"):
        return "YouTube title must start with 'What If'"
    if not story["scenes"][0]["tekst"].replace("*", "").lower().startswith("what would you do if"):
        return "scene 1 must start with 'What would you do if'"
    woorden = sum(len(s["tekst"].split()) for s in story["scenes"])
    if woorden < MIN_WOORDEN:
        return f"te kort ({woorden} woorden)"
    return None


def schrijf_verhaal(thema=""):
    claude = shutil.which("claude")
    if not claude:
        raise RuntimeError("Claude Code niet gevonden. Installeer: npm install -g @anthropic-ai/claude-code, "
                           "en log één keer in met: claude")
    gebruikt = ONDERWERPEN.read_text(encoding="utf-8").strip() if ONDERWERPEN.exists() else ""
    extra_thema = THEMA_TEKST.get(thema, "")
    prompt = (extra_thema + "\n\n" if extra_thema else "") + VERHAAL_PROMPT.format(gebruikt=gebruikt or "(none yet)", min_w=MIN_WOORDEN,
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

def publicatietijd(hhmm, dagen=0):
    uur, minuut = map(int, hhmm.split(":"))
    lokaal = dt.datetime.now().astimezone()
    doel = (lokaal + dt.timedelta(days=dagen)).replace(hour=uur, minute=minuut, second=0, microsecond=0)
    doel = max(doel, lokaal + dt.timedelta(minutes=20))  # te laat? dan zo snel mogelijk
    return doel.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), doel


def upload(video, meta, publish_at, thumb=None):
    from googleapiclient.http import MediaFileUpload
    from youtube_login import youtube_dienst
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


def in_playlist(vid):
    from youtube_login import heeft_extra, youtube_dienst
    if not heeft_extra():
        log("playlist overgeslagen: draai 1 keer 'python youtube_login.py' en vink alles aan")
        return
    yt = youtube_dienst()
    bestand = HIER / "playlist.txt"
    pid = bestand.read_text().strip() if bestand.exists() else ""
    if not pid:
        pid = yt.playlists().insert(part="snippet,status", body={
            "snippet": {"title": PLAYLIST, "description": "Every survival story, day by day."},
            "status": {"privacyStatus": "public"}}).execute()["id"]
        bestand.write_text(pid)
    yt.playlistItems().insert(part="snippet", body={
        "snippet": {"playlistId": pid, "resourceId": {"kind": "youtube#video", "videoId": vid}}}).execute()


def plaats_reacties():
    """Reactie onder lange video's die publiek zijn en nog geen reactie hebben."""
    from youtube_login import heeft_extra, youtube_dienst
    if not heeft_extra():
        log("reacties overgeslagen: draai 1 keer 'python youtube_login.py' en vink alles aan")
        return
    yt = youtube_dienst()
    nu = dt.datetime.now(dt.timezone.utc)
    for st in sorted(PROJECTEN.glob("*/geupload.json")):
        staat = json.loads(st.read_text())
        vid = staat.get("lang") or staat.get("short")
        publiek = staat.get("lang_publiek") or staat.get("publiek")
        if staat.get("reactie") or not vid or not publiek:
            continue
        if dt.datetime.fromisoformat(publiek.replace("Z", "+00:00")) > nu:
            continue
        story = json.loads((st.parent / "story.json").read_text(encoding="utf-8"))
        tekst = story.get("reactie") or "What day would YOU have died? 💀"
        yt.commentThreads().insert(part="snippet", body={"snippet": {
            "videoId": vid, "topLevelComment": {"snippet": {"textOriginal": tekst}}}}).execute()
        staat["reactie"] = tekst
        st.write_text(json.dumps(staat, indent=1))
        log(f"reactie geplaatst onder https://youtu.be/{vid}")


def opruimen(map_):
    """Tussenbestanden weg; video, thumbnail en story.json blijven."""
    for naam in ["beelden", "audio", "clips", "short1", "short2"]:
        shutil.rmtree(map_ / naam, ignore_errors=True)
    for naam in ["beeld.mp4", "stem.wav", "mix.wav", "ondertitels.ass"]:
        (map_ / naam).unlink(missing_ok=True)
    log("tussenbestanden opgeruimd")


# ---------- hoofdprogramma ----------

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--geen-upload", action="store_true")
    p.add_argument("--reacties", action="store_true", help="alleen reacties plaatsen")
    p.add_argument("--slot", type=int, choices=[1, 2, 3], help="alleen deze video/Short van vandaag")
    p.add_argument("--test", action="store_true", help="nep-beelden en stilte (geen Cloudflare)")
    args = p.parse_args()

    if args.reacties:
        plaats_reacties()
        return

    slot_pad = HIER / "bezig.lock"  # nooit 2 runs tegelijk (taak + handmatig)
    if slot_pad.exists() and time.time() - slot_pad.stat().st_mtime < 6 * 3600:
        log("er draait al een run (bezig.lock), deze stopt")
        return
    slot_pad.write_text(str(dt.datetime.now()))
    try:
        fouten = video_s_maken(args)
    finally:
        slot_pad.unlink(missing_ok=True)
    if fouten:
        sys.exit(1)


def video_s_maken(args):
    if not LANGE_VIDEOS:
        import korte_shorts
        return korte_shorts.alle_korte(args)
    fouten = []
    for slot in ([args.slot] if args.slot else sorted(SLOTS)):
        try:
            maak_slot(slot, args)
        except Exception as e:  # andere video toch proberen
            log(f"FOUT (video {slot}): {e}")
            with open(LOG, "a", encoding="utf-8") as f:
                traceback.print_exc(file=f)
            fouten.append(slot)
    return fouten


def maak_slot(slot, args):
    publiceer, met_shorts = SLOTS[slot]
    vandaag = dt.date.today().isoformat()
    bestaand = sorted(PROJECTEN.glob(f"{vandaag}_s{slot}_*"))
    if bestaand:  # eerdere run van vandaag afmaken
        map_ = bestaand[0]
        story = json.loads((map_ / "story.json").read_text(encoding="utf-8"))
        log(f"verder met {map_.name}")
    else:
        log(f"video {slot}: verhaal schrijven met Claude Code")
        zombie = slot == 2 and dt.date.today().toordinal() % ZOMBIE_ELKE == 0
        story = schrijf_verhaal("zombies" if zombie else "")
        slug = re.sub(r"[^a-z0-9]+", "-", story["titel"].lower()).strip("-")[:40]
        map_ = PROJECTEN / f"{vandaag}_s{slot}_{slug}"
        map_.mkdir(parents=True)
        (map_ / "story.json").write_text(json.dumps(story, indent=1, ensure_ascii=False), encoding="utf-8")
        with open(ONDERWERPEN, "a", encoding="utf-8") as f:
            f.write(f"- {story['titel']}\n")
        woorden = sum(len(s["tekst"].split()) for s in story["scenes"])
        log(f"verhaal: {story['titel']} ({len(story['scenes'])} scenes, {woorden} woorden)")

    staat_pad = map_ / "geupload.json"
    staat = json.loads(staat_pad.read_text()) if staat_pad.exists() else {}
    if staat.get("klaar"):
        log(f"video {slot} van vandaag al geupload")
        return

    naam = re.sub(r"[^\w-]+", "_", story.get("titel", "video")).strip("_") or "video"
    video, thumb = map_ / f"{naam}.mp4", map_ / "thumbnail_1.jpg"
    t = ["--test"] if args.test else []
    if not video.exists():
        log("video maken")
        run_stap(["maak_video.py", str(map_), *t])
    if not thumb.exists():
        log("thumbnails maken (3 stuks: 2 en 3 kun je gebruiken voor Test & compare)")
        run_stap(["maak_thumbnail.py", str(map_), "--aantal", "3", *t])
    if met_shorts and not (map_ / "short1.mp4").exists():
        log("Shorts maken")
        run_stap(["maak_shorts.py", str(map_), "--aantal", "1", *t])

    if args.geen_upload:
        log(f"klaar zonder upload: {map_}")
        return

    def bewaar():
        staat_pad.write_text(json.dumps(staat, indent=1))

    if "lang" not in staat:
        publish_at, lokaal = publicatietijd(publiceer)
        log(f"lange video uploaden, publiek om {lokaal:%H:%M}")
        staat["lang"] = upload(video, story["youtube"], publish_at, thumb)
        staat["lang_publiek"] = publish_at
        bewaar()
        try:
            in_playlist(staat["lang"])
        except Exception as e:
            log(f"playlist mislukt: {e}")

    link = f"https://youtu.be/{staat['lang']}"
    for nr, (dagen, tijd) in enumerate([SHORT_TIJD[slot]] if met_shorts else [], 1):
        sleutel, pad = f"short{nr}", map_ / f"short{nr}.mp4"
        if sleutel in staat or not pad.exists():
            continue
        shorts = story.get("shorts") or []
        info = shorts[nr - 1] if len(shorts) >= nr else {}
        titel = (info.get("titel") or story["youtube"]["titel"])[:90]
        meta = {"titel": f"{titel} #shorts",
                "beschrijving": f"{titel}\n\nWatch the full story 👉 {link}\n\n#shorts #survival #100days #story #animation",
                "tags": story["youtube"].get("tags", [])}
        publish_at, lokaal = publicatietijd(tijd, dagen)
        log(f"Short {nr} uploaden, publiek {lokaal:%d-%m %H:%M}")
        staat[sleutel] = upload(pad, meta, publish_at)
        bewaar()

    staat["klaar"] = True
    bewaar()
    opruimen(map_)
    log(f"video {slot} klaar: {link} (publiek om {publiceer})" + (" + 1 Short" if met_shorts else ""))


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        log(f"FOUT: {e}")
        with open(LOG, "a", encoding="utf-8") as f:
            traceback.print_exc(file=f)
        sys.exit(1)
