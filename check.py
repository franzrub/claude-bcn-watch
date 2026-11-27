"""Legge il calendario Luma della Claude Community e stampa, in JSON,
gli eventi in programma a Barcellona (o nei dintorni, vedi MATCH).

Esce con errore se la pagina cambia struttura: così GitHub manda
la mail di "workflow fallito" invece di tacere per sempre.
"""
import json
import os
import re
import sys
import urllib.request
from datetime import datetime
from zoneinfo import ZoneInfo

URL = "https://luma.com/claudecommunity"
# Barcelona, Barcellona, Barceloneta... CHECK_MATCH serve solo per i test a mano.
MATCH = re.compile(os.environ.get("CHECK_MATCH") or r"barcel", re.I)


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode("utf-8")


def events(html):
    m = re.search(r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>', html, re.S)
    if not m:
        sys.exit("ERRORE: dati __NEXT_DATA__ non trovati, la pagina Luma è cambiata")
    data = json.loads(m.group(1))
    try:
        entries = data["props"]["pageProps"]["initialData"]["data"]["upcoming"]["entries"]
    except (KeyError, TypeError):
        sys.exit("ERRORE: lista eventi non trovata, la pagina Luma è cambiata")
    if not entries:
        sys.exit("ERRORE: zero eventi in programma, probabile cambio della pagina")
    return [e["event"] for e in entries if "event" in e]


def main():
    found = []
    for ev in events(fetch(URL)):
        geo = ev.get("geo_address_info") or {}
        if MATCH.search(ev.get("name", "") + " " + json.dumps(geo, ensure_ascii=False)):
            found.append({
                "name": ev["name"],
                "when": datetime.fromisoformat(ev["start_at"].replace("Z", "+00:00"))
                .astimezone(ZoneInfo("Europe/Madrid")).strftime("%d/%m/%Y %H:%M"),
                "where": geo.get("full_address") or geo.get("address") or geo.get("city_state") or "",
                "url": "https://luma.com/" + ev["url"],
            })
    print(json.dumps(found, ensure_ascii=False))


if __name__ == "__main__":
    main()
