"""Legge alcune pagine Luma e stampa, in JSON, gli eventi a Barcellona
che interessano: tutti quelli della Claude Community, e quelli sull'AI
dalla pagina cittadina di Barcellona.

Esce con errore se una pagina cambia struttura: così GitHub manda
la mail di "workflow fallito" invece di tacere per sempre.
"""
import json
import os
import re
import sys
import urllib.request
from datetime import datetime
from zoneinfo import ZoneInfo

BARCELONA = re.compile(r"barcel", re.I)  # Barcelona, Barcellona, Barceloneta...

# Parole che rendono un evento della città "da AI". \b evita falsi positivi
# tipo "ai" dentro altre parole; AI e IA solo in maiuscolo.
AI = re.compile(
    r"\bAI\b|\bIA\b|\bA\.I\.|"
    r"(?i:\bclaude\b|anthropic|\bllms?\b|\bgpt|openai|chatgpt|gemini|"
    r"\bagent(s|ic|es|ic)?\b|agentes|\bagents?\b|genai|gen ai|"
    r"machine learning|deep learning|\bml\b|"
    r"artificial intelligence|inteligencia artificial|intel·lig[eè]ncia artificial|"
    r"hackathon|build day|vibe ?coding|prompt|\brag\b|\bmcp\b|"
    r"data science|neural|copilot|cursor ai)"
)

# Ogni fonte: pagina Luma + come decidere se un evento interessa.
SOURCES = [
    {"label": "Claude Community", "url": "https://luma.com/claudecommunity", "filter": "city"},
    {"label": "Luma Barcellona", "url": "https://luma.com/barcelona", "filter": "ai"},
]


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode("utf-8")


def entries(html, url):
    """Tutte le voci {event, calendar...} presenti nei dati della pagina."""
    m = re.search(r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>', html, re.S)
    if not m:
        sys.exit(f"ERRORE: dati __NEXT_DATA__ non trovati su {url}, la pagina Luma è cambiata")
    out, seen = [], set()

    def walk(o):
        if isinstance(o, dict):
            ev = o.get("event")
            if isinstance(ev, dict) and "start_at" in ev and "url" in ev:
                if ev.get("api_id") not in seen:
                    seen.add(ev.get("api_id"))
                    out.append(o)
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)

    walk(json.loads(m.group(1)))
    if not out:
        sys.exit(f"ERRORE: zero eventi su {url}, probabile cambio della pagina")
    return out


def wanted(src, entry, override):
    ev = entry["event"]
    geo = json.dumps(ev.get("geo_address_info") or {}, ensure_ascii=False)
    if override:
        return override.search(ev["name"] + " " + geo)
    if src["filter"] == "city":
        return BARCELONA.search(ev["name"] + " " + geo)
    cal = (entry.get("calendar") or {}).get("name", "")
    return AI.search(ev["name"] + " " + cal)


def main():
    override = os.environ.get("CHECK_MATCH")  # solo per i test a mano
    override = re.compile(override, re.I) if override else None
    found, urls = [], set()
    for src in SOURCES:
        for entry in entries(fetch(src["url"]), src["url"]):
            ev = entry["event"]
            url = "https://luma.com/" + ev["url"]
            if url in urls or not wanted(src, entry, override):
                continue
            urls.add(url)
            geo = ev.get("geo_address_info") or {}
            found.append({
                "source": src["label"],
                # Luma chiama "Personal" gli eventi senza calendario: non dice niente.
                "organizer": ((entry.get("calendar") or {}).get("name") or "").replace("Personal", "") or "vedi pagina evento",
                "name": ev["name"],
                "when": datetime.fromisoformat(ev["start_at"].replace("Z", "+00:00"))
                .astimezone(ZoneInfo("Europe/Madrid")).strftime("%d/%m/%Y %H:%M"),
                "where": geo.get("full_address") or geo.get("address") or geo.get("city_state") or "",
                "url": url,
            })
    print(json.dumps(found, ensure_ascii=False))


if __name__ == "__main__":
    main()
