# Videomaker – verhaalvideo's (zoals "100 dagen zombie-apocalyps")

Alles gratis:
- **Verhaal:** Claude (je abonnement) → `verhaal_prompt.md`
- **Beelden:** Cloudflare Workers AI (gratis dagtegoed, ±150 beelden/dag) of je eigen GPU (Forge/A1111)
- **Stem:** edge-tts (gratis Microsoft-stemmen)
- **Montage + ondertitels:** ffmpeg

## Eenmalig installeren (Windows)
1. `winget install Python.Python.3.12`
2. `winget install ffmpeg`
3. Nieuw terminalvenster, in deze map: `pip install -r requirements.txt`

## Cloudflare instellen (eenmalig, gratis, geen creditcard)
1. Maak account op dash.cloudflare.com.
2. Account ID: staat rechts op de overzichtspagina (of in de adresbalk na `dash.cloudflare.com/`).
3. Token: profiel-icoon → **API Tokens** → **Create Token** → sjabloon **Workers AI** → Create → kopieer.
4. Kopieer `sleutels.json.voorbeeld` naar `sleutels.json` en vul `cloudflare_account_id` en `cloudflare_token` in.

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
- ±120 beelden via Cloudflare: ±5–10 min. Gratis tegoed is per dag: 1 lange video per dag.
- Montage: paar minuten.
