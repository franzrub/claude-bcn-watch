"""Riceve su stdin gli eventi trovati da check.py e, in seen.txt, il testo di
tutte le issue già aperte o chiuse. Scrive in digest_title.txt e
digest_body.txt UNA sola issue con tutti gli eventi nuovi (una mail al giorno
al massimo). Se non c'è niente di nuovo non scrive niente.
"""
import json
import sys

seen = open("seen.txt", encoding="utf-8").read()
raw = sys.stdin.read()
if not raw.strip():
    sys.exit("ERRORE: check.py non ha prodotto output (input vuoto)")
events = json.loads(raw)
new = [e for e in events if e["url"] not in seen and f"<!-- serie: {e['series']} -->" not in seen]
if not new:
    print("Niente di nuovo")
    sys.exit(0)
new.sort(key=lambda e: e["sort"])

rows = []
for e in new:
    day, hour = e["when"].split(" ")
    name = e["name"].replace("|", "·")
    rows.append(f"| {day[:5]} {hour} | [{name}]({e['url']}) | {e['organizer'].replace('|', '·')} |")

first = new[0]["when"][:5]
title = f"{len(new)} {'nuovo evento' if len(new) == 1 else 'nuovi eventi'} AI/tech a Barcellona (dal {first})"
body = "\n".join([
    "| Quando | Evento | Organizza |",
    "|---|---|---|",
    *rows,
    "",
    "Gli appuntamenti ricorrenti sono segnalati solo la prima volta.",
    "",
    *[f"<!-- serie: {e['series']} -->\n<!-- {e['url']} -->" for e in new],
])
open("digest_title.txt", "w", encoding="utf-8").write(title)
open("digest_body.txt", "w", encoding="utf-8").write(body)
print(title)
