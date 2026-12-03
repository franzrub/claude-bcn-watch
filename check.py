"""Legge alcune pagine pubbliche (Luma, Meetup ed Eventbrite) e stampa, in JSON, gli eventi
AI/tech a Barcellona nei prossimi HORIZON_DAYS giorni.

Per ogni fonte stampa su stderr quanti eventi ha visto e quanti ne ha tenuti.
Esce con errore se una pagina cambia struttura: così GitHub manda la mail di
"workflow fallito" invece di tacere per sempre.
"""
import json
import os
import re
import http.client
import socket
import sys
import time
import unicodedata
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

HORIZON_DAYS = 60
MADRID = ZoneInfo("Europe/Madrid")
BARCELONA = re.compile(r"barcel", re.I)  # Barcelona, Barcellona, Barceloneta...

# Parole che rendono un evento "AI/tech". \b evita parole dentro altre parole;
# AI e IA solo in maiuscolo. Niente "meetup" o "work" da soli: troppi afterwork.
TOPIC = re.compile(
    r"\bAI\b|\bIA\b|\bA\.I\.|"
    r"(?i:\bclaude\b|anthropic|\bllms?\b|\bgpt|openai|chatgpt|gemini|"
    r"\bagent(s|ic)?\b|\bagentes\b|genai|gen ai|"
    r"machine learning|deep learning|\bml\b|\bdata\b|"
    r"artificial intelligence|inteligencia artificial|intel·lig[eè]ncia artificial|"
    r"hackathon|hack ?&|build day|vibe ?coding|prompt|\brag\b|\bmcp\b|"
    r"\btech(?!no)|startup|\bdevs?\b|developer|founder|\bbuilders?\b|engineer|"
    r"javascript|\bjs\b|python|\bcoding\b|programming|software|\bsaas\b|"
    r"product manag|\bux\b|cyber|robotic|blockchain|web3)"
)

# Eventi riservati a cui FR non può partecipare. Gli eventi online sono esclusi a parte.
EXCLUDE = re.compile(r"(?i:women|woman|ladies|\bfemale|mujeres|donne|dones|\bgirls?\b|\bwit\b|she ?codes)")

# kind: "luma" (pagina Luma: calendario o città), "ics" (feed calendario), "meetup" (gruppo Meetup)
# o "eventbrite" (ricerca /d/ di Eventbrite; "tag" opzionale: tieni solo gli eventi con quel tag,
# "pages": quante pagine di risultati leggere, max 3).
# filter: "all" (fonte già tutta tech a Barcellona), "city" (calendario
# mondiale: solo Barcellona), "topic" (fonte mista: solo AI/tech).
# may_be_empty: calendario che può non avere eventi in programma.
SOURCES = [
    # Feed "iscriviti al calendario" di Luma: tutti gli eventi, non solo i ~11 della pagina.
    {"label": "Claude Community", "kind": "ics", "url": "https://api2.luma.com/ics/get?entity=calendar&id=cal-TOpA5LAFfuDeFpu", "filter": "city"},
    {"label": "Luma Barcellona", "kind": "luma", "url": "https://luma.com/barcelona", "filter": "topic"},
    {"label": "Barcelona Techies", "kind": "luma", "url": "https://luma.com/bcntechies", "filter": "all", "may_be_empty": True},
    {"label": "Tech Spirit", "kind": "luma", "url": "https://luma.com/techspirit26", "filter": "all", "may_be_empty": True},
    {"label": "AI Summit Barcelona", "kind": "luma", "url": "https://luma.com/aisummitbarcelona", "filter": "all", "may_be_empty": True},
    {"label": "AI Engineers Barcelona", "kind": "meetup", "url": "https://www.meetup.com/ai-engineers-barcelona/events/", "filter": "all"},
    {"label": "BUZOKU", "kind": "meetup", "url": "https://www.meetup.com/buzoku/events/", "filter": "all"},
    {"label": "BarcelonaJS", "kind": "meetup", "url": "https://www.meetup.com/barcelonajs/events/", "filter": "all"},
    {"label": "Techies Barcelona", "kind": "meetup", "url": "https://www.meetup.com/techies-barcelona/events/", "filter": "all"},
    {"label": "Barcelona Digital Nomads", "kind": "meetup", "url": "https://www.meetup.com/barcelona-digital-nomads-community/events/", "filter": "topic"},
    # Eventbrite: le ricerche /d/ sono per parola chiave e rumorose (~1000 risultati), quindi filter "topic".
    # Le pagine /d/.../science-and-tech--events/ rimandano a una vetrina /b/ di soli 8 eventi: non usabili.
    {"label": "Eventbrite AI", "kind": "eventbrite", "url": "https://www.eventbrite.com/d/spain--barcelona/ai/", "filter": "topic", "pages": 3},
    {"label": "Eventbrite Scienza e tech", "kind": "eventbrite", "url": "https://www.eventbrite.com/d/spain--barcelona/technology/", "filter": "topic", "pages": 3, "tag": "EventbriteCategory/102", "may_be_empty": True},
]


RETRY_DELAYS = (2, 5)  # 3 tentativi in tutto: pausa di 2s, poi di 5s
NETWORK_ERRORS = (urllib.error.URLError, TimeoutError, socket.timeout, ConnectionError, http.client.HTTPException, OSError)


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    for attempt in range(len(RETRY_DELAYS) + 1):
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return r.read().decode("utf-8")
        except urllib.error.HTTPError as e:
            if not (e.code == 429 or e.code >= 500) or attempt == len(RETRY_DELAYS):
                raise
            err = e
        except NETWORK_ERRORS as e:
            if attempt == len(RETRY_DELAYS):
                raise
            err = e
        print(f"AVVISO: {url}: {err!r}, riprovo tra {RETRY_DELAYS[attempt]}s", file=sys.stderr)
        time.sleep(RETRY_DELAYS[attempt])


def next_data(html, url):
    m = re.search(r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>', html, re.S)
    if not m:
        sys.exit(f"ERRORE: dati __NEXT_DATA__ non trovati su {url}, la pagina è cambiata")
    return json.loads(m.group(1))


def series_key(title):
    """Titolo ridotto all'osso: stessa serie settimanale -> stessa chiave."""
    t = unicodedata.normalize("NFKD", title).encode("ascii", "ignore").decode().lower()
    t = re.sub(r"\b(vol|ed|edition|session|#)\b", " ", t)
    t = re.sub(r"[^a-z]+", " ", t)
    return " ".join(t.split())


def luma_events(src):
    data = next_data(fetch(src["url"]), src["url"])
    if not (data.get("props", {}).get("pageProps", {}).get("initialData")):
        sys.exit(f"ERRORE: struttura Luma inattesa su {src['url']}")
    out, seen = [], set()

    def walk(o):
        if isinstance(o, dict):
            ev = o.get("event")
            if isinstance(ev, dict) and "start_at" in ev and "url" in ev and ev.get("api_id") not in seen:
                seen.add(ev.get("api_id"))
                geo = ev.get("geo_address_info") or {}
                cal = ((o.get("calendar") or {}).get("name") or "").replace("Personal", "")
                out.append({
                    "name": ev["name"],
                    "start": datetime.fromisoformat(ev["start_at"].replace("Z", "+00:00")),
                    "where": geo.get("full_address") or geo.get("address") or geo.get("city_state") or "",
                    "geo": json.dumps(geo, ensure_ascii=False),
                    "organizer": cal,
                    "online": ev.get("location_type") not in (None, "offline"),
                    "url": "https://luma.com/" + ev["url"],
                })
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)

    walk(data)
    return out


def ics_events(src):
    text = fetch(src["url"])
    if "BEGIN:VCALENDAR" not in text:
        sys.exit(f"ERRORE: il feed {src['url']} non è più un calendario")
    text = re.sub(r"\r?\n[ \t]", "", text)  # righe spezzate dello standard ICS
    unesc = lambda s: s.replace("\\n", "\n").replace("\\,", ",").replace("\\;", ";").replace("\\\\", "\\")
    out = []
    for block in text.split("BEGIN:VEVENT")[1:]:
        f = {}
        for line in block.splitlines():
            if ":" in line:
                k, v = line.split(":", 1)
                f.setdefault(k.split(";")[0], unesc(v))
        if "DTSTART" not in f or "SUMMARY" not in f:
            continue
        d = f["DTSTART"]
        start = (datetime.strptime(d, "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc) if "T" in d
                 else datetime.strptime(d[:8], "%Y%m%d").replace(tzinfo=MADRID))
        desc = f.get("DESCRIPTION", "")
        url = re.search(r"https://luma\.com/[\w-]+", desc)
        addr = re.search(r"Address:\n(.+)", desc)
        out.append({
            "name": f["SUMMARY"],
            "start": start,
            "where": addr.group(1).strip() if addr else "",
            "geo": desc + " " + f.get("LOCATION", ""),
            "organizer": "Claude Community",
            "online": bool(re.search(r"(?i)\bonline\b|\bvirtual\b|zoom|google meet", f["SUMMARY"] + " " + (addr.group(1) if addr else ""))),
            "url": url.group(0) if url else f.get("LOCATION", ""),
        })
    return out


def meetup_events(src):
    data = next_data(fetch(src["url"]), src["url"])
    try:
        st = data["props"]["pageProps"]["__APOLLO_STATE__"]
    except KeyError:
        sys.exit(f"ERRORE: struttura Meetup inattesa su {src['url']}")
    groups = [v for k, v in st.items() if k.startswith("Group:")]
    if not groups:
        # Meetup risponde 200 anche per gruppi inesistenti: così ce ne accorgiamo.
        sys.exit(f"ERRORE: gruppo Meetup non trovato su {src['url']} (nome sbagliato o gruppo chiuso?)")
    group_name = groups[0].get("name") or src["label"]
    out = []
    for k, ev in st.items():
        if not k.startswith("Event:") or ev.get("status") not in (None, "ACTIVE", "UPCOMING"):
            continue
        venue = st.get(((ev.get("venue") or {}).get("__ref")) or "", {})
        addr = (venue.get("address") or "").replace(", Spain", "")
        city = venue.get("city") or ""
        where = ", ".join(x for x in (venue.get("name"), addr, "" if city and city in addr else city) if x)
        out.append({
            "name": ev["title"],
            "start": datetime.fromisoformat(ev["dateTime"]),
            "where": where or ("Online" if ev.get("isOnline") else ""),
            "geo": json.dumps(venue, ensure_ascii=False),
            "organizer": group_name,
            "online": bool(ev.get("isOnline")) or ev.get("eventType") == "ONLINE",
            "url": ev["eventUrl"],
        })
    return out


def eventbrite_events(src):
    """Ricerca /d/ di Eventbrite: i risultati stanno in window.__SERVER_DATA__ (search_data.events)."""
    out, seen = [], set()
    pages = min(src.get("pages", 1), 3)
    page = 1
    while page <= pages:
        url = src["url"] + (f"?page={page}" if page > 1 else "")
        html = fetch(url)
        m = re.search(r"window\.__SERVER_DATA__ = (\{.*?\});\s*\n", html, re.S)
        try:
            ev_data = json.loads(m.group(1))["search_data"]["events"]
            results, pag = ev_data["results"], ev_data["pagination"]
        except (AttributeError, KeyError, TypeError, ValueError):
            sys.exit(f"ERRORE: struttura Eventbrite inattesa su {url}, la pagina è cambiata")
        for ev in results:
            if ev.get("id") in seen or ev.get("is_cancelled") or (src.get("tag") and not any(t.get("tag") == src["tag"] for t in ev.get("tags") or [])):
                continue
            seen.add(ev.get("id"))
            venue = ev.get("primary_venue") or {}
            addr = venue.get("address") or {}
            where = ", ".join(x for x in (venue.get("name"), addr.get("localized_address_display")) if x)
            tz = ZoneInfo(ev.get("timezone") or "Europe/Madrid")
            start = datetime.fromisoformat(f"{ev['start_date']}T{ev.get('start_time') or '00:00'}").replace(tzinfo=tz)
            out.append({
                "name": ev["name"],
                "start": start,
                "where": where,
                "geo": json.dumps(venue, ensure_ascii=False),
                "organizer": "",  # i risultati di ricerca non lo espongono
                "online": bool(ev.get("is_online_event")),
                "url": ev["url"],
            })
        if page >= pag.get("page_count", 1):
            break
        page += 1
        time.sleep(1)  # gentili con il sito
    return out


def wanted(src, ev, override):
    if override:
        return override.search(ev["name"] + " " + ev["geo"])
    if src["filter"] == "all":
        return True
    if src["filter"] == "city":
        return BARCELONA.search(ev["name"] + " " + ev["geo"])
    return TOPIC.search(ev["name"] + " " + ev["organizer"])


def main():
    # --all: per la dashboard. Tutte le date future degli eventi che passano i filtri
    # (non solo la prossima di ogni serie); stesso evento su due fonti = una riga sola.
    all_dates = "--all" in sys.argv[1:]
    override = os.environ.get("CHECK_MATCH")  # solo per i test a mano
    override = re.compile(override, re.I) if override else None
    now = datetime.now(timezone.utc)
    until = now + timedelta(days=HORIZON_DAYS)
    found, keys = [], set()
    failed = 0
    for src in SOURCES:
        try:
            evs = {"luma": luma_events, "ics": ics_events, "meetup": meetup_events, "eventbrite": eventbrite_events}[src["kind"]](src)
        except NETWORK_ERRORS as e:
            # Fonte irraggiungibile (dopo i tentativi): la saltiamo. Le issue gia' aperte
            # restano la memoria di cosa e' stato notificato, quindi nulla viene rimandato.
            failed += 1
            print(f"AVVISO: fonte {src['label']} saltata: {e!r}", file=sys.stderr)
            continue
        upcoming = sorted((e for e in evs if now <= e["start"] <= until), key=lambda e: e["start"])
        if src["kind"] != "meetup" and not evs and not src.get("may_be_empty"):
            sys.exit(f"ERRORE: zero eventi su {src['url']}, probabile cambio della pagina")
        kept = 0
        for ev in upcoming:
            key = series_key(ev["name"])
            # Solo la prossima data di ogni serie, anche se la stessa serie è su due fonti.
            # In modalita' --all la chiave e' serie + giorno.
            dedupe = f"{key}|{ev['start'].astimezone(MADRID).date()}" if all_dates else key
            if dedupe in keys or not wanted(src, ev, override) or (not override and (EXCLUDE.search(ev["name"]) or ev["online"])):
                continue
            keys.add(dedupe)
            kept += 1
            found.append({
                "source": src["label"],
                "series": key,
                "organizer": ev["organizer"] or "vedi pagina evento",
                "name": ev["name"],
                "when": ev["start"].astimezone(MADRID).strftime("%d/%m/%Y %H:%M"),
                "sort": ev["start"].isoformat(),
                "where": ev["where"],
                "url": ev["url"],
            })
        print(f"{src['label']}: {len(evs)} eventi letti, {len(upcoming)} nei prossimi {HORIZON_DAYS} giorni, {kept} tenuti", file=sys.stderr)
    if failed == len(SOURCES):
        sys.exit("ERRORE: nessuna fonte raggiungibile")
    print(json.dumps(found, ensure_ascii=False))


if __name__ == "__main__":
    main()
