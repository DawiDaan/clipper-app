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

## Elke dag automatisch
Wat er gebeurt:
- 10:05: Claude schrijft 2 nieuwe verhalen (±8-9 min) → 2 video's met elk 3 thumbnails; video 1 ook 2 Shorts.
- Upload: video 2 publiek om 18:00, video 1 om 20:00 (met thumbnail, in playlist "100 Days Survival Stories").
- Short 1 publiek om 21:00, Short 2 de volgende dag om 18:00 (met link naar de lange video).
- 18:20 en 20:20: reactie met een vraag onder de lange video's (vastzetten kan alleen zelf in YouTube Studio).

Eenmalig:
1. `pip install -r requirements.txt`
2. Claude Code installeren en één keer `claude` (inloggen).
3. `client_secret.json` (Desktop-client uit Google Cloud) in deze map.
4. `python youtube_login.py` → kies het kanaal, **vink alles aan**.
5. `powershell -ExecutionPolicy Bypass -File installeer_taak.ps1`

Handig:
- Logboek: `logboek.txt`. Gebruikte onderwerpen: `onderwerpen.txt`.
- Mislukt? Draai `python dagelijks.py`; hij gaat verder waar hij stopte.
- Thumbnail testen: `thumbnail_2.jpg` en `thumbnail_3.jpg` in YouTube Studio → Test & compare.
- Stoppen: `Unregister-ScheduledTask "Videomaker dagelijks"` en `Unregister-ScheduledTask "Videomaker reacties"`

## Muziek en effecten
- Download gratis muziek uit **YouTube Studio → Audiobibliotheek** (mp3) en zet ze in:
  - `muziek/rustig` (bouwen, rust), `muziek/spannend` (dreiging), `muziek/actie` (achtervolging, ramp)
  - 3 tot 5 nummers per map is genoeg. Het script kiest en wisselt zelf.
- Effecten (optioneel): `effecten/dreun` (bij twists) en `effecten/whoosh` (bij actie). Leeg = ingebouwde effecten.
- Muziek wordt automatisch zachter als de stem praat.

## Beter beeldmodel kiezen
- `python vergelijk_modellen.py` → bekijk `vergelijking/overzicht.jpg`.
- Zet het mooiste in `sleutels.json`: `"cloudflare_model": "@cf/leonardo/lucid-origin"` (voorbeeld).
