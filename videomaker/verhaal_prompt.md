# Verhaal laten schrijven door Claude (gratis via je abonnement)

Plak dit in Claude en vul het onderwerp in. Sla het antwoord op als `projecten/<naam>/story.json`.

---

Schrijf een story.json voor een verhaalvideo over: **[ONDERWERP, bv. "First 100 days surviving on a frozen island"]**

Regels:
- Engels, verteld in de jij-vorm ("you"), spannend, simpele woorden.
- Lengte: ongeveer 1000 woorden = ±7 minuten. Elke scène is 1 zin van 6 tot 14 woorden. Dus ±120 scènes.
- Opbouw: begin met een sterke hook, daarna steeds: probleem → oplossing/bouwen → upgrade → nieuw probleem. Eindig met een cliffhanger of resultaat.
- Drie vaste personages (jij + 2 vrienden) met elk één opvallend kenmerk (kleur pet/muts).
- Zet in elke scène 1 tot 3 kernwoorden tussen *sterretjes*; die worden geel in de ondertitels.
- "beeld": Engelse beschrijving van wat je ziet (plek, actie, personages bij naam). Geen tekst in beeld.
- Geef alleen geldige JSON terug, exact in dit formaat:

```json
{
  "titel": "korte titel",
  "stijl": "simple 2D cartoon illustration, stick figure characters with big round white heads and thin black line bodies, detailed hand-drawn backgrounds, warm muted colors, clean black outlines, flat shading, webcomic style",
  "personages": {"Naam1": "stick figure with round white head and orange beanie", "Naam2": "...", "Naam3": "..."},
  "stem": "en-US-AndrewNeural",
  "tempo": "+5%",
  "seed": 4242,
  "scenes": [
    {"tekst": "zin met *kernwoord*", "beeld": "beschrijving van het beeld"}
  ]
}
```
