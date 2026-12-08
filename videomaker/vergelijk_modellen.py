"""Maakt dezelfde 3 beelden met verschillende Cloudflare-beeldmodellen, naast elkaar in één overzicht.

Gebruik:  python vergelijk_modellen.py
Resultaat: vergelijking/overzicht.jpg (rij = model, kolom = testbeeld)
Kies daarna het mooiste model en zet het in sleutels.json:
    "cloudflare_model": "@cf/leonardo/lucid-origin"
"""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

import maak_video as mv

HIER = Path(__file__).resolve().parent
UIT = HIER / "vergelijking"
MODELLEN = [
    "@cf/black-forest-labs/flux-1-schnell",   # huidig
    "@cf/black-forest-labs/flux-2-dev",
    "@cf/leonardo/lucid-origin",
    "@cf/leonardo/phoenix-1.0",
]
STIJL = ("2D cartoon illustration, stick figure characters with big round white heads and thin black line bodies, "
         "expressive faces, highly detailed painted backgrounds, cinematic lighting, dramatic shadows, "
         "rich atmospheric colors, clean black outlines, webcomic style, no text")
FIGUREN = ("Jay: stick figure with round white head and red winter beanie; "
           "Nora: stick figure with round white head, blue winter beanie and long brown hair")
TESTS = [
    f"Jay and Nora building a wooden wall around a small cabin in deep snow, warm sunset light. {FIGUREN}. {STIJL}",
    f"Jay and Nora sitting by an iron stove inside the cabin at night, cozy orange light. {FIGUREN}. {STIJL}",
    f"Low angle extreme close-up of Jay's terrified face, a huge roaring polar bear right behind him, "
    f"raging blizzard, dramatic. {FIGUREN}. {STIJL}",
]
B, H = 448, 256


def main():
    s = mv.sleutels()
    if not s.get("cloudflare_token"):
        raise SystemExit("Vul eerst sleutels.json in.")
    UIT.mkdir(exist_ok=True)
    rijen = []
    for model in MODELLEN:
        kort = model.split("/")[-1]
        beelden = []
        for k, prompt in enumerate(TESTS, 1):
            pad = UIT / f"{kort}_{k}.jpg"
            if not pad.exists():
                print(f"  {kort}: beeld {k}/3")
                try:
                    status, data, tekst = mv.cloudflare_aanvraag(model, prompt, s)
                except Exception as e:
                    status, data, tekst = 0, None, str(e)
                if data:
                    pad.write_bytes(data)
                else:
                    print(f"    mislukt ({status}): {tekst[:150]}")
            beelden.append(pad if pad.exists() else None)
        rijen.append((kort, beelden))

    f = None
    for naam in ["C:/Windows/Fonts/arialbd.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"]:
        if Path(naam).exists():
            f = ImageFont.truetype(naam, 22)
            break
    f = f or ImageFont.load_default()
    label = 40
    doek = Image.new("RGB", (B * len(TESTS), (H + label) * len(rijen)), (20, 20, 20))
    d = ImageDraw.Draw(doek)
    for r, (kort, beelden) in enumerate(rijen):
        y = r * (H + label)
        d.text((10, y + 8), kort, font=f, fill=(255, 215, 0))
        for k, pad in enumerate(beelden):
            if pad:
                img = Image.open(pad).convert("RGB")
                schaal = max(B / img.width, H / img.height)
                img = img.resize((round(img.width * schaal), round(img.height * schaal)))
                x0, y0 = (img.width - B) // 2, (img.height - H) // 2
                doek.paste(img.crop((x0, y0, x0 + B, y0 + H)), (k * B, y + label))
            else:
                d.text((k * B + 20, y + label + H // 2), "mislukt / niet beschikbaar", font=f, fill=(200, 80, 80))
    doek.save(UIT / "overzicht.jpg", quality=92)
    print(f"Klaar: {UIT / 'overzicht.jpg'}")


if __name__ == "__main__":
    main()
