# Videomaker – verhaalvideo's (zoals "100 dagen zombie-apocalyps")

Alles gratis, geen API-sleutels:
- **Verhaal:** Claude (je abonnement) → `verhaal_prompt.md`
- **Beelden:** Pollinations (gratis online) of je eigen GPU (Forge/A1111)
- **Stem:** edge-tts (gratis Microsoft-stemmen)
- **Montage + ondertitels:** ffmpeg

## Eenmalig installeren (Windows)
1. `winget install Python.Python.3.12`
2. `winget install ffmpeg`
3. Nieuw terminalvenster, in deze map: `pip install -r requirements.txt`

## Video maken
1. Maak map `projecten/<naam>/` en zet daar een `story.json` in (zie `verhaal_prompt.md`).
2. Optioneel: `muziek.mp3` in die map (zacht op achtergrond).
3. Draai:
   - Liggend (YouTube): `python maak_video.py projecten/<naam>`
   - Staand (Shorts/TikTok): `python maak_video.py projecten/<naam> --staand`
4. Video staat in de projectmap.

## Handig
- Stopt het halverwege? Gewoon opnieuw draaien; klaar werk wordt hergebruikt.
- Beeld lelijk? Verwijder `projecten/<naam>/beelden/0012.jpg` (of zet er zelf een beeld neer) en draai opnieuw.
- Andere stem: zet `"stem"` in story.json, lijst met: `edge-tts --list-voices`.
- Eigen GPU (sneller, consistenter): start Forge met `--api`, dan `--beelden lokaal`.
- Test zonder internet: `--test`.

## Tijd
- ±120 beelden via Pollinations: ±15–30 min (gratis = traag).
- Montage: paar minuten.
