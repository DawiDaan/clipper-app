"""Maakt 3 thumbnails voor een project: dramatisch AI-beeld + grote tekst.

Gebruik:
    python maak_thumbnail.py projecten/ijseiland
    python maak_thumbnail.py projecten/ijseiland --staand   # 1080x1920 (TikTok-cover)
    python maak_thumbnail.py projecten/ijseiland --test     # zonder internet

In story.json kun je optioneel toevoegen:
    "thumbnail": {"beeld": "...", "regel1": "100 DAYS", "regel2": "FROZEN ISLAND"}
"""
import argparse
import json
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

import maak_video as mv

FONTS = ["C:/Windows/Fonts/ariblk.ttf", "C:/Windows/Fonts/impact.ttf",
         "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"]


def font(grootte):
    for f in FONTS:
        if Path(f).exists():
            return ImageFont.truetype(f, grootte)
    return ImageFont.load_default()


def passend(draw, tekst, max_breedte, start):
    g = start
    while g > 20:
        f = font(g)
        if draw.textbbox((0, 0), tekst, font=f, stroke_width=g // 10)[2] <= max_breedte:
            return f
        g -= 4
    return font(g)


def opmaak(achtergrond, regel1, regel2, w, h, uit):
    img = Image.open(achtergrond).convert("RGB")
    schaal = max(w / img.width, h / img.height)
    img = img.resize((round(img.width * schaal), round(img.height * schaal)), Image.LANCZOS)
    x, y = (img.width - w) // 2, (img.height - h) // 2
    img = img.crop((x, y, x + w, y + h))

    # meer contrast en kleur, donkere rand bovenaan voor leesbare tekst
    from PIL import ImageEnhance
    img = ImageEnhance.Contrast(img).enhance(1.15)
    img = ImageEnhance.Color(img).enhance(1.2)
    schaduw = Image.new("L", (w, h), 0)
    sd = ImageDraw.Draw(schaduw)
    for i in range(h // 2):
        sd.line([(0, i), (w, i)], fill=int(170 * (1 - i / (h / 2))))
    img = Image.composite(Image.new("RGB", (w, h), (0, 0, 0)), img, schaduw)

    d = ImageDraw.Draw(img)
    marge = int(w * 0.05)
    f1 = passend(d, regel1, w - 2 * marge, int(h * (0.16 if w > h else 0.10)))
    f2 = passend(d, regel2, w - 2 * marge, int(h * (0.11 if w > h else 0.07)))
    y1 = int(h * 0.04)
    for tekst, f, kleur, y in [(regel1, f1, (255, 255, 255), y1),
                               (regel2, f2, (255, 215, 0), y1 + int(f1.size * 1.05))]:
        rand = max(4, f.size // 10)
        bw = d.textbbox((0, 0), tekst, font=f, stroke_width=rand)[2]
        tx = (w - bw) // 2
        # zachte gloed achter de tekst
        gloed = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        ImageDraw.Draw(gloed).text((tx, y), tekst, font=f, fill=(0, 0, 0, 255),
                                   stroke_width=rand * 3, stroke_fill=(0, 0, 0, 255))
        img.paste(gloed.filter(ImageFilter.GaussianBlur(rand * 2)), (0, 0), gloed.filter(ImageFilter.GaussianBlur(rand * 2)))
        d = ImageDraw.Draw(img)
        d.text((tx, y), tekst, font=f, fill=kleur, stroke_width=rand, stroke_fill=(0, 0, 0))
    img.save(uit, quality=95)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("map")
    p.add_argument("--staand", action="store_true")
    p.add_argument("--test", action="store_true")
    p.add_argument("--aantal", type=int, default=3)
    args = p.parse_args()

    map_ = Path(args.map)
    story = json.loads((map_ / "story.json").read_text(encoding="utf-8"))
    t = story.get("thumbnail", {})
    titel = story.get("titel", "")
    regel1 = t.get("regel1") or ("100 DAYS" if titel.lower().startswith("100 days") else titel.upper())
    regel2 = t.get("regel2") or titel.upper().replace("100 DAYS", "").replace("SURVIVING ON A", "").strip()
    beeld = t.get("beeld") or story["scenes"][0]["beeld"]
    prompt = (f"{beeld}. Epic dramatic YouTube thumbnail, cinematic lighting, high contrast, "
              f"vivid saturated colors, dramatic sky, sense of danger. {story.get('stijl', '')}. "
              "no text, no letters")

    w, h = (1080, 1920) if args.staand else (1280, 720)
    s = mv.sleutels()
    if not args.test and not (s.get("cloudflare_token") and s.get("cloudflare_account_id")):
        sys.exit("Vul eerst sleutels.json in (zie README).")
    tmp = map_ / "beelden"
    tmp.mkdir(exist_ok=True)
    for i in range(1, args.aantal + 1):
        bron = tmp / f"thumb_bron_{i}{'_staand' if args.staand else ''}.jpg"
        if not bron.exists():
            print(f"  achtergrond {i}/{args.aantal}")
            if args.test:
                mv.beeld_test(i, 1024, 1024, bron)
            elif not mv.opnieuw(mv.beeld_cloudflare, prompt, 0, bron, s, None):
                print("    mislukt, overgeslagen")
                continue
        uit = map_ / f"thumbnail_{i}{'_staand' if args.staand else ''}.jpg"
        opmaak(bron, regel1, regel2, w, h, uit)
        print(f"  klaar: {uit}")
    print("Kies de mooiste. Niet goed? Verwijder beelden\\thumb_bron_*.jpg en draai opnieuw.")


if __name__ == "__main__":
    main()
